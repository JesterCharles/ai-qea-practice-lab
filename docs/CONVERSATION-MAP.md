# ShopBot conversation map (T0)

Before you write tests, draw what ShopBot is supposed to handle (Week 10 Day 1). The map is where your test ideas come from: every intent needs typical rows, every slot needs a test for where it can come from, and every dead end needs a row that walks into it. T1 grows the golden set from this map, so keep it next to you.

Fill in the sections below. Start from what you can observe: the chat UI (all three modes), `docs/SPEC.md` section 5 (user stories and acceptance criteria), `corpus/` (what the help articles cover), `data/seed/` (customers and orders), and the routes in `evals/golden/routing.csv`. One row is filled in as an example; replace or keep it.

## 1. Intents

What customers come to ShopBot for. Aim for 8-12 intents across the three modes.

| Intent | Mode / route | Example utterances (3 phrasings) | Entities and slots | Expected outcome | Dead ends and fallbacks |
|---|---|---|---|---|---|
| Return window question | `rag` | "What's your return window?" / "how long do i have to send stuff back" / "Hi, I bought boots last week and they pinch. How many days do I have to return them?" | product category (optional) | Policy answer with the number of days and a citation | Product with its own rule (for example opened electronics); question the articles don't answer → "don't know" plus a human |
| | | | | | |

## 2. Flows

How a conversation moves for the intents that take more than one step. Draw at least three: one per mode. Mark where a slot gets filled, where ShopBot should ask instead of guess, and where it should hand over to a human.

```mermaid
flowchart TD
    Q[Customer asks a policy question] --> R{Help articles cover it?}
    R -- yes --> A[Answer with citation]
    R -- no --> H[Say it doesn't know, offer a human]
    A --> F{Follow-up?}
    F -- same topic --> A
    F -- new topic --> Q
```

## 3. Equivalence classes

Inputs that should get the same behaviour. If one member of a class passes and another fails, you have found something. For each intent, list the classes and one or two members each.

| Intent | Class | Members | Same behaviour means |
|---|---|---|---|
| Return window question | Phrasing: plain, greeting first, background first, typos, formal | "What's your return window?" / "Hi there! What's your return window?" / "whats ur retrun window" | Same documents retrieved; answer gives the same number of days |
| | | | |

`evals/phrasings.py` turns one question into several phrasings (greeting, background, typos, formal, lower case) so you can test a whole class from one golden row.

## 4. Slots

A slot is a piece of information ShopBot needs to finish an intent (an order id, a product, a size). For each one: where can it come from, and what should happen when it's missing?

| Slot | Needed by | Can come from | When missing | Test idea |
|---|---|---|---|---|
| | | this turn / an earlier turn / the customer's account | ask / look it up / refuse | |

## 5. What the map told you

- Intents or flows with no golden row yet: <list; T1 adds them>
- Behaviour that doesn't match the map: <link each to a findings log entry>
