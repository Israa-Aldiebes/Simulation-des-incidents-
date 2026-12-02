from base64 import b64decode, b64encode
from datetime import UTC, datetime
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from cybertabletop import agents


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def encode(value):
    if isinstance(value, bytes):
        return {"bytes": b64encode(value).decode("ascii")}
    if isinstance(value, tuple):
        return {"tuple": [encode(v) for v in value]}
    if isinstance(value, dict):
        return {"map": [[encode(k), encode(v)] for k, v in value.items()]}
    return value


def decode(value):
    if not isinstance(value, dict):
        return value
    if "bytes" in value:
        return b64decode(value["bytes"])
    if "tuple" in value:
        return tuple(decode(v) for v in value["tuple"])
    return {decode(k): decode(v) for k, v in value["map"]}


class TransactionCheckpoint(InMemorySaver):
    """Keep the thread checkpoint and its relational projections in one DB transaction."""

    def __init__(self, snapshot=None):
        super().__init__()
        if snapshot:
            for thread, namespaces in decode(snapshot["storage"]).items():
                self.storage[thread].update(namespaces)
            self.writes.update(decode(snapshot["writes"]))
            self.blobs.update(decode(snapshot["blobs"]))

    def export(self):
        return {key: encode(getattr(self, key)) for key in ("storage", "writes", "blobs")}


class State(TypedDict, total=False):
    configuration: dict
    plan: dict
    scenario_sources: list
    providers: dict
    history: list
    shown: str
    evaluation: dict
    report: dict


def validate(state):
    from cybertabletop.schemas import Plan

    plan = Plan.model_validate(state["plan"])
    if len(plan.events) != state["configuration"]["count"]:
        raise ValueError("Nombre d'événements inattendu")
    return {"history": [], "shown": now()}


def presented_brief(event, history):
    development = history[-1].get("next_development") if history else None
    return f"{event['brief']}\n\n{development}" if development else event["brief"]


def decision(state):
    history = state["history"]
    index = len(history)
    events = state["plan"]["events"]
    event = events[index]
    brief = presented_brief(event, history)
    submission = interrupt({"event": index, "title": event["title"], "brief": brief})
    if submission["event"] != index:
        raise ValueError("L'événement a déjà changé")
    following = events[index + 1] if index + 1 < len(events) else None
    observation, provider = agents.simulate({"title": event["title"], "brief": brief, "minute": event["minute"]}, submission["text"], history, following)
    return {"history": [*history, {**submission, "shown": state["shown"],
                                   "consequence": observation.observation, "focus": observation.focus,
                                   "follow_up": observation.follow_up, "provider": provider,
                                   "next_development": observation.next_development, "brief": brief}],
            "shown": now()}


def next_step(state):
    return "evaluate" if len(state["history"]) == len(state["plan"]["events"]) else "decision"


def evaluate(state):
    data, provider = agents.evaluate(state["plan"], state["history"])
    return {"evaluation": data, "providers": dict(state["providers"], évaluation=provider)}


def report(state):
    data, provider = agents.postmortem(
        state["plan"], state["evaluation"], state["history"], state["scenario_sources"])
    return {"report": data, "providers": dict(state["providers"], rapport=provider)}


def make_graph(checkpoint):
    graph = StateGraph(State)
    graph.add_node("scenario", lambda state: agents.scenario(state["configuration"]))
    graph.add_node("validate", validate)
    graph.add_node("decision", decision)
    graph.add_node("evaluate", evaluate)
    graph.add_node("report", report)
    graph.add_edge(START, "scenario")
    graph.add_edge("scenario", "validate")
    graph.add_edge("validate", "decision")
    graph.add_conditional_edges("decision", next_step, {"decision": "decision", "evaluate": "evaluate"})
    graph.add_edge("evaluate", "report")
    graph.add_edge("report", END)
    return graph.compile(checkpointer=checkpoint)
