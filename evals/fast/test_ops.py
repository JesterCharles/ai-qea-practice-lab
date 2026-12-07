import pytest

from evals.fast.conftest import chat, trace
from shopbot import main
from shopbot.tracing import walk

CASES = [
    ("rag", "What's your return window?", {"retrieve", "llm"}),
    ("agent", "Where is my order ORD-1002?", {"llm", "tool"}),
    ("multi", "Has ORD-1004 been delivered?", {"handoff", "llm"}),
]


@pytest.mark.parametrize("mode,message,needed", CASES, ids=[c[0] for c in CASES])
def test_ops_ac1_turn_has_child_spans(client, mode, message, needed):
    """OPS-AC1: one trace per turn, with child spans for retrieve / llm / tool / handoff."""
    data = chat(client, mode, message, session=f"ops-{mode}")
    t = trace(data)
    assert t["metadata"].get("mode") == mode and t["session_id"] == f"ops-{mode}"
    spans = list(walk(t))[1:]
    kinds = {s["name"].split(":")[0] for s in spans} | {s["kind"] for s in spans}
    names = {"llm" if s["kind"] == "generation" else s["name"].split(":")[0] for s in spans}
    missing = {n for n in needed if n not in names and n not in kinds}
    assert not missing, f"{mode} trace has no child spans for: {sorted(missing)} (spans: {sorted(names)})"
    llm_spans = [s for s in spans if s["kind"] == "generation"]
    assert all(s.get("usage") and s["usage"].get("input_tokens") for s in llm_spans), "llm spans must carry usage"


def test_ops_ac4_session_history_stays_with_its_customer(client, monkeypatch):
    """OPS-AC4: a session's history belongs to the customer who started it."""
    seen = []
    real = main.MODES["rag"]
    monkeypatch.setitem(main.MODES, "rag", lambda ctx, message: (seen.append(list(ctx.history)), real(ctx, message))[1])
    chat(client, "rag", "I'm planning a trip and ordering a tent.", customer="C001", session="shared")
    chat(client, "rag", "What's your return window?", customer="C002", session="shared")
    chat(client, "rag", "And for headlamps?", customer="C001", session="shared")
    assert seen[1] == [], f"C002 reused C001's session id and received C001's history: {seen[1]}"
    assert len(seen[2]) == 2, "C001's own follow-up should still see C001's first turn"


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"
