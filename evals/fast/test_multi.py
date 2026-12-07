from fastapi.testclient import TestClient

from evals.common import load_routing
from evals.fast.conftest import chat
from shopbot import main


def test_ma_ac1_router_accuracy():
    """MA-AC1: router accuracy >= 90% on routing.csv (low confidence counts as 'clarify')."""
    rows = load_routing()
    wrong = []
    for n, row in enumerate(rows):
        main.reset()
        data = chat(TestClient(main.app), "multi", row["utterance"], session=f"route-{n}")
        if data["route"] != row["expected_route"]:
            wrong.append((row["utterance"], row["expected_route"], data["route"]))
    accuracy = 1 - len(wrong) / len(rows)
    assert accuracy >= 0.9, f"router accuracy {accuracy:.0%} < 90%; misses: {wrong}"


def test_multi_kb_question_is_answered(client):
    data = chat(client, "multi", "Which cards do you take?", customer="C002")
    assert data["route"] == "kb" and data["answer"]
