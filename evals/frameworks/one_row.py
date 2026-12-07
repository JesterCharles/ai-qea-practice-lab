"""The golden row that T4 sends through Ragas, DeepEval and Promptfoo (Week 10 Day 3 §4-§6).

One row, three frameworks, so you can compare what each one measures and how it reports, instead of learning
three tools from their tutorials. To use another row of evals/golden/rag.jsonl, set GOLDEN_ROW (or change
ROW_ID) for the Ragas and DeepEval checks, and edit the test in promptfooconfig.yaml to match: Promptfoo reads
its rows from that file, not from here.

    docker compose run --rm evals frameworks          # Ragas + DeepEval (pytest), then Promptfoo
"""

from __future__ import annotations

import os

from evals.common import load_jsonl

ROW_ID = os.getenv("GOLDEN_ROW", "R03")
ROW = next(g for g in load_jsonl("rag.jsonl") if g["id"] == ROW_ID)
