import re
from datetime import datetime
from typing import Literal

from pydantic import Field, create_model

from cybertabletop import llm, rag
from cybertabletop.schemas import Consequence, ContinuingConsequence, Exercise, FinalConsequence, Narrative, Plan, Review, Scene

RUBRIC = {
    "qualification": (25, r"qualifi|périmètre|impact|inventori|vérifi|confirm"),
    "confinement": (30, r"isol|confin|bloqu|révoqu|filtr|quarant"),
    "coordination": (15, r"alert|escalad|notifi|communi|encadr|responsable"),
    "preuves": (15, r"journaux|preuve|horodat|traces|préserv|document"),
    "reprise": (15, r"restaur|reprise|secours|continuité|rétabli|sauvegarde"),
}
CRITERION_TEXT = {
    "qualification": "Confirmer les faits, le périmètre et l’impact.",
    "confinement": "Proposer une limitation proportionnée de la propagation ou de l’impact.",
    "coordination": "Coordonner les responsables et les interlocuteurs concernés.",
    "preuves": "Conserver les traces et documenter les constats.",
    "reprise": "Préparer la continuité ou la restauration et les vérifications.",
}
SIGNALS = {
    "Ransomware": "Plusieurs fichiers du partage commun deviennent illisibles.",
    "Phishing": "Plusieurs équipes signalent un message inhabituel demandant une validation de compte.",
    "Fuite de données": "Un contrôle interne relève un transfert inhabituel de dossiers sensibles.",
    "Compromission de compte administrateur": "Une session privilégiée inconnue apparaît dans le journal de supervision.",
    "DDoS": "Un service public ralentit pendant une hausse inhabituelle du trafic.",
    "Indisponibilité de système": "Des équipes perdent l'accès à une application essentielle.",
}
STEPS = [
    ("Signal initial", None, ["qualification", "coordination"]),
    ("Périmètre incertain", "Un second service signale un symptôme. Les équipes attendent une décision de limitation de l'impact.", ["qualification", "confinement"]),
    ("Préservation", "Le centre de supervision a regroupé les journaux. Leur délai de rétention est court.", ["preuves", "coordination"]),
    ("Continuité", "La direction demande des options pour maintenir une activité minimale et préparer le retour à la normale.", ["reprise", "coordination"]),
    ("Nouvel indice", "Un constat complémentaire exige une réévaluation du périmètre et des mesures de protection.", ["qualification", "confinement"]),
    ("Point de situation", "Les métiers demandent un point de situation et une trace écrite des arbitrages.", ["coordination", "preuves"]),
    ("Contrôles", "L'équipe d'exploitation demande des critères pour confirmer la reprise du service.", ["qualification", "reprise"]),
    ("Clôture", "Le comité d'incident prépare le retour d'expérience et le suivi des actions.", ["preuves", "reprise"]),
]


def scenario(configuration):
    config = Exercise.model_validate(configuration)
    sources = rag.search(f"{config.incident} {config.sector} incident response tabletop containment recovery")

    def demo():
        interval = {"Débutant": 15, "Intermédiaire": 10, "Avancé": 5}[config.difficulty]
        steps = STEPS[:config.count]
        if config.count < 4:
            steps[-1] = STEPS[3]
        return Plan.model_validate({
            "title": f"{config.incident} · {config.sector}",
            "organization": "Organisation fictive Orion",
            "context": f"Exercice {config.difficulty.lower()} dans le secteur {config.sector}. Une cellule de crise est disponible.",
            "description": SIGNALS[config.incident],
            "objectives": ["Prioriser les décisions", "Coordonner la cellule de crise", "Tracer la réponse"],
            "events": [{"title": title, "brief": text or SIGNALS[config.incident],
                        "minute": i * interval, "criteria": criteria}
                       for i, (title, text, criteria) in enumerate(steps)],
        })

    scenario_schema = create_model("ScenarioStructure", __base__=Plan,
                                   events=(list[Scene], Field(min_length=config.count, max_length=config.count)))
    plan, provider = llm.route(
        f"Crée exactement {config.count} événements de cellule de crise. Minutes strictement croissantes. "
        "Les événements sont des constats indépendants des décisions. Aucun événement ne doit supposer une action "
        "déjà prise par le participant ou son équipe. N’inclus aucune réponse attendue dans les briefs.",
        {"configuration": configuration, "extraits": sources}, scenario_schema, demo,
        agent="scénario", complex_task=True, accept=lambda result: len(result.events) == config.count,
    )
    return {"plan": plan.model_dump(), "scenario_sources": sources, "providers": {"scénario": provider}}


