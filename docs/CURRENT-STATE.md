# Where this lab came from

The lab grows out of **ShopBot** from the course repo
[`JesterCharles/ai-qea-content`](https://github.com/JesterCharles/ai-qea-content),
`examples/week-10/shopbot/` (commit `af671ac`, Weeks 10-11). This page records what
ShopBot was, what this repo reuses, and what is new.

## ShopBot in ai-qea-content (as found)

| Area | What it is |
|---|---|
| Location | `examples/week-10/shopbot/` inside the course content repo |
| Model | `shared/llm.py: call_llm(prompt, system=...)`, a provider-neutral stub learners wire up themselves. Offline runs use `fake_llm.py`, a keyword-driven test double |
| Modes | One: a single-turn RAG support bot with a JSON reply contract (`intent`, `slots`, `reply`) |
| Retrieval | Keyword overlap over paragraphs of 4 Markdown docs (`docs/`), `k=2`. No vector store |
| Store | A 3-entry in-memory dict of order statuses |
| Evals | `golden.jsonl` (exact checks, `must_include`), semantic similarity + LLM-as-judge (`evaluators.py`), judge calibration, DeepEval through a custom `DeepEvalBaseLLM` wrapper, Ragas ID-based context recall/precision + fact recall (`rag_eval.py`), Promptfoo with a Python provider, red-team config |
| Run | `pip install -r requirements.txt`, pytest, Python scripts. No containers |
| Observability | Token estimate (chars / 4) per call; LangSmith / Phoenix pinned in requirements for lessons |
| CI | Week 11 example gate script (`examples/week-11/ci/gate.py`); no workflow for ShopBot itself |

## What this repo reuses

- The ShopBot persona and the idea of a store support bot with policy docs, order lookups and refunds.
- The **mock model** approach: a deterministic double that reads the prompt it is sent, so the whole harness runs with no key. Rewritten here as a provider (`app/shopbot/llm/mock_provider.py`) that also speaks tool use and structured output.
- The **judge wrapper** pattern (`DeepEvalBaseLLM` subclass), now pointed at Claude and never sending `temperature`.
- **Fact recall** (`must_include`-style facts checked against retrieved text) and Ragas ID-based context recall.
- Promptfoo with a Python provider, and the token-cost report idea.
- Library versions the course verified: DeepEval 4.3.6, Ragas 0.4.4, Promptfoo 0.126.0, pytest 9.2.

## What is new here

- Own repo, forkable, Docker Compose (one command up / down / reset).
- Claude via the official `anthropic` SDK, or `LLM_PROVIDER=mock` offline.
- Three modes: `rag`, `agent` (tool loop over a SQLite mock store), `multi` (router, specialists, composer).
- Qdrant + local `fastembed` embeddings instead of keyword overlap; a 50-doc corpus with front matter.
- Langfuse tracing (each learner's own free cloud account), eval scores and datasets in Langfuse.
- `fast` (no key) and `llm` (live) check suites, cost caps, `doctor`, `sync-datasets`, and a GitHub Actions workflow for forks.
