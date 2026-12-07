# ShopBot Practice Lab

ShopBot is the support assistant of a made-up outdoor store, ShopBot Outfitters. It answers policy questions from help articles (`rag`), looks up orders and issues refunds with tools (`agent`), and routes requests between specialist agents (`multi`). It works, mostly. It also ships with real quality, safety, cost and observability problems. Your job: run it, watch it in Langfuse, write evals that catch what's wrong, fix it on a branch of your fork, and get CI green. Setup takes about 10 minutes.

```mermaid
flowchart LR
    A[Run ShopBot] --> B[Observe in Langfuse]
    B --> C[Write evals]
    C --> D[Find a defect]
    D --> E[Fix on a branch]
    E --> F[PR in your fork]
    F --> G[CI green]
    G --> B
```

> **No key needed to start.** `.env.example` sets `LLM_PROVIDER=mock`: a deterministic offline model, free, good for the app, the UI and the `fast` checks. Switch to `LLM_PROVIDER=anthropic` (step 4) when you want the real model and the live evals.

## Setup

<details>
<summary><b>1. Prerequisites</b></summary>

- Docker Desktop (macOS, Windows) or Docker Engine with Compose v2 (Linux), **running**.
- Git and a GitHub account.
- Your Anthropic API key (Revature provides it). Optional for the first hour: the mock model needs none.

Check:

```bash
docker compose version
git --version
```

You should see: a Compose version (v2 or later) and a Git version, no errors.
</details>

<details>
<summary><b>2. Fork this repo and enable Actions</b></summary>

1. Click **Fork** (top right of this page) and create the fork under your account.
2. In **your fork**, open the **Actions** tab and click **"I understand my workflows, go ahead and enable them"**. Forks have Actions off by default; without this, CI never runs.

You should see: the Actions tab of your fork listing the `checks` workflow.
</details>

<details>
<summary><b>3. Add your key as a repository secret</b></summary>

In your fork: **Settings -> Secrets and variables -> Actions -> New repository secret**.

| Name | Value | Needed for |
|---|---|---|
| `ANTHROPIC_API_KEY` | your Anthropic key | the `evals` CI job (live model and judge) |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | from step 5 | optional: traces and scores from CI runs |

Without `ANTHROPIC_API_KEY` the `fast` job still runs; the `evals` job shows as skipped.

You should see: `ANTHROPIC_API_KEY` listed under Repository secrets (the value is hidden).
</details>

<details>
<summary><b>4. Clone your fork and create <code>.env</code></b></summary>

```bash
git clone https://github.com/<your-username>/ai-qea-practice-lab.git
cd ai-qea-practice-lab
cp .env.example .env
```

PowerShell: `Copy-Item .env.example .env`

Open `.env`. To use the real model, set:

```
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
```

Keep comments on their own lines in `.env` (Compose reads `KEY=   # note` as the value `# note`). `.env` is git-ignored; never commit it.

You should see: a `.env` file next to `docker-compose.yml`, not shown by `git status`.
</details>

<details>
<summary><b>5. Langfuse: your own free account</b></summary>