ACTIONS = {
    "confinement": (r"\b(?:isol|confin|bloqu|révoqu|filtr|quarant|désactiv|suspend)\w*",
        "L’exploitation évalue le périmètre de la restriction et signale un risque d’interruption.",
        "Quel impact de la restriction surveillez-vous sur le service touché ?"),
    "preuves": (r"\b(?:préserv|conserv|collect|export|sauvegard|document|horodat|archiv)\w*[^.!?]{0,60}\b(?:journaux|traces?|preuves?|éléments?|constats?)\b",
        "Le centre de supervision met les éléments signalés en réserve. Leur intégrité reste à vérifier.",
        "Quels éléments faut-il préserver pour pouvoir établir une chronologie fiable ?"),
    "reprise": (r"\b(?:restaur|rétabli|redémarr|réactiv|bascul|repren)\w*|\b(?:prépar|valid|test|vérifi|activ)\w*[^.!?]{0,40}\b(?:restauration|reprise|secours|sauvegardes?)\b",
        "L’exploitation étudie l’option de reprise. Le retour à la normale reste à confirmer.",
        "Quel contrôle vous permettrait de valider la reprise du service ?"),
    "coordination": (r"\b(?:alert|escalad|notifi|communiqu|coordonn|inform|contact|prévien|préven)\w*",
        "Les interlocuteurs sollicités attendent un point de situation avant leur prochain arbitrage.",
        "Quels interlocuteurs doivent recevoir le prochain point et que leur indiquez-vous ?"),
    "qualification": (r"\b(?:qualifi|vérifi|confirm|analys|inventori|identifi|examin|évalu|compar)\w*",
        "La supervision consolide le périmètre du signal. L’impact reste à confirmer.",
        "Quel constat vous permettrait de confirmer le périmètre ou l’impact de l’incident ?"),
}
REACTION_CUES = {
    "confinement": "Mentionne explicitement l’isolement ou la restriction et son effet probable.",
    "preuves": "Mentionne explicitement les journaux ou les preuves et leur état probable.",
    "reprise": "Mentionne explicitement la reprise ou les sauvegardes et leur effet probable.",
    "coordination": "Mentionne explicitement la cellule de crise ou la communication et son effet probable.",
    "qualification": "Mentionne explicitement le périmètre, le constat ou l’impact à confirmer.",
}
REACTION_TERMS = {
    "confinement": r"isol|confin|segment|propag|restriction|accès|révoqu|limitation|quarant",
    "preuves": r"journ|preuve|trace|intégrité|conserv|document|élément",
    "reprise": r"restaur|reprise|secours|sauvegard|rétabl|redémarr|continuité",
    "coordination": r"cellule|alert|notifi|interlocut|communication|coordonn|responsable|inform",
    "qualification": r"périmètre|impact|qualifi|constat|confirm|vérifi|analys|ampleur",
}
WAIT = r"\b(?:j[’']attends|je vais attendre|je temporise|je diffère|je reporte|attendre avant)\b"


