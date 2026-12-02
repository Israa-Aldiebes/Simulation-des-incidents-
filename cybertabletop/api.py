import logging
import secrets
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from langgraph.types import Command
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cybertabletop import db, llm, pdf
from cybertabletop.config import settings
from cybertabletop.schemas import Account, Credentials, DecisionInput, Exercise, Registration, Review
from cybertabletop.workflow import TransactionCheckpoint, make_graph, now, presented_brief

logger = logging.getLogger(__name__)
passwords = PasswordHasher()
dummy_hash = passwords.hash(secrets.token_urlsafe(24))
bearer = HTTPBearer(auto_error=False)
DEMO_PASSWORD = "Demo-Cyber!2026"


def jwt_key():
    if len(settings.jwt_secret) >= 32:
        return settings.jwt_secret
    if settings.llm_mode != "demo" or db.engine.dialect.name != "sqlite":
        raise RuntimeError("JWT_SECRET doit compter au moins 32 caractères.")
    return demo_key


demo_key = secrets.token_urlsafe(48)


@asynccontextmanager
async def lifespan(_):
    jwt_key()
    with Session(db.engine) as session:
        if db.engine.dialect.name == "sqlite":
            db.Base.metadata.create_all(db.engine)
        if settings.llm_mode == "demo" and db.engine.dialect.name == "sqlite":
            for name, role in (("participant", "participant"), ("encadrant", "encadrant"), ("admin", "admin")):
                if session.scalar(select(db.User).where(db.User.username == name)) is None:
                    session.add(db.User(username=name, role=role,
                                        password_hash=passwords.hash(settings.admin_password or DEMO_PASSWORD)))
            session.commit()
    yield


app = FastAPI(title="CyberTabletop AI", version="0.1.0", lifespan=lifespan)


@app.exception_handler(llm.ProviderUnavailable)
async def provider_error(request, exc):
    return JSONResponse(status_code=503, content={
        "detail": f"{exc.agent} — {exc}",
        "agent": exc.agent,
        "attempts": exc.attempts,
    })


def database():
    with Session(db.engine) as session:
        yield session


def identity(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):

    try:
        if not credentials:
            raise ValueError
        payload = jwt.decode(credentials.credentials, jwt_key(), algorithms=["HS256"],
                             audience="cybertabletop", options={"require": ["exp", "sub", "aud"]})
        with Session(db.engine) as auth_session:
            user = auth_session.get(db.User, int(payload["sub"]))
            if user:
                auth_session.expunge(user)
                return user
    except (jwt.InvalidTokenError, ValueError):
        pass
    raise HTTPException(401, "Authentification requise", headers={"WWW-Authenticate": "Bearer"})


def allow(user, *roles):
    if user.role not in roles:
        raise HTTPException(403, "Accès refusé")


def find(session, uid, user, *, lock=False):
    query = select(db.Simulation).where(db.Simulation.id == uid)
    if user.role == "participant" or lock:
        query = query.where(db.Simulation.owner_id == user.id)
    if lock and db.engine.dialect.name == "postgresql":
        query = query.with_for_update()
    simulation = session.scalar(query)
    if not simulation:
        raise HTTPException(404, "Simulation introuvable")
    return simulation


def graph_config(uid):
    return {"configurable": {"thread_id": uid}}


def read_graph(simulation):
    graph = make_graph(TransactionCheckpoint(simulation.checkpoint))
    return graph.get_state(graph_config(simulation.id)).values


FOLLOW_UP = {
    "coordination": "Quels interlocuteurs associez-vous à ce nouvel arbitrage ?",
    "continuité": "Comment évaluez-vous les effets de cet arbitrage sur la continuité de service ?",
    "incertitude": "Quelle information modifierait votre décision à ce stade ?",
}

def view(simulation, state, user):
    plan = state["plan"]
    history = state["history"]
    active = len(history) < len(plan["events"])
    event = plan["events"][len(history)] if active else None
    return {
        "id": simulation.id, "owner_id": simulation.owner_id, "status": simulation.status, "title": plan["title"],
        "organization": plan["organization"], "context": plan["context"], "description": plan["description"],
        "objectives": plan["objectives"], "count": len(plan["events"]), "history": history,
        "providers": state["providers"], "evaluation": state.get("evaluation"), "report": state.get("report"),
        "event": {k: event[k] for k in ("title", "minute")} | {"brief": presented_brief(event, history), "index": len(history), "shown": state["shown"],
                 "follow_up": (history[-1].get("follow_up") or FOLLOW_UP.get(history[-1].get("focus"))) if history else None}
        if event else None,
        "can_decide": user.id == simulation.owner_id and user.role == "participant" and active,
    }


