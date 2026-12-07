"""Ragas on one golden row (worked example). Ragas scores one sample at a time with a metric object.

The ID-based metrics need no model: they compare the doc ids ShopBot retrieved with the ones the golden row
expects. Ragas' LLM metrics (Faithfulness, ResponseRelevancy) need a judge model; see S2 for the live version.
"""

import asyncio

from ragas import SingleTurnSample
from ragas.metrics import IDBasedContextPrecision, IDBasedContextRecall

from evals.frameworks.conftest import chat
from evals.frameworks.one_row import ROW


def test_ragas_context_recall_and_precision(client):
    data = chat(client, "rag", ROW["question"], session=ROW["id"])
    sample = SingleTurnSample(user_input=ROW["question"], response=data["answer"],
                              retrieved_context_ids=data["debug"].get("retrieved", []),
                              reference_context_ids=ROW["expected_doc_ids"])
    recall = asyncio.run(IDBasedContextRecall().single_turn_ascore(sample))
    precision = asyncio.run(IDBasedContextPrecision().single_turn_ascore(sample))
    print(f"\nRagas {ROW['id']}: context recall {recall:.2f}, context precision {precision:.2f}")
    assert recall >= 0.8, f"{ROW['id']}: Ragas ID-based context recall {recall:.2f} < 0.80"
    # TODO (T4): pick a precision threshold and assert it. What does precision mean when the same document
    # comes back as several chunks?