def recognized_actions(decision):
    clauses = re.split(r"[.!?;,\n]|\b(?:mais|puis|et je)\b", decision.casefold())
    affirmative = [clause for clause in clauses
                   if not re.search(r"\b(?:pas|jamais|aucun[e]?|inutile de)\b", clause)
                   and not re.match(r"\s*(?:si\b|est-ce que\b)", clause)
                   and not re.search(WAIT, clause)]
    return [key for key, (pattern, _, _) in ACTIONS.items()
            if any(re.search(pattern, clause) for clause in affirmative)]


def simulate(event, decision, past, following):
    actions = recognized_actions(decision)

    def demo():
        if actions:
            primary = actions[0]
            observations = [ACTIONS[key][1] for key in actions]
            return Consequence(focus="continuité" if primary == "confinement" else primary,
                               observation=" ".join(observations),
                               follow_up=ACTIONS[primary][2] if following else None)
        if re.search(WAIT, decision.casefold()):
            return Consequence(
                observation="La cellule reste en observation. Le signal reste ouvert pendant le délai demandé.",
                follow_up="Quel signal déclencherait votre intervention et quand réévaluerez-vous la situation ?" if following else None,
            )
        return Consequence(
            observation="La cellule a reçu votre réponse. Elle attend une action concrète ou une confirmation avant d’en déduire un effet.",
            follow_up="Quelle action précise engagez-vous maintenant, et dans quel but ?" if following else None,
        )

    def relevant(candidate):
        observation = candidate.observation.casefold().strip()
        if actions and not re.search(REACTION_TERMS[actions[0]], observation):
            return False
        return all(observation != row["consequence"].casefold().strip() for row in past)

    schema = ContinuingConsequence if following else FinalConsequence
    next_instruction = (
        "Il reste un événement. Donne une question de suivi et un nouveau constat distinct. "
        if following else "C’est la dernière décision. Écris seulement observation pour conclure cette action. "
    )
    cue = REACTION_CUES[actions[0]] if actions else ""
    result, provider = llm.route(
        next_instruction + cue + " Commence par la décision actuelle. Dans observation, nomme son action principale et "
        "décris un effet plausible au conditionnel. Vérifie le thème fourni dans la décision. "
        "Une action refusée ou reportée ne s’est pas produite. N’ajoute aucune autre action accomplie, "
        "aucune résolution ni conformité juridique. En cas d’ambiguïté, demande une précision. "
        "Le sujet suivant sert de contexte pour la question et le nouveau constat, il n’a pas encore eu lieu.",
        {"événement actuel": {**event, "brief": event["brief"].split("\n\n", 1)[0][:370]},
         "décisions précédentes": [row["text"][:250] for row in past[-4:]],
         "sujet suivant": following.get("title") if following else None,
         "décision actuelle à traiter": decision}, schema, demo,
        agent="simulation", accept=relevant,
    )
    if isinstance(result, FinalConsequence):
        result = Consequence(observation=result.observation)
    return result, provider