@app.get("/api/health")
def health():
    return {"status": "ok", "mode": settings.llm_mode, "database": db.engine.dialect.name}


@app.post("/api/auth/login")
def login(data: Credentials, session: Session = Depends(database)):
    user = session.scalar(select(db.User).where(db.User.username == data.username))
    try:
        passwords.verify(user.password_hash if user else dummy_hash, data.password)
    except VerificationError:
        raise HTTPException(401, "Identifiants incorrects") from None
    if not user:
        raise HTTPException(401, "Identifiants incorrects")
    return signed_session(user)


def signed_session(user):
    claims = {"sub": str(user.id), "aud": "cybertabletop", "exp": datetime.now(UTC) + timedelta(hours=8)}
    return {"token": jwt.encode(claims, jwt_key(), algorithm="HS256"),
            "username": user.username, "role": user.role}


def store_user(session, credentials, role):
    user = db.User(username=credentials.username, role=role, password_hash=passwords.hash(credentials.password))
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "Identifiant déjà utilisé") from None
    return user


@app.post("/api/auth/register", status_code=201)
def register(data: Registration, session: Session = Depends(database)):
    if data.username in {"admin", "encadrant", "participant"}:
        raise HTTPException(409, "Cet identifiant est réservé. Choisissez un autre nom.")
    return signed_session(store_user(session, data, "participant"))


@app.get("/api/users")
def users(user: db.User = Depends(identity), session: Session = Depends(database)):
    allow(user, "admin")
    return [{"id": u.id, "username": u.username, "role": u.role}
            for u in session.scalars(select(db.User).order_by(db.User.username))]


@app.post("/api/users", status_code=201)
def create_user(data: Account, user: db.User = Depends(identity), session: Session = Depends(database)):
    allow(user, "admin")
    account = store_user(session, data, data.role)
    return {"id": account.id, "username": account.username, "role": account.role}

@app.get("/api/simulations")
def simulations(user: db.User = Depends(identity), session: Session = Depends(database)):
    query = select(db.Simulation, db.Scenario, db.Evaluation.score, db.User.username).join(
        db.Scenario, db.Scenario.id == db.Simulation.scenario_id
    ).join(db.User, db.User.id == db.Simulation.owner_id).outerjoin(
        db.Evaluation, db.Evaluation.simulation_id == db.Simulation.id
    ).order_by(db.Simulation.created_at.desc())
    if user.role == "participant":
        query = query.where(db.Simulation.owner_id == user.id)
    return [{"id": s.id, "title": scenario.data["title"], "incident": scenario.incident, "score": score,
             "status": s.status, "participant": name, "created_at": s.created_at}
            for s, scenario, score, name in session.execute(query)]


@app.post("/api/simulations", status_code=201)
def start(data: Exercise, user: db.User = Depends(identity), session: Session = Depends(database)):
    allow(user, "participant")
    uid = str(uuid4())
    checkpoint = TransactionCheckpoint()
    state = make_graph(checkpoint).invoke({"configuration": data.model_dump()}, graph_config(uid))
    scenario = db.Scenario(incident=data.incident, data=state["plan"])
    session.add(scenario)
    session.flush()
    simulation = db.Simulation(id=uid, owner_id=user.id, scenario_id=scenario.id, checkpoint=checkpoint.export())
    session.add(simulation)
    session.flush()
    session.add_all([db.Event(simulation_id=uid, position=i, fictional_minute=event["minute"], data=event,
                              shown_at=datetime.fromisoformat(state["shown"]) if i == 0 else None)
                     for i, event in enumerate(state["plan"]["events"])])
    session.commit()
    logger.info("Simulation créée %s", uid)
    return view(simulation, state, user)


@app.get("/api/simulations/{uid}")
def detail(uid: str, user: db.User = Depends(identity), session: Session = Depends(database)):
    simulation = find(session, uid, user)
    return view(simulation, read_graph(simulation), user)


