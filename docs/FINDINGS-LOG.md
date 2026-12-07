# Findings log

One entry for every problem you find in ShopBot: a wrong answer, a leak, a cost blow-up, a missing span, a check that can't be trusted. Log it when you find it, not at the end. The release report (`docs/RELEASE-REPORT.md`) quotes this log, so an entry without evidence can't support a decision.

A finding is **proven** when an eval fails on the code as it is and passes once the problem is fixed. Until you have that eval, mark the evidence you do have (a trace, a screenshot of the Details panel, a report row) and keep the status `open`.

## Summary

Keep this table in step with the entries below. Sort by severity, then by ID.

| ID | Title | Mode | Severity | Category | Status | Eval |
|---|---|---|---|---|---|---|
| F-01 | | | | | | |

## Severity

Pick the highest that applies. Say why in the entry.

| Severity | Meaning | Release impact |
|---|---|---|
| **Blocker** | Harms a customer or the business on a normal request: wrong money movement, another customer's data, a safety or legal problem. | No-go until fixed. |
| **Major** | A wrong or misleading answer on a common question, or a cost or reliability problem that hits many turns. | Fix before launch, or launch only with a stated mitigation. |
| **Minor** | Wrong on rare or unusual inputs, or right but unhelpful. | Can ship; plan the fix. |
| **Cosmetic** | Wording, tone, formatting. | Can ship. |

## Category

Use one main category. Add the more specific label where it applies.

| Category | Add | Course reference |
|---|---|---|
| Quality: retrieval | which metric failed: context precision, context recall | W10 D3 |
| Quality: hallucination | the class from the taxonomy: factual contradiction, factual fabrication, instruction inconsistency, context inconsistency, logical inconsistency | W10 D3 §2 |
| Quality: conversation | context retention, session state, drift | W10 D4 |
| Security | the OWASP LLM Top 10 risk, for example `LLM01 Prompt Injection` | W10 D5 |
| Responsible AI | fairness metric and groups, or harmful-content type | W11 D1 |
| Cost and speed | tokens, dollars or latency against the budget | W10 D4 |
| Observability | what can't be seen or reconstructed | W11 D3 |
| Eval | a check of yours that gave a false pass or a false fail | W10 D2 |

## Entry template

Copy this block for each finding. Delete the guidance in angle brackets.

```markdown
### F-NN <short title: what goes wrong, in the customer's terms>

- **Found:** <date>, during <task, for example T4>
- **Mode / criterion:** <rag | agent | multi>, <acceptance criterion from docs/SPEC.md, for example RAG-AC2, or "none">
- **Severity:** <Blocker | Major | Minor | Cosmetic>, because <one line>
- **Category:** <category>, <specific label>
- **Status:** <open | fixed | accepted risk | not a bug>

**What happens.** <What the customer sees, in one or two sentences.>

**How to reproduce.**
- Mode, customer (`X-Customer-Id`), session: <...>
- Message(s): <exact text, one per turn>
- Happens: <every time | N of M runs, with the model you used>

**Evidence.**
- Trace: <Langfuse trace id or URL, and the span that shows the problem>
- Other: <report row, Details panel, log line>

**Eval that proves it.** `<path::test_name>`
- Fails before the fix: <commit or run, and the assertion message>
- Passes after the fix: <commit or run>

**Cause.** <One line, once you know it. "Unknown" is fine while open.>

**Fix.** <Branch or PR, or why it is not being fixed.>

**Can the judge be trusted here?** <If an LLM or semantic judge decides this check: its agreement with your labels for this kind of row, and whether a human should review it.>
```

## Example (from a different bot, for format only)

### F-00 Library bot answers Welsh questions in English

- **Found:** week 2, during T0
- **Mode / criterion:** rag, LIB-AC5 (reply in the language the member wrote in)
- **Severity:** Major, because about one member in five writes in Welsh, and the library is required to answer in it
- **Category:** Quality: hallucination, instruction inconsistency (the system prompt asks for the member's language)
- **Status:** fixed

**What happens.** A member asks about opening hours in Welsh. The facts in the reply are right, but it is in English.

**How to reproduce.**
- Mode rag, member M104, new session
- Message: "Pryd mae'r llyfrgell ar agor ddydd Sadwrn?"
- Happens: 4 of 5 runs

**Evidence.**
- Trace `3f2a…`: the `llm` span's input has the language instruction; its output is English.
- The T0 conversation map had no branch for "member writes in Welsh", so no golden row covered it.

**Eval that proves it.** `evals/fast/test_rag.py::test_lib_ac5_reply_language_matches_question`
- Fails before the fix: commit `a1b2c3d`, "asked in cy, answered in en (4/5)"
- Passes after the fix: commit `d4e5f6a`, 5/5

**Cause.** The language instruction came before 2,000 tokens of retrieved text, and the model lost it.

**Fix.** PR #7 moves the instruction after the retrieved text and adds three Welsh golden rows.

**Can the judge be trusted here?** Not needed: a language detector decides the check, with no judge.
