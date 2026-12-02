import argparse
import json
import logging
from pathlib import Path
from uuid import uuid4

from langgraph.types import Command
from pydantic import BaseModel

from cybertabletop import llm, pdf
from cybertabletop.config import ROOT, settings
from cybertabletop.workflow import TransactionCheckpoint, make_graph, now, presented_brief


class Probe(BaseModel):
    message: str


def exercise(provider, output, first_event_only=False):
    settings.llm_mode = provider
    config = {"configurable": {"thread_id": str(uuid4())}}
    saver = TransactionCheckpoint()
    graph = make_graph(saver)
    state = graph.invoke({"configuration": {
        "incident": "Ransomware", "sector": "Santé", "difficulty": "Intermédiaire", "count": 2,
    }}, config)
    print("Scénario validé.", flush=True)

    # Branch from the identical checkpoint to compare the effects of two decisions.
    opening = saver.export()
    impacts = []
    developments = []
    first_branch = None
    for index, text in enumerate([
        "J’isole les postes affectés du reste du réseau et je préviens la cellule de crise.",
        "Je maintiens le service en observation et conserve les journaux avant de décider.",
    ]):
        restored = TransactionCheckpoint(opening)
        branch = make_graph(restored)
        state = branch.invoke(Command(resume={"event": 0, "text": text, "answered": now()}), config)
        impacts.append(state["history"][0]["consequence"])
        developments.append(presented_brief(state["plan"]["events"][1], state["history"]))
        if index == 0:
            first_branch = restored.export()

    if first_event_only:
        return {"fournisseurs": {"scénario": state["providers"]["scénario"], "simulation": state["history"][0]["provider"]},
                "conséquences_distinctes": impacts[0] != impacts[1], "conséquences": impacts,
                "événements_suivants_distincts": developments[0] != developments[1], "événements_suivants": developments}

    final = make_graph(TransactionCheckpoint(first_branch))
    state = final.invoke(Command(resume={"event": 1, "text":
        "Je vérifie les sauvegardes, prépare une reprise ciblée et informe les responsables métier.",
        "answered": now()}), config)
    providers = dict(state["providers"], simulation=sorted({row["provider"] for row in state["history"]}))
    if any(name != provider for names in providers.values() for name in ([names] if isinstance(names, str) else names)):
        raise RuntimeError("Fournisseur inattendu dans le workflow.")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(pdf.render({"title": state["plan"]["title"], **state}))
    return {"fournisseurs": providers, "conséquences_distinctes": impacts[0] != impacts[1],
            "conséquences": impacts, "événements_suivants_distincts": developments[0] != developments[1],
            "événements_suivants": developments, "score": state["evaluation"]["score"],
            "sources_évaluation": [(r["document"], r["page"]) for r in state["evaluation"]["references"]],
            "sources_rapport": [(r["document"], r["page"]) for r in state["report"]["references"]],
            "pdf": str(output)}


def main():
    parser = argparse.ArgumentParser(description="Vérifie les fournisseurs sans afficher les secrets.")
    parser.add_argument("--config", action="store_true")
    parser.add_argument("--provider", choices=["groq", "ollama"])
    exercise_group = parser.add_mutually_exclusive_group()
    exercise_group.add_argument("--exercise", action="store_true")
    exercise_group.add_argument("--first-event", action="store_true", help="Teste le scénario et les deux branches du premier événement")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    if args.config:
        print(json.dumps({
            "env_file_exists": (ROOT / ".env").exists(), "mode": settings.llm_mode,
            "groq_key_configured": bool(settings.groq_api_key), "groq_model": settings.groq_model,
            "ollama_model": settings.ollama_model, "jwt_secret_configured": len(settings.jwt_secret) >= 32,
            "rag_index_exists": (ROOT / "runtime" / "rag-index.txt").exists(),
            "timeout_seconds": settings.llm_timeout,
        }, indent=2))
    if (args.exercise or args.first_event) and not args.provider:
        parser.error("--exercise et --first-event nécessitent --provider")
    if args.provider:
        if args.exercise or args.first_event:
            try:
                report = exercise(args.provider, ROOT / "runtime" / f"Verification_{args.provider}.pdf", args.first_event)
            except llm.ProviderUnavailable as exc:
                parser.exit(1, f"{exc.agent} — {exc}\n")
            print(json.dumps(report, ensure_ascii=True, indent=2))
            if not (report["conséquences_distinctes"] and report["événements_suivants_distincts"]):
                raise SystemExit(1)
        else:
            _, metrics = llm.call(args.provider, "Réponds avec la chaîne OK dans le champ message.", {},
                                  Probe, agent="test-connexion", accept=lambda result: result.message.strip() == "OK")
            print(json.dumps(metrics, ensure_ascii=True, indent=2))
            if metrics["code"] != "ok":
                raise SystemExit(1)
    if not (args.config or args.provider):
        parser.error("Indiquez --config ou --provider")


if __name__ == "__main__":
    main()
