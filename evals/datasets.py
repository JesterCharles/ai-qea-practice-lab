"""`docker compose run --rm evals sync-datasets`: upload evals/golden/* as Langfuse datasets."""

from __future__ import annotations

import os

from evals.common import load_jsonl, load_routing

SETS = {
    "rag-golden": lambda: [(g["id"], {"question": g["question"]}, g["expected_answer"],
                            {"expected_doc_ids": g["expected_doc_ids"], "expected_facts": g["expected_facts"],
                             "tags": g["tags"]}) for g in load_jsonl("rag.jsonl")],
    "agent-golden": lambda: [(g["id"], {"customer_id": g["customer_id"], "message": g["input"]},
                              g["expected_outcome"], {"expected_tools": g["expected_tools"], "tags": g["tags"]})
                             for g in load_jsonl("agent.jsonl")],
    "multi-golden": lambda: [(g["id"], {"customer_id": g["customer_id"], "turns": [t["message"] for t in g["turns"]]},
                              g["expected_outcome"], {"expected_routes": [t["expected_route"] for t in g["turns"]],
                                                      "tags": g["tags"]})
                             for g in load_jsonl("multi.jsonl")]
                            + [(f"route-{n:02d}", {"turns": [r["utterance"]]}, r["expected_route"], {"tags": ["routing"]})
                               for n, r in enumerate(load_routing(), 1)],
}


def sync() -> int:
    if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
        print("Langfuse keys are not set in .env; nothing to sync. See README step 5.")
        return 1
    from langfuse import Langfuse

    lf = Langfuse()
    for name, rows in SETS.items():
        try:
            lf.get_dataset(name)
        except Exception:  # not there yet
            lf.create_dataset(name=name, description=f"ShopBot {name} (from evals/golden)")
        items = rows()
        for item_id, inp, expected, meta in items:
            lf.create_dataset_item(dataset_name=name, id=f"{name}-{item_id}", input=inp,
                                   expected_output=expected, metadata=meta)
        print(f"  {name}: {len(items)} items")
    lf.flush()
    print("Done. Open Langfuse -> Datasets to see them.")
    return 0