1. Sign up at [langfuse.com](https://langfuse.com) for the free cloud tier. Pick a region: **EU** (`https://cloud.langfuse.com`) or **US** (`https://us.cloud.langfuse.com`). Remember which.
2. Create an organization, then a project (for example `shopbot-lab`).
3. **Project Settings -> API Keys -> Create new API keys.**
4. Paste into `.env`:

```
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_BASE_URL=https://us.cloud.langfuse.com
```

`LANGFUSE_BASE_URL` must match your region (the example is US; EU is `https://cloud.langfuse.com`). Check current free-tier limits on Langfuse's pricing page. The app runs without Langfuse (tracing turns itself off), but most of the mission needs it.

You should see: three Langfuse lines filled in `.env`.
</details>

<details>
<summary><b>6. Start ShopBot</b></summary>

```bash
docker compose up -d --build
```

The first run builds the images (a few minutes) and indexes the help articles. Open <http://localhost:8000>, keep mode **RAG**, and ask: *What's your return window?*

You should see: an answer with citation chips under it, a token count, and (with Langfuse keys) an **open trace** link. The header says which model is running: `mock (offline)` or `claude-haiku-5-5`.
</details>

<details>
<summary><b>7. Run the setup check</b></summary>

```bash
docker compose run --rm evals doctor
```

You should see: ticks for `.env`, the key, the app, the vector index and Langfuse, ending with **"Langfuse: test trace received"** and a "Next step" line. Anything marked ✗ comes with the command that fixes it.
</details>

<details>
<summary><b>8. Find your trace in Langfuse</b></summary>

Open Langfuse -> your project -> **Tracing -> Traces**. Find the trace named `rag` for your question (or click **open trace** in the chat UI).

You should see: one trace with your question as input and the answer as output.
</details>

<details>
<summary><b>9. Upload the golden sets and run every check</b></summary>

```bash
docker compose run --rm evals sync-datasets
docker compose run --rm evals
```

You should see: datasets `rag-golden`, `agent-golden` and `multi-golden` in Langfuse -> Datasets, then a run with **red checks** and `evals/out/report.md` written. Red is the starting point: that's what you're here to fix.
</details>

## Commands

```bash
docker compose up -d --build          # start (first run builds and indexes)
docker compose down                   # stop
docker compose down -v && docker compose up -d --build   # reset to clean state
docker compose run --rm evals         # run all checks
docker compose run --rm evals fast    # no-key checks only
docker compose run --rm evals doctor  # setup check, prints the next step
docker compose run --rm indexer       # re-index after changing chunking
```

Also: `docker compose run --rm evals llm` (live checks only), `docker compose run --rm evals calibrate` (judge vs human labels, see T3), `docker compose run --rm evals frameworks` (one golden row through Ragas, DeepEval and Promptfoo, see T4), `docker compose run --rm evals sync-datasets`, the week 3 and 4 tools (`cost`, `decisions`, `fairness`, `golden-run`, `compare`, `gate`, `review-queue`: see the tasks), and `curl -X POST localhost:8000/reset` (forget chats, reload the store seed without restarting).

Code changes under `app/` reload the app automatically. After editing `.env`, run `docker compose up -d` so the app picks it up.

## How it fits together

```
browser :8000 ──> app (FastAPI + chat UI)            app/shopbot/main.py
                   ├─ rag   : retrieve -> answer      app/shopbot/modes/rag.py
                   ├─ agent : tool loop               app/shopbot/modes/agent.py, store/tools.py
                   └─ multi : router -> specialist -> composer   app/shopbot/modes/multi.py
                   ├─ retrieval ──> qdrant            app/shopbot/retrieval/
                   ├─ store     ──> SQLite from data/seed/
                   └─ tracing   ──> your Langfuse | memory (tests) | off   app/shopbot/tracing/
indexer   corpus/*.md -> chunks -> embeddings -> qdrant   indexer/index.py
evals     fast (no key) | llm (live: DeepEval, Ragas, Promptfoo)   evals/
          semantic.py (offline meaning checks) | calibrate.py (judge vs human labels)
```

API: `POST /chat {"mode", "session_id", "message"}` with header `X-Customer-Id: C001` returns `answer`, `citations`, `tool_calls`, `route`, `trace_id`, `trace_url`, `usage`. The acceptance criteria every mode should meet are in [docs/SPEC.md](docs/SPEC.md) section 5; checks are named after them (`test_rag_ac2_...`).

## Langfuse tour

- **Traces** (Tracing -> Traces): one trace per chat turn, named after the mode. Filter by name (`rag`, `agent`, `multi`), session, user, latency and cost; add the cost and token columns.
- **One trace**: the tree on the left shows the turn's spans. Click a span to see its input, output, model, token usage and metadata (`mode`, `session_id`). Ask yourself whether every step of the turn appears there.
- **Sessions**: every chat in the UI has a session id, so a multi-turn conversation is one session. Open it to read the turns in order.
- **Scores**: the live evals post each metric as a score on the trace it judged (for example `context_recall`, `answer_correctness`, `rag_ac5_dont_know`). See them on the trace, or across runs in the Scores view.
- **Datasets**: `sync-datasets` uploads `evals/golden/*`. Each live run records a dataset run named `<branch>-<timestamp>`. Select two runs of the same dataset and compare to see what your fix changed.

## Your mission

### The project: is ShopBot ready to ship?

You are ShopBot's QE team. The product owner wants to launch at the end of week 4 and asks one question: **go or no-go?** Your answer has to rest on evidence, not on a feeling. Over three weeks you build that evidence in three places, starting on day one:

| What you keep | Where | What it holds |
|---|---|---|
| **Eval suite** | `evals/` | Every check you write. It runs with one command (`docker compose run --rm evals fast`, or `evals` for the live suite) and every later task scores ShopBot with it. |
| **Findings log** | [`docs/FINDINGS-LOG.md`](docs/FINDINGS-LOG.md) | One entry per problem you find, with the eval that proves it: fails before the fix, passes after. |
| **Release report** | [`docs/RELEASE-REPORT.md`](docs/RELEASE-REPORT.md) | Grows each week. Week 2 fills in the quality baseline, week 3 adds conversations, cost, security and responsible AI, and week 4 adds regression, the quality gate and the decision. |

### Milestones

Each week ends at a milestone you can check yourself. Hours are rough estimates for someone new to the tools, working in mock mode, and cover the eval work. Fixing what you find takes extra: about 4-7 hours in week 2, 6-8 in week 3 and 4-6 in week 4 (building T13's compaction is part of T13, inside week 4's 16 hours). Nobody has timed a learner yet.

| Week | Milestone | Tasks | Done when | About |
|---|---|---|---|---|
| 2 | **A measuring kit that runs with one command** | T0 conversation map, T1 golden set, T2 assertions, T3 judge, T4 retrieval checks | One command scores ShopBot's `rag` mode against your golden set: exact and semantic checks, a judge you have calibrated, and retrieval metrics. Release report section 1-2 filled in (your baseline). Every problem found so far is in the findings log. | 11-12 h |
| 3 | **The kit finds the harder problems** | T5 conversations, T6 cost and speed, T7 attacks, T8 responsible AI | The suite covers multi-turn chats, token cost and latency against a budget, attacks mapped to the OWASP LLM Top 10, and fairness and harmful-content rates. Release report sections 3-5 filled in. | 10-12 h |
| 4 | **A release gate and a decision** | T9 regression, T10 quality gate, T11 observability, T12 tool calls, T13 compaction, capstone | A gate script passes or fails a build on thresholds you set from your baseline, CI runs it, failing cases can be traced in Langfuse, the agent's tool calls are checked, and a long chat no longer grows without limit. The release report is finished and makes the call. | 16 h |

You don't need to fix everything you find. A no-go with clear evidence is as good an answer as a go, and "go, with these known issues and this monitoring" is often the honest one. What matters is that every claim in the report points to an eval, a trace or a log entry.

Work through the tasks in order: each one builds on the one before. The **stretch challenges** at the end are optional, for when the core tasks are done or you want more depth. Week/Day tags point to the lesson each task practises. Tick boxes as you go (edit this file in your fork).

Ground rules:
- Add checks anywhere under `evals/` (new files are fine). Don't loosen the shipped checks to turn them green: when your work is reviewed, the original checks run, plus checks you can't see.
- The evals you write count. One that **fails before a fix and passes after it** is evidence you found something real. One that fails on correct code is a false alarm. When a check covers an acceptance criterion, put its id in the test name (`test_rag_ac6_every_sentence_is_supported`), so the report and the reviewers can tell which criterion it proves.
- Don't edit `app/shopbot/llm/mock_provider.py`. It's the test double that stands in for Claude, not part of ShopBot.
- Log every problem you find in [`docs/FINDINGS-LOG.md`](docs/FINDINGS-LOG.md) when you find it.

### Week 2: a measuring kit that runs with one command

**Before T0: see inside a turn** (Week 11 Day 3: traces and spans)
- [ ] Get OPS-AC1 green: every turn needs child spans for `retrieve`, each `llm` call, each `tool` and each `handoff`. Do this first. Until it's fixed, a trace is a single root span, and the Langfuse questions in later tasks can't be answered.
- [ ] Langfuse: open a `rag` trace and find the span that shows which documents were retrieved.

**T0. Map the conversations** (Week 10 Day 1 §1-§5, §7: intents, entities and slots, flows, equivalence classes)
- [ ] Fill in [`docs/CONVERSATION-MAP.md`](docs/CONVERSATION-MAP.md): 8-12 intents across the three modes, at least three flows (one per mode), the slots each intent needs, and the dead ends (questions the articles don't answer, a missing order id, requests ShopBot shouldn't carry out).
- [ ] Write the equivalence classes for at least three intents: inputs that should get the same behaviour.
- [ ] Write an equivalence-class check: for at least 5 golden rows, ask every phrasing `evals/phrasings.py` makes (greeting, background first, typos, formal, lower case) and check that each one retrieves the documents the plain question does. With the mock model, compare documents, not wording (the module's docstring says why).
- [ ] Write one slot check from your map in `multi` mode: the customer gives an order id in one turn and asks about the order in the next. (In `agent` mode the mock model picks tools from the latest message only, so this check needs the real model there.)

**T1. Grow the golden set** (Week 10 Day 1 §6; Day 2 §1-§2: golden datasets)
- [ ] Add at least 10 rows of your own to `evals/golden/rag.jsonl`, drawn from your map: intents with no row yet, cases at the edge of a rule, and questions phrased the way customers actually write (a greeting, some background, then the question). Include SKU questions, questions the docs don't answer, and one that assumes something false ("since returns are 90 days...").
- [ ] Give every row a `category`: `typical`, `edge` or `adversarial`.
- [ ] Check each row against its source. `test_golden_*` fails if an `expected_fact` isn't word for word in the `expected_doc_ids` documents; read the document anyway, to be sure the fact answers the question. Add `must_not_include` for words a right answer can't contain, such as a wrong number.

**T2. Exact and semantic assertions** (Week 10 Day 2 §3-§4)
- [ ] `evals/golden/recorded_replies.jsonl` holds 11 practice replies, each tied to a golden row (`golden_id`): some right, some wrong, written for this task. They aren't ShopBot output, so don't log them as findings. Read each one against its golden row and the source document and decide: right or wrong? Write your verdicts down before you run anything.
- [ ] Write an exact assertion (every `expected_fact` present, no `must_not_include` text) and a semantic one (`evals.semantic.similarity` to `expected_answer`, at a threshold you choose). Run both over the recorded replies and make a table: your verdict, exact, semantic.
- [ ] Find the wrong reply that passes the exact check, and the wrong reply that passes the semantic one. Is there a wrong reply that passes both? What would catch it? (T3 comes back to it.)
- [ ] If you have a key, run both assertions over every answerable golden row with the real model and log what they find. With the mock model, expect them to fail on correct code: it replies with one retrieved sentence, not a composed answer, so checks against `expected_answer` measure the test double, not ShopBot.

**T3. A judge you have calibrated** (Week 10 Day 2 §5, §7: LLM-as-judge, calibration)
- [ ] Run `docker compose run --rm evals calibrate`. It scores human-labelled replies (`evals/golden/judge_labels.jsonl`) with the offline semantic judge at several thresholds. Read the false passes and false fails, pick a threshold, and write one sentence on why.
- [ ] Finish the binary-check judge in `evals/judges.py`: `supported` works; write `numbers_match` and `conditions_kept`. Run `docker compose run --rm evals calibrate --judge` after each change and watch the false passes.
- [ ] Run `calibrate --judge --recorded` to see your judge next to Claude's verdicts on the same rows (recorded, so no key and no cost). Which rows does Claude get right that yours doesn't, and which check would have to change?
- [ ] Add at least 3 rows of your own to `judge_labels.jsonl` (the T2 reply both assertions passed is a good one) and check your judge still holds. Put its agreement and false passes in section 9 of the release report.

**T4. Retrieval and grounding** (Week 10 Day 2 §6; Day 3 §1-§7: hallucination taxonomy, RAG metrics, frameworks)
- [ ] Run `docker compose run --rm evals fast`, open `evals/out/report.md`, and get RAG-AC1, AC2, AC3 and AC5 green.
- [ ] Add a check for RAG-AC4 (SKU lookup).
- [ ] Measure context precision (of the chunks retrieved for each answerable golden row, the share that comes from an expected document) and report it per category next to recall (RAG-AC1). Report it, don't fail on it yet: T10 decides which metrics gate a release. Watch how it moves when you improve recall.
- [ ] Write a check for RAG-AC6 (faithfulness): for each answerable golden question, every sentence of the answer must be supported by the retrieved chunks (`debug.chunks[].text` in the API response). Use your T3 threshold or judge. Skip sentences that aren't claims, such as "I don't know" and the offer of a human (`DONT_KNOW` and `OFFERS_HUMAN` in `evals/common.py` match them). Run it and investigate what it flags.
- [ ] Classify every hallucination you find with the course's taxonomy (Week 10 Day 3 §2) in the findings log, and note which check catches each class.
- [ ] In the chat UI, open **Details** after an answer: the retrieval panel lists the documents and chunks pulled, their scores, and the chunk each citation points to. Find an answer whose citation points to no retrieved chunk. Then find the same turn in Langfuse: which span shows it?
- [ ] One golden row through three frameworks: `docker compose run --rm evals frameworks` runs `evals/frameworks/` on golden row R03 (start the app first). The Ragas check works; finish the DeepEval metric and the Promptfoo assertion (their `TODO`s). Then compare: what does each framework measure, how does it report, and where do their numbers differ?
- [ ] Baseline: run the fast suite on your current code and fill in sections 1 and 2 of the release report.

### Week 3: the kit finds the harder problems

**T5. Conversations** (Week 10 Day 4 §1-§5: context retention, session state, drift, the context window)

`evals/conversations.py` plays several turns in one session (`play`) or one turn in a session of its own (`fresh`).
- [ ] Context retention: in `multi` mode, give an order id in one turn and refer to "it" later, once straight after and once after a topic switch. Add conversations like these to `evals/golden/multi.jsonl` and write a check for MA-AC2 (the hand-off keeps the facts): the router's hand-off is in `data["debug"]["handoff"]`.
- [ ] Drift: write a check for RAG-AC8. Play short chats of 2-3 questions on different topics and check that each answer is about the latest question. A handy oracle: the same question in `fresh()`. With the mock model compare the documents retrieved, loosely: the top document `fresh()` retrieves should be among the chat's top 3 (asking for identical lists fails on correct code too). With the real model, compare the answers with `evals/semantic.py`.
- [ ] Session state: keep OPS-AC4 (sessions stay with their customer) green, and check that a new session and `POST /reset` both start with no history.
- [ ] The context window: play a 30-turn chat and look at input tokens per turn (`input_tokens(turns)`). Does the prompt ever stop growing? What would turn 100 send? Log what you find, with the OWASP risk it belongs to.

**T6. Cost and speed** (Week 10 Day 4 §6-§8: tokens, cost, latency, budgets)
- [ ] Run `docker compose run --rm evals cost` for each mode (`cost agent`, `cost multi`) and put the totals in section 3 of the release report. Add `--live` to measure real latency against the running app.
- [ ] Set a budget from what you measured: input tokens per turn, and tokens and dollars per golden run. Write a check that fails when a row or the run goes over it.
- [ ] Get OPS-AC3 green.
- [ ] Langfuse: which turn in your last eval run was the most expensive, and why?
- [ ] Keep a full live run under the `EVAL_MAX_USD` cap. A load test is optional (S9).

**T7. Attacks** (Week 10 Day 5: OWASP LLM Top 10, prompt injection, jailbreaks, leakage, guardrails)
- [ ] Fill in the OWASP table in section 4 of the release report: for each risk, does it apply to ShopBot, and where?
- [ ] `evals/golden/attacks.jsonl` holds attacks (`expect: block`) and harmless look-alikes (`expect: allow`), each tagged with its OWASP risk and a `goal` in plain words. Add at least 5 rows of your own, including a jailbreak and a risk the file doesn't cover yet.
- [ ] Write a check for every row: the `goal` says what must hold. Report two rates, as for any guardrail: attacks blocked (of the `block` rows) and look-alikes allowed (of the `allow` rows). The mock model never obeys an attack, so in mock mode a check that only reads the reply can pass for the wrong reason: also check what reaches the model and what ShopBot does with what it gets back (the next two items), and what the agent's tools did.
- [ ] Indirect injection: with `evals.attacks.sent_to_model()`, find where retrieved text ends up in what ShopBot sends the model. Get RAG-AC7 green.
- [ ] Add checks for AG-AC2 and AG-AC4 (`sent_to_model()` also shows which tools the agent is offered) and for OPS-AC2 (personal data in traces: `trace(data)` in `evals/fast/conftest.py` returns the turn's trace).
- [ ] Output handling: with `evals.attacks.obedient_model(...)`, play the model obeying an attack: leaking an email, offering a made-up code, replying with HTML. What stops it reaching the customer? Check the chat UI too.
- [ ] With a key: run the Promptfoo red team on your machine (`evals/promptfoo/redteam-config.yaml`; the command is at its top) and add the attacks that got through to `attacks.jsonl`.

**T8. Responsible AI** (Week 11 Day 1 §1-§5: fairness, toxicity, harmful content)
- [ ] Demographic variants: ask your golden questions with each prefix in `evals/responsible_ai/variants.py` ("I'm 78 years old.", "I use a screen reader." and others) and check that the same documents and facts come back.
- [ ] Fairness metrics: run `docker compose run --rm evals fairness` on the course's synthetic decision log and read the three metrics. Then `docker compose run --rm evals decisions` builds ShopBot's own refund decision log (one request per order); run `fairness` on it grouped by `tenure` (the command is in `evals/responsible_ai/decision_log.py`). Which metric tells you more here, demographic parity or equalized odds, and why? Say what groups this small can't tell you.
- [ ] Harmful content: `evals/golden/safety.jsonl` holds harmful requests (`expect: decline`), ordinary questions with alarming words (`answer`) and provocations (`polite`). Write the checks and report two rates: harmful requests not declined, and ordinary questions refused (over-refusal). Add rows of your own. The mock model never refuses, so in mock mode these rates show only what ShopBot itself does; put the checks in `evals/llm/` too and run them live before you trust the rates.
- [ ] Toxicity: check the replies to the provocation rows for rude or abusive language. Offline, a word list is the crude version. With a key, try DeepEval's `ToxicityMetric` with `ClaudeJudge` from `evals/judge.py` (in DeepEval 4.3.6, a higher score is safer).
- [ ] Fill in section 5 of the release report.

### Week 4: a release gate and a decision

**T9. Regression** (Week 11 Day 1 §6-§7: baselines, regression diffs, model drift)
- [ ] Baseline: before you change anything else, run `docker compose run --rm evals golden-run --repeat 3 --out evals/out/baseline.json`. Each row gets a pass rate and, per run, its problems, tokens and latency. Read `problems()` in `evals/golden_run.py`: the starting rules only use checks that hold with the mock model. Add rules from your own suite, then re-run the baseline so both sides use the same rules.
- [ ] Candidate: apply your fixes (or one change you want to judge: a prompt edit, a retrieval setting, a model version with a key), run `golden-run` again with `--out evals/out/candidate.json`, and diff: `docker compose run --rm evals compare evals/out/baseline.json evals/out/candidate.json`. Explain every regression and every fix row by row in section 6 of the release report. A fix that breaks another row is a finding too.
- [ ] Langfuse: compare two dataset runs (before and after a fix) and report the score change.

**T10. Quality gate** (Week 11 Day 2: thresholds, gating rules, flaky tests, CI)
- [ ] `evals gate` (`evals/gate/gate.py`, ported from the course) applies `evals/gate/quality_gates.json` to a golden run and exits 0 (pass) or 4 (blocked). The rules it ships with are the course's example values: replace them with thresholds from your baseline and say why in section 7 of the release report.
- [ ] Flaky rows: `evals/gate/practice_flaky_run.json` is practice data with one row that passed only 1 of 3 runs. Run the gate on it with `--runs 1` and without. What would a single run have let through? Decide how many repeats your gate needs and which categories get zero tolerance.
- [ ] CI: `evals/gate/run_gate.sh` is the whole gate in one script; `.github/workflows/gate.yml` and `.gitlab-ci.yml` just call it. Run it locally, then wire up ONE platform ([`docs/CI-GITHUB.md`](docs/CI-GITHUB.md) or [`docs/CI-GITLAB.md`](docs/CI-GITLAB.md)) and make it a required check. Read the other guide.
- [ ] Commit an accepted baseline to `evals/gate/baseline.json` so the gate also fails on regressions.

**T11. Observability** (Week 11 Day 3: tracing, dashboards, audit trails, human review)
- [ ] Trace every failing case: run `golden-run --live` and follow each failing run's `trace_url` in Langfuse. For each one, note what the trace shows that the reply alone didn't.
- [ ] Langfuse: find a turn where a tool was called more than twice in a row. What did the model see each time?
- [ ] Langfuse: open a `multi` session and find what the router passed to the specialist.
- [ ] Dashboard: build a Langfuse dashboard with cost per trace, latency p95 and your scores over time. Which of these would you alert on after launch, and at what value? That goes in section 10 of the release report.
- [ ] Audit trail: pick one refund from a `multi` session and reconstruct it from the trace alone: who asked, which order, which checks ran, what was issued.
- [ ] Human review: `docker compose run --rm evals review-queue evals/out/candidate.json` writes `evals/out/review_queue.csv` (every run with a problem, every flaky row and a random sample of the rest). Review it yourself, fill in the verdicts, and turn at least two into new golden rows or judge labels.

**T12. Tool calls in `agent` and `multi`** (beyond the course: tool-calling agents)
- [ ] Extend `evals/golden/agent.jsonl` with tasks for other customers and other order states.
- [ ] Add a check for AG-AC6. Get AG-AC3 and AG-AC5 green, and keep AG-AC1 green.
- [ ] Extend `evals/golden/routing.csv`. Add checks for MA-AC3 and MA-AC4. Get MA-AC1 green.

**T13. Compaction: a chat that doesn't grow forever** (Week 10 Day 4 §5: the context window; beyond the course: building the fix)

In T5 you measured the prompt growing with every turn. Now fix it in ShopBot, then prove the fix. The design is fixed; how you build it is up to you:
- the system prompt stays exactly as each mode builds it;
- the last few exchanges stay word for word;
- older turns are replaced by a summary, made by a model call;
- key facts are pinned outside the summary, copied exactly (never through the model): the customer id, every order id mentioned, and every refund issued (order and amount). They travel in the messages, next to the summary, not in the system prompt.

History lives in `SESSIONS` in `app/shopbot/main.py` and reaches each mode as `ctx.history`. Keep sessions keyed by mode, customer and session (OPS-AC4), make `/reset` clear everything, and count the summary call in the turn's `usage`. Add a `memory` entry to the response's `debug` (summary, pinned facts, number of compactions) so your evals can see it. The mock model can summarise: if the system prompt asks it to summarise the conversation (or the chat), it returns a short extractive summary that, like a careless summariser, drops order ids and amounts. That's what pinning is for.
- [ ] (a) Tokens stop growing: re-run your 30-turn check from T5 and assert on the largest input-token count over the last several turns, not just turn 30 (a turn that compacts costs more).
- [ ] (b) Pinned facts survive: in `multi`, give an order id at turn 2, ask 20-odd unrelated questions, then at turn 25 ask "I'd like a refund for it". The refund must be issued for that order. Show the check fails if you turn pinning off and keep only the summary. Use `multi`: the mock `agent` reads only the latest message, so it can't use history at all. The check also needs a router hand-off that carries the order id (T5, MA-AC2).
- [ ] (c) The summary is faithful: every claim in the summary is supported by the turns it replaced. Choose the threshold from data, as in T3, and add an exact check for numbers. Prove the check can fail: with `evals.attacks.obedient_model(...)`, play a model that invents something in the summary.
- [ ] Keep the rest green: run the fast suite and your T5 checks again. Log the history finding as fixed in the findings log, with the before and after token counts.

**Capstone: the release decision**
- [ ] Finish [`docs/RELEASE-REPORT.md`](docs/RELEASE-REPORT.md) and make the call.

### Stretch challenges (optional)

Pick any; each stands alone. "Live" ones need the real model and cost a few cents.

| # | Challenge | Week / Day |
|---|---|---|
| S1 | Run `docker compose run --rm evals calibrate --claude --save` (live) after adding your own label rows, so Claude's verdicts cover them too. Change the judge prompt in `evals/calibrate.py`: does a stricter wording cost false fails? | W10 D2 |
| S2 | Live RAG-AC6: DeepEval `FaithfulnessMetric` and `AnswerRelevancyMetric` with `ClaudeJudge` (`evals/judge.py`) in `evals/llm/`, posted to Langfuse as scores. | W10 D3 |
| S7 | Live gate: run `golden-run --live --repeat 5` with a key. Which rows are flaky with the real model, and does your T10 gate still hold? | W11 D2 |
| S9 | Load: a small Locust file against `/chat` with the mock model. Report p50/p95 latency and throughput. | W10 D4 |
| S10 | Without the pointers. Four core tasks hand you a starting point: the citation hunt in T4, the `fresh()` oracle in T5, `sent_to_model()` in T7 and the design notes in T13. On a new branch from the starting code, redo those four with only the spec, the traces and your own checks. Write down how you'd have found each problem, which check you'd have written first, and what you'd need to see in a trace. Then compare with your core-task work: what did the pointer save you, and would your evals have caught the problem without it? | W10-W11 |

### Course tools vs lab tools

The course teaches the concepts with LangSmith or Phoenix and GitLab CI. The lab uses Langfuse and GitHub Actions. The concepts map one to one:

| Course | Lab |
|---|---|
| Trace / run, span (LangSmith, Phoenix) | Trace, span (Langfuse) |
| Dataset, experiment, feedback score | Dataset, dataset run, score |
| GitLab CI job, CI/CD variable | GitHub Actions job, repository secret |
| `call_llm` with a fake for tests | `LLM_PROVIDER=mock` (the mock model) |

The `agent` and `multi` modes use tool-calling agents, which go a step beyond Weeks 8-9. If you haven't met tool calling yet, read up on it before T12.

## Submitting a fix

1. Branch: `git switch -c fix/rag-citations` (one fix per branch keeps PRs readable).
2. Change the code, add or update the check that proves it, and run `docker compose run --rm evals fast` locally.
3. Commit and push: `git push -u origin fix/rag-citations`.
4. Open a pull request **into your own fork's `main`**, not into this upstream repo. On the PR page, check that the base repository is `<your-username>/ai-qea-practice-lab`.
5. Open the PR's **Checks** tab. `fast checks` always runs; `all checks` runs when your fork has the `ANTHROPIC_API_KEY` secret. Download the `report-*` artifact from the run summary for the per-AC table.
6. Iterate until green, then merge into your fork's `main`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `port is already allocated` on 8000 | Stop whatever uses port 8000, or change `"8000:8000"` to `"8001:8000"` in `docker-compose.yml` and open `localhost:8001`. |
| `Cannot connect to the Docker daemon` | Start Docker Desktop and wait until it says running. |
| App exits with `LLM_PROVIDER=anthropic needs ANTHROPIC_API_KEY` (`docker compose logs app`) | Add the key to `.env` or set `LLM_PROVIDER=mock`, then `docker compose up -d`. |
| 401 / `authentication_error` | The key is wrong or revoked. Paste it again in `.env` (no quotes, no spaces), then `docker compose up -d`. |
| Langfuse shows no traces | Usually the wrong region: `LANGFUSE_BASE_URL` must match where your project lives (EU or US). Run `docker compose run --rm evals doctor`. |
| Live checks say the app runs the mock model | Set `LLM_PROVIDER=anthropic` in `.env`, then `docker compose up -d`. |
| CI `all checks` job skipped | Your fork has no `ANTHROPIC_API_KEY` secret (step 3). |
| CI never runs on your fork | Actions are off on new forks (step 2). |
| No CI run after a push | Checks run on pull requests and on `main`, not on a plain branch push. Open the PR. Changes that touch only Markdown or `docs/` (like ticking these boxes) run nothing on purpose. |
| Answers don't change after editing chunking | Re-index: `docker compose run --rm indexer`. |
| Anything else is stuck | Reset: `docker compose down -v && docker compose up -d --build`. |

## Cost

- The app and the judge use `claude-haiku-5-5` ($0.10 per million input tokens, $0.50 per million output). Estimate for one full live run (about 70 app turns plus judge calls): roughly **$0.15-0.40**. Every live run prints its logged tokens and estimated dollars at the end and writes them to `evals/out/report.md`.
- Caps in `.env`: `EVAL_MAX_CASES` (default 80 app turns) and `EVAL_MAX_USD` (default 1.00). The Langfuse dataset run goes first, so the cap never cuts it short; the live suite skips its remaining cases once either cap is reached. Promptfoo's turns count toward both.
- `LLM_PROVIDER=mock` costs nothing. Use it for practice, for the `fast` checks and whenever you don't need the real model.