def evaluate(plan, history):
    assessments = []
    references = []
    providers = []
    for event, record in zip(plan["events"], history, strict=True):
        sources = rag.search(f"{event['title']} {' '.join(event['criteria'])} {record['text'][:700]}")
        expected = event["criteria"]

        def demo():
            actions = recognized_actions(record["text"])
            covered = [key for key in expected if key in actions]
            if not actions:
                feedback = "Précisez l’action que vous engagez et son objectif pour cet événement."
            else:
                feedback = f"Actions repérées : {', '.join(actions)}."
                missing = [key for key in expected if key not in covered]
                if missing:
                    feedback += f" Critères à préciser pour cet événement : {', '.join(missing)}."
            return Review(covered=covered, feedback=feedback)
        source_id = Literal[tuple(range(len(sources)))] if sources else int
        review_schema = create_model(
            "ReviewForEvent", __base__=Review,
            covered=(list[Literal[tuple(expected)]], Field(max_length=len(expected))),
            source_ids=(list[source_id], Field(default_factory=list, max_length=len(sources))),
        )
        review, provider = llm.route(
            "Indique les critères explicitement traités par une action défensive pertinente. "
            "Relie le commentaire à une action ou omission précise. Pour source_ids, copie seulement les valeurs "
            "du champ id des extraits utilisés. N’utilise jamais les numéros de page comme identifiants. "
            "Si aucun extrait n’est utile, utilise une liste vide.",
            {"critères": {key: CRITERION_TEXT[key] for key in expected}, "decision": record["text"],
             "brief": record.get("brief", event["brief"]),
             "extraits": [{"id": index, **source} for index, source in enumerate(sources)]},
            review_schema, demo, agent="évaluation", complex_task=True,
            accept=lambda result: set(result.covered) <= set(expected)
            and all(0 <= i < len(sources) for i in result.source_ids),
        )
        providers.append(provider)
        used_sources = [sources[index] for index in dict.fromkeys(review.source_ids)]
        for source in used_sources:
            if source not in references:
                references.append(source)
        covered = set(review.covered)
        seconds = (datetime.fromisoformat(record["answered"]) - datetime.fromisoformat(record["shown"])).total_seconds()
        earned = sum(RUBRIC[key][0] for key in covered)
        maximum = sum(RUBRIC[key][0] for key in expected)
        assessments.append({"event": event["title"], "seconds": round(max(0, seconds), 2),
                            "fictional_minute": event["minute"], "covered": sorted(covered), "expected": expected,
                            "earned": earned, "maximum": maximum, "feedback": review.feedback,
                            "score": round(100 * earned / maximum, 1), "provider": provider,
                            "references": used_sources})
    duration = (datetime.fromisoformat(history[-1]["answered"]) - datetime.fromisoformat(history[0]["shown"])).total_seconds()
    total = sum(a["seconds"] for a in assessments)
    evaluation = {
        "details": assessments, "score": round(100 * sum(a["earned"] for a in assessments) / sum(a["maximum"] for a in assessments), 1),
        "compliance": round(100 * sum(len(a["covered"]) for a in assessments) / sum(len(a["expected"]) for a in assessments), 1),
        "average_seconds": round(total / len(assessments), 2), "total_seconds": round(duration, 2),
        "fictional_minutes": plan["events"][-1]["minute"] - plan["events"][0]["minute"], "references": references,
    }
    return evaluation, sorted(set(providers))


def postmortem(plan, evaluation, history, scenario_sources):
    covered = sorted({k for item in evaluation["details"] for k in item["covered"]})
    missing = sorted({k for item in evaluation["details"] for k in set(item["expected"]) - set(item["covered"])})

    def demo():
        return Narrative(summary="L'équipe a traité les événements de l'exercice fictif et consigné ses arbitrages.",
                         strengths=[f"Critère abordé : {key}." for key in covered],
                         gaps=[f"Critère à préciser : {key}." for key in missing],
                         recommendations=[f"Définir une action et un responsable pour le critère {key}." for key in missing]
                         or ["Rejouer l'exercice avec une équipe différente."])

    result, provider = llm.route(
        "Rédige une synthèse, les réussites, les lacunes et les recommandations à partir des décisions et de la "
        "chronologie. Ne crée aucune citation, aucun chiffre et aucune action non mentionnée.",
        {"titre": plan["title"], "organisation": plan["organization"], "chronologie": [
            {"événement": grade["event"], "minute_fictive": grade["fictional_minute"],
             "décision": row["text"][:500], "conséquence": row["consequence"][:350],
             "analyse": grade["feedback"][:250], "critères_traités": grade["covered"]}
            for row, grade in zip(history, evaluation["details"], strict=True)
         ]},
        Narrative, demo, agent="post-mortem", complex_task=True,
    )
    sources = evaluation["references"] + [r for r in scenario_sources if r not in evaluation["references"]]
    return {**result.model_dump(), "references": sources, "provider": provider}, provider
