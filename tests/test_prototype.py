import json

import httpx
import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cybertabletop import agents, db, llm, rag
from cybertabletop.api import DEMO_PASSWORD, app
from cybertabletop.config import settings
from cybertabletop.schemas import Plan, Review

EXERCISE = {"incident": "DDoS", "sector": "Santé", "difficulty": "Avancé", "count": 2}


def login(client, name, password=DEMO_PASSWORD):
    response = client.post("/api/auth/login", json={"username": name, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["token"]}


@pytest.fixture
def backend(tmp_path, monkeypatch):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr(settings, "admin_password", "")
    monkeypatch.setattr(settings, "llm_mode", "demo")
    monkeypatch.setattr(rag, "search", lambda *args: [])
    yield engine
    engine.dispose()


def test_api_restart_scores_pdf_and_roles(backend):
    with TestClient(app) as client:
        assert client.get("/api/simulations").status_code == 401
        participant = login(client, "participant")
        admin = login(client, "admin")
        assert client.get("/api/users", headers=participant).status_code == 403
        assert client.get("/api/users", headers=admin).status_code == 200
        new_user = {"username": "second", "role": "participant", "password": "second-Password-123"}
        assert client.post("/api/users", headers=admin, json=new_user).status_code == 201
        assert client.post("/api/users", headers=admin, json=new_user).status_code == 409
        created = client.post("/api/simulations", headers=participant, json=EXERCISE)
        assert created.status_code == 201, created.text
        data = created.json()
        path = "/api/simulations/" + data["id"]
        assert "criteria" not in data["event"]
        assert client.get(path, headers=login(client, "second", new_user["password"])).status_code == 404
        assert client.get(path + "/report.pdf", headers=participant).status_code == 409
        payload = {"event": 0, "text": "Je vérifie le périmètre et je notifie le responsable."}
        first = client.post(path + "/decision", headers=participant, json=payload)
        assert first.status_code == 200, first.text
        assert first.json()["event"]["index"] == 1
        assert "interlocuteurs" in first.json()["event"]["follow_up"]
        retry = client.post(path + "/decision", headers=participant, json=payload)
        assert retry.status_code == 200
        assert len(retry.json()["history"]) == 1
        assert client.post(path + "/decision", headers=participant, json={**payload, "text": "Décision changée."}).status_code == 409

    with TestClient(app) as client:
        participant = login(client, "participant")
        before = client.get(path, headers=participant).json()
        assert before["event"]["index"] == 1
        payload = {"event": 1, "text": "Je prépare la restauration et je notifie le responsable."}
        response = client.post(path + "/decision", headers=participant, json=payload)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["status"] == "terminée"
        assert result["evaluation"]["score"] == 100
        assert result["evaluation"]["compliance"] == 100
        assert result["evaluation"]["fictional_minutes"] == 5
        assert result["report"]["provider"] == "démo déterministe"
        assert client.get("/api/stats", headers=participant).json()[0]["average"] == 100
        coach = login(client, "encadrant")
        downloaded = client.get(path + "/report.pdf", headers=coach)
        assert downloaded.headers["content-type"] == "application/pdf"
        with pymupdf.open(stream=downloaded.content, filetype="pdf") as document:
            assert "Chronologie" in "".join(page.get_text() for page in document)
        assert client.post(path + "/decision", headers=coach, json=payload).status_code == 403
        bench = client.post("/api/benchmark", headers=coach).json()
        assert all(row["status"] == "mode démo" for provider in bench for row in provider["runs"])
    with Session(backend) as session:
        assert session.scalar(select(func.count(db.Decision.id))) == 2
        assert session.scalar(select(func.count(db.Report.simulation_id))) == 1


@pytest.mark.parametrize("incident", list(agents.SIGNALS))
def test_mock_scenario_validation(incident, monkeypatch):
    monkeypatch.setattr(settings, "llm_mode", "demo")
    monkeypatch.setattr(rag, "search", lambda *args: [])
    generated = agents.scenario(dict(EXERCISE, incident=incident, count=8))
    plan = Plan.model_validate(generated["plan"])
    assert len(plan.events) == 8
    assert sorted({event.minute for event in plan.events}) == [event.minute for event in plan.events]
    bad = plan.model_dump()
    bad["events"][1]["minute"] = bad["events"][0]["minute"]
    with pytest.raises(ValueError):
        Plan.model_validate(bad)


def test_scores_weighted_wall_clock(monkeypatch):
    monkeypatch.setattr(settings, "llm_mode", "demo")
    monkeypatch.setattr(rag, "search", lambda *args: [])
    plan = agents.scenario(EXERCISE)["plan"]
    history = [
        {"text": "Je vérifie le périmètre.", "shown": "2026-01-01T12:00:00+00:00", "answered": "2026-01-01T12:00:10+00:00"},
        {"text": "Je ne restaure pas.", "shown": "2026-01-01T12:00:13+00:00", "answered": "2026-01-01T12:00:33+00:00"},
    ]
    result, providers = agents.evaluate(plan, history)
    assert result["score"] == 35.7
    assert result["compliance"] == 25
    assert result["average_seconds"] == 15
    assert result["total_seconds"] == 33
    assert providers == ["démo déterministe"]


def test_router_fallback_on_invalid_json_and_quota(monkeypatch):
    monkeypatch.setattr(settings, "llm_mode", "auto")
    monkeypatch.setattr(settings, "groq_api_key", "fixture-key")
    requests = []
    real_client = httpx.Client

    def handle(request):
        requests.append(request.url.host)
        if request.url.host == "api.groq.com":
            return httpx.Response(429, json={"error": "quota"})
        assert json.loads(request.content)["stream"] is False
        return httpx.Response(200, json={"message": {"content": "JSON invalide"}})

    monkeypatch.setattr(llm.httpx, "Client", lambda **params: real_client(transport=httpx.MockTransport(handle), **params))
    demo = lambda: Review(covered=[], feedback="Résultat reproductible")
    score, provider = llm.route("Qualifie.", {}, Review, demo, complex_task=True)
    assert score == demo()
    assert provider == "démo déterministe"
    assert requests == ["api.groq.com", "127.0.0.1", "127.0.0.1"]


def test_rag_inspection_and_overlap(tmp_path):
    cover = "CISA Stop Ransomware Guide. Preserve evidence and notify responders."
    for name in ("CISA_Ransomware", "ENISA_Methodology", "NIST"):
        with pymupdf.open() as doc:
            page = doc.new_page()
            page.insert_text((40, 40), cover if name != "NIST" else "800-61r3 Initial Public Draft April 2024")
            doc.save(tmp_path / (name + ".pdf"))
    (tmp_path / "NIST_broken.pdf").write_bytes(b"not a pdf")
    audit, rows = rag.inspect(tmp_path)
    assert [item["file"] for item in audit if item["status"] == "accepté"] == ["CISA_Ransomware.pdf"]
    assert rows == [{"document": "CISA_Ransomware.pdf", "page": 1, "passage": cover}]
    assert list(rag.passages("a b c d e f g", size=4, overlap=2)) == ["a b c d", "c d e f", "e f g"]


def test_chroma_round_trip_and_reindex(tmp_path, monkeypatch):
    pytest.importorskip("chromadb")
    np = pytest.importorskip("numpy")
    monkeypatch.setattr(rag, "RUNTIME", tmp_path)

    class Encoder:
        def encode(self, texts, normalize_embeddings):
            assert normalize_embeddings is True
            return np.array([[1.0, 0.0] if "preuve" in text else [0.0, 1.0] for text in texts])

    monkeypatch.setattr(rag, "encoder", Encoder)
    evidence = {"document": "NIST.pdf", "page": 7, "passage": "Préserver les preuves"}
    resumption = {"document": "CISA_Ransomware.pdf", "page": 10, "passage": "Préparer la reprise"}
    rag.reindex([evidence, resumption])
    assert rag.search("preuve", limit=1) == [evidence]
    rag.reindex([resumption])
    assert rag.search("preuve", limit=3) == [resumption]


def test_public_registration_creates_only_participants(backend):
    with TestClient(app) as client:
        credentials = {"username": "nouveau-joueur", "password": "Demo-Inscription-2026!"}
        route = "/api/auth/register"
        assert client.post(route, json={**credentials, "role": "admin"}).status_code == 422
        assert client.post(route, json={**credentials, "username": "encadrant"}).status_code == 409
        response = client.post(route, json=credentials)
        assert response.status_code == 201
        account = response.json()
        assert account["role"] == "participant"
        assert client.get("/api/users", headers={"Authorization": "Bearer " + account["token"]}).status_code == 403
        assert client.post(route, json=credentials).status_code == 409
        assert login(client, credentials["username"], credentials["password"])


@pytest.mark.parametrize(("decision", "expected"), [
    ("Je n’isole pas le serveur, puis je conserve les journaux.", "preuves"),
    ("Je révoque les accès compromis.", "continuité"),
    ("Je restaure une sauvegarde.", "reprise"),
    ("J’attends la confirmation avant d’agir.", "incertitude"),
    ("Je vérifie le périmètre et je contacte la cellule de crise.", "coordination"),
])
def test_demo_consequence_follows_decision(monkeypatch, decision, expected):
    monkeypatch.setattr(settings, "llm_mode", "demo")
    event = {"brief": "Une alerte indique un impact potentiel sur le service."}
    result, provider = agents.simulate(event, decision, [], event)
    assert result.focus == expected
    assert result.follow_up.endswith("?")
    assert provider == "démo déterministe"
    if expected == "preuves":
        assert "restriction" not in result.observation
        assert "préserver" in result.follow_up


@pytest.mark.parametrize(("provider", "error_code"), [("groq", "http_429"), ("ollama", "connection")])
def test_strict_provider_never_falls_back(monkeypatch, provider, error_code):
    monkeypatch.setattr(settings, "llm_mode", provider)
    monkeypatch.setattr(settings, "groq_api_key", "fixture-secret-never-display")
    seen = []
    real_client = httpx.Client

    def handle(request):
        seen.append(request.url.host)
        if provider == "groq":
            return httpx.Response(429, json={"error": "fixture-secret-never-display"})
        raise httpx.ConnectError("fixture-secret-never-display", request=request)

    monkeypatch.setattr(llm.httpx, "Client", lambda **params: real_client(transport=httpx.MockTransport(handle), **params))

    def demo():
        pytest.fail("Un mode imposé ne doit jamais appeler la démo")

    with pytest.raises(llm.ProviderUnavailable) as raised:
        llm.route("Qualifie.", {}, Review, demo, agent="évaluation")
    assert raised.value.attempts[0]["code"] == error_code
    assert len(seen) == 1
    assert "fixture-secret-never-display" not in str(raised.value)


def test_provider_error_keeps_checkpoint_for_retry(backend, monkeypatch):
    monkeypatch.setattr(settings, "jwt_secret", "test-signing-key-at-least-32-characters")
    with TestClient(app) as client:
        user = login(client, "participant")
        started = client.post("/api/simulations", headers=user, json=EXERCISE).json()
        path = "/api/simulations/" + started["id"]
        submission = {"event": 0, "text": "Je conserve les journaux et je confirme le périmètre."}
        monkeypatch.setattr(settings, "llm_mode", "ollama")
        monkeypatch.setattr(llm, "call", lambda *args, **kwargs: (None, {
            "provider": "ollama", "model": "llama3.2:3b", "status": "Connexion impossible", "code": "connection",
        }))
        rejected = client.post(path + "/decision", headers=user, json=submission)
        assert rejected.status_code == 503
        assert rejected.json()["agent"] == "simulation"
        after = client.get(path, headers=user).json()
        assert after["history"] == []
        assert after["event"]["index"] == 0
        monkeypatch.setattr(settings, "llm_mode", "demo")
        assert client.post(path + "/decision", headers=user, json=submission).status_code == 200


def test_groq_strict_schema_closes_nested_objects_and_preserves_null():
    from cybertabletop.schemas import Consequence, Plan

    plan = llm.strict_schema(Plan.model_json_schema())
    consequence = llm.strict_schema(Consequence.model_json_schema())
    for node in (plan, plan["$defs"]["Scene"], consequence):
        assert node["additionalProperties"] is False
        assert set(node["required"]) == set(node["properties"])
    assert consequence["properties"]["follow_up"] == {"anyOf": [{"type": "string"}, {"type": "null"}]}
    assert "default" not in consequence["properties"]["focus"]
    assert plan["properties"]["events"]["items"]["$ref"] == "#/$defs/Scene"


@pytest.mark.parametrize(("error_info", "second_format"), [
    ({"code": "json_validate_failed", "message": "Failed to generate JSON."}, "json_object"),
    ({"param": "response_format", "message": "Invalid schema for response_format"}, "json_object"),
])
def test_groq_retries_only_once_and_keeps_secrets_out(monkeypatch, caplog, error_info, second_format):
    monkeypatch.setattr(settings, "llm_mode", "groq")
    monkeypatch.setattr(settings, "groq_model", "openai/gpt-oss-20b")
    monkeypatch.setattr(settings, "groq_api_key", "gsk_test_fixture_secret")
    requests = []
    real_client = httpx.Client

    def handle(request):
        options = json.loads(request.content)
        requests.append(options)
        assert options["stream"] is False
        assert options["reasoning_effort"] == "low"
        assert "tools" not in options and "reasoning_format" not in options
        return httpx.Response(400, json={"error": {
            **error_info, "failed_generation": "gsk_test_fixture_secret or private decision",
        }}, headers={"x-request-id": "req_fixture"})

    monkeypatch.setattr(llm.httpx, "Client", lambda **params: real_client(transport=httpx.MockTransport(handle), **params))
    with pytest.raises(llm.ProviderUnavailable) as raised:
        llm.route("Évalue.", {}, Review, lambda: pytest.fail("Repli démo"), agent="simulation")
    assert [r["response_format"]["type"] for r in requests] == ["json_schema", second_format]
    assert requests[0]["response_format"]["json_schema"]["strict"] is True
    assert "req_fixture" in caplog.text
    assert "gsk_test_fixture_secret" not in caplog.text + str(raised.value)
    assert "private decision" not in caplog.text + str(raised.value)
