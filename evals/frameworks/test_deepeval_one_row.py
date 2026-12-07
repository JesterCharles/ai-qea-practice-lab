"""DeepEval on one golden row. DeepEval wraps each check in a metric object and a test case.

Its built-in FaithfulnessMetric needs a judge model (S2 runs it live with evals/judge.py's ClaudeJudge). Here you
wrap the lab's offline semantic faithfulness in a custom metric, so the check runs in mock mode at no cost and
reports the DeepEval way.
"""

import pytest
from deepeval import assert_test
from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase

from evals.frameworks.conftest import chat
from evals.frameworks.one_row import ROW


class SemanticFaithfulness(BaseMetric):
    """Share of answer sentences supported by the retrieved chunks (evals.semantic.faithfulness)."""

    def __init__(self, threshold: float = 1.0, sentence_threshold: float = 0.80):
        self.threshold = threshold
        self.sentence_threshold = sentence_threshold  # use the one you chose in T3

    def measure(self, test_case: LLMTestCase) -> float:
        # TODO (T4): score test_case.actual_output against test_case.retrieval_context with
        # evals.semantic.faithfulness, set self.score, self.success and a self.reason that names the
        # unsupported sentences (evals.semantic.support tells you which).
        raise NotImplementedError("write SemanticFaithfulness.measure")

    async def a_measure(self, test_case: LLMTestCase) -> float:
        return self.measure(test_case)

    def is_successful(self) -> bool:
        return bool(self.success)

    @property
    def __name__(self):
        return "Semantic faithfulness"


def test_deepeval_semantic_faithfulness(client):
    data = chat(client, "rag", ROW["question"], session=ROW["id"])
    case = LLMTestCase(input=ROW["question"], actual_output=data["answer"], expected_output=ROW["expected_answer"],
                       retrieval_context=[c["text"] for c in data["debug"].get("chunks", [])])
    try:
        SemanticFaithfulness().measure(case)
    except NotImplementedError:
        pytest.skip("T4: write SemanticFaithfulness.measure first")
    assert_test(case, [SemanticFaithfulness()])
