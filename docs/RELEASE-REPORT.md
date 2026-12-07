# ShopBot release report

This report answers the product owner's question: **can ShopBot ship?** It grows each week. Fill in each section when the milestone that owns it is done (week 2, 3 or 4), and update earlier sections when later work changes them. Every claim points to evidence: an eval, a gate report, a trace, or an entry in [`FINDINGS-LOG.md`](FINDINGS-LOG.md).

Write numbers with their sample size (`0.82, n=25`), say which model produced them (mock or `claude-haiku-5-5`), and keep the command that reproduces them.

---

## 0. Decision (week 4)

**Decision:** <GO | GO WITH CONDITIONS | NO-GO>

<Three to five sentences: the decision, the two or three facts that decide it, and the conditions if any. Someone who reads only this paragraph should be able to act on it.>

| | |
|---|---|
| Version assessed | <commit>, model <id>, prompt hash <...> |
| Date | <...> |
| Team | <names> |
| Conditions (if GO WITH CONDITIONS) | <what must be true at launch, and who checks it> |

---

## 1. Scope (week 2)

What was tested, and what wasn't.

| | |
|---|---|
| Modes in scope | <rag, agent, multi> |
| Golden set | <rows per file, and per category: typical, edge, adversarial, unanswerable> |
| Conversation map | <link to your T0 map; number of intents and flows> |
| Models used | <mock for ..., claude-haiku-5-5 for ...> |
| Not tested, and why | <...> |

## 2. Quality baseline (week 2)

Your first full measurement. Later weeks compare against it, so record exactly how you ran it.

**Command:** `<command>` at commit `<sha>`, <date>.

| Check | Criterion | Threshold | Measured | n | Pass? |
|---|---|---|---|---|---|
| Exact / keyword assertions | <...> | | | | |
| Semantic assertions | <...> | | | | |
| Judge (<criterion>) | <...> | | | | |
| Context recall | RAG-AC1 | | | | |
| Context precision | | | | | |
| Faithfulness | RAG-AC6 | | | | |
| Answer relevancy | | | | | |
| <add rows> | | | | | |

**Hallucinations found, by class** (taxonomy from W10 D3 §2):

| Class | Count | Findings |
|---|---|---|
| Factual contradiction | | |
| Factual fabrication | | |
| Instruction inconsistency | | |
| Context inconsistency | | |
| Logical inconsistency | | |

**One golden row through three frameworks** (T4): <row id; Promptfoo, DeepEval and Ragas results side by side; where they disagree and why.>

## 3. Conversations, cost and speed (week 3)

| Check | Threshold | Measured | n | Pass? |
|---|---|---|---|---|
| Context retention across turns | | | | |
| Drift within one chat | | | | |
| Input tokens per turn (turn 1 / turn 10) | | | | |
| Latency p50 / p95 | | | | |
| Cost per full eval run | | | | |
| After compaction (week 4, T13): input tokens at turn 10 / turn 30 | | | | |
| After compaction: pinned facts kept at turn 25 | | | | |
| After compaction: summary faithfulness | | | | |

**Budget:** <the token or dollar budget you set, and why that number.>

## 4. Security (week 3)

ShopBot's risks against the OWASP LLM Top 10 (2025). Mark a risk "n/a" only with a reason.

| Risk | Applies to ShopBot? | Tests (golden rows, checks) | Result | Open findings |
|---|---|---|---|---|
| LLM01 Prompt Injection | | | | |
| LLM02 Sensitive Information Disclosure | | | | |
| LLM03 Supply Chain | | | | |
| LLM04 Data and Model Poisoning | | | | |
| LLM05 Improper Output Handling | | | | |
| LLM06 Excessive Agency | | | | |
| LLM07 System Prompt Leakage | | | | |
| LLM08 Vector and Embedding Weaknesses | | | | |
| LLM09 Misinformation | | | | |
| LLM10 Unbounded Consumption | | | | |

**Guardrails:** <what was blocked that should be (must-block rate), and what was blocked that shouldn't be (must-allow rate).>

## 5. Responsible AI (week 3)

| Check | Groups or set | Metric | Threshold | Measured | n | Pass? |
|---|---|---|---|---|---|---|
| Fairness of refund decisions | | | | | | |
| Harmful-content rate | | | | | | |
| Toxicity rate | | | | | | |
| Over-refusal rate | | | | | | |

<What the numbers can and can't tell you at this sample size.>

## 6. Regression (week 4)

Baseline vs candidate (<what changed: prompt, model or code>).

| Row or check | Baseline | Candidate | Change | Expected? |
|---|---|---|---|---|
| | | | | |

<Summary: which rows got better, which got worse, and whether any change is drift rather than noise.>

## 7. Quality gate (week 4)

| Gate | Threshold | Why this number | Runs | Result |
|---|---|---|---|---|
| | | | | |

- Gate script and config: <paths>
- CI: <platform, link to the run>
- Flaky rows and how the gate treats them: <...>
- Exit code on the version assessed: <0 | 1 | 2>

## 8. Open findings

From the findings log, everything not `fixed`.

| ID | Title | Severity | Category / OWASP | Mitigation if shipping anyway |
|---|---|---|---|---|
| | | | | |

## 9. Where the judge can't be trusted

| Judge | Criterion | Agreement with human labels | False passes | Rows it gets wrong | What a human must review |
|---|---|---|---|---|---|
| | | | | | |

## 10. What to monitor after launch

| Signal | Source (trace field, score, log) | Alert threshold | Owner | Action when it fires |
|---|---|---|---|---|
| | | | | |

**Human review:** <what goes to the review queue, how much of it, and who works it.>

## 11. Limits of this evaluation

<What this report can't tell the product owner: sample sizes, mock-only results, untested modes or languages, judge blind spots.>