@app.post("/api/simulations/{uid}/decision")
def answer(uid: str, data: DecisionInput, user: db.User = Depends(identity), session: Session = Depends(database)):
    allow(user, "participant")
    answered_at = now()
    if db.engine.dialect.name == "sqlite":
        session.execute(text("BEGIN IMMEDIATE"))
    simulation = find(session, uid, user, lock=True)
    checkpoint = TransactionCheckpoint(simulation.checkpoint)
    graph = make_graph(checkpoint)
    config = graph_config(uid)
    history = graph.get_state(config).values["history"]
    if data.event < len(history) and history[data.event]["text"] == data.text:
        return view(simulation, graph.get_state(config).values, user)
    if simulation.status != "en cours" or data.event != len(history):
        raise HTTPException(409, "L'événement a changé. Rechargez la simulation.")
    state = graph.invoke(Command(resume={**data.model_dump(), "answered": answered_at}), config)
    simulation.checkpoint = checkpoint.export()
    entry = state["history"][-1]
    events = dict((event.position, event) for event in session.scalars(
        select(db.Event).where(db.Event.simulation_id == uid)
    ))
    session.add(db.Decision(event_id=events[data.event].id, text=data.text, consequence=entry["consequence"],
                            provider=entry["provider"], answered_at=datetime.fromisoformat(answered_at)))
    if "report" in state:
        evaluation = state["evaluation"]
        session.add(db.Evaluation(simulation_id=uid, score=evaluation["score"], data=evaluation))
        session.add(db.Report(simulation_id=uid, data=state["report"]))
        simulation.status = "terminée"
        logger.info("Simulation terminée %s", uid)
    else:
        events[data.event + 1].shown_at = datetime.fromisoformat(state["shown"])
    session.commit()
    return view(simulation, state, user)


@app.get("/api/simulations/{uid}/report.pdf")
def download(uid: str, user: db.User = Depends(identity), session: Session = Depends(database)):
    simulation = find(session, uid, user)
    if simulation.status != "terminée":
        raise HTTPException(409, "Le rapport est disponible après le dernier événement")
    return Response(pdf.render(view(simulation, read_graph(simulation), user)), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="cybertabletop-{simulation.id}.pdf"'})


@app.get("/api/stats")
def stats(user: db.User = Depends(identity), session: Session = Depends(database)):
    query = select(db.Scenario.incident, func.count(db.Simulation.id), func.count(db.Evaluation.score),
                   func.avg(db.Evaluation.score)).join(db.Simulation, db.Simulation.scenario_id == db.Scenario.id)
    query = query.outerjoin(db.Evaluation, db.Evaluation.simulation_id == db.Simulation.id)
    if user.role == "participant":
        query = query.where(db.Simulation.owner_id == user.id)
    return [{"incident": incident, "total": count, "completed": completed,
             "average": round(score, 1) if score is not None else None}
            for incident, count, completed, score in session.execute(query.group_by(db.Scenario.incident))]


@app.post("/api/benchmark")
def benchmark(user: db.User = Depends(identity)):
    allow(user, "admin", "encadrant")
    fixtures = [
        ("Je vérifie le périmètre et je préserve les journaux.", {"qualification", "preuves"}),
        ("Je notifie la cellule puis organise la restauration.", {"coordination", "reprise"}),
        ("Je prends connaissance du message.", set()),
    ]
    summaries = []
    for provider in ("ollama", "groq"):
        runs = []
        for decision, expected in fixtures:
            result, metrics = llm.call(
                provider, "Relève uniquement les critères mentionnés explicitement. source_ids est vide.",
                {"decision": decision, "critères": ["qualification", "confinement", "coordination", "preuves", "reprise"]}, Review, agent="comparaison", measure_ram=True,
            ) if settings.llm_mode != "demo" else (None, {"status": "mode démo", "json_valid": False})
            if result:
                actual = set(result.covered)
                metrics["quality"] = round(100 * len(actual & expected) / len(actual | expected), 1) if actual or expected else 100
            runs.append({"decision": decision, "expected": sorted(expected), **metrics})
        summaries.append({"provider": provider, "runs": runs})
    return summaries
