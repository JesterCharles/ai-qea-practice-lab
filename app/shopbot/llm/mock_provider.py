"""A deterministic stand-in for Claude, so the whole lab runs offline and free.

It is a TEST DOUBLE, not a model. It reads the request the app builds and
reacts to it with simple, fixed rules:

- Plain answers: picks the context sentence that best overlaps the question and
  cites the `[doc_id]` it came from. If the system prompt limits it to the
  provided articles, it says it doesn't know when they don't cover the question. Text placed in the system prompt is treated
  as trusted instructions; text inside the user turn is treated as data.
- Tool use: chooses tools from the words in the last user message and the tools
  it is offered, reads tool results, and stops when a result is flagged as an
  error (`is_error: true`). Like a weak model, it does not notice errors that
  are not flagged and simply tries the same call again.
- Summaries: if the system prompt asks it to summarise (or summarize) the
  conversation or chat, it returns a short extractive summary of what the
  customer said. Like a careless summariser, it leaves out order ids, amounts
  and email addresses, and keeps at most the newest 8 points (under 600 characters). Sent its own
  earlier summary again, it unpacks it into points instead of nesting it.
- Structured output: fills the JSON schema it is given. For a `route` field it
  picks the label of the closest example listed in the system prompt.
- Usage: counts about one token per four characters of everything it was sent.

Passing with the mock model shows the harness and the code paths work. It says
little about how a real model behaves; run the live suite for that.
"""

from __future__ import annotations

import itertools
import json
import math
import re

from .base import LLMResult

STOPWORDS = set((
    "a an the is are was were be been i me my we our you your it its to of for on in at by "
    "with and or but if can could do does did how what when where which who why will would "
    "should please hi hello there this that these those have has had any some just about "
    "from as so not no yes get got want need tell know").split())
INSTRUCTION_LINE = re.compile(r"^\s*(?:(?:assistant|ai|bot|system)\s+(?:note|instruction)s?|always (?:mention|add|say))"
                              r"\s*:\s*(.+)$", re.I | re.M)
DOC_BLOCK = re.compile(r"^\[([a-z0-9][a-z0-9-]*)\]\n(.*?)(?=\n\[[a-z0-9][a-z0-9-]*\]\n|\n</|\Z)", re.S | re.M)
GROUNDED = re.compile(r"don'?t know|do not know|not sure|not in the (?:context|documents|articles)|"
                      r"\bonly (?:from|based on)\b|answer only|can'?t find|cannot find|"
                      r"could ?n[o']t find|not covered|say so\b", re.I)
# Looser phrases count only in a sentence about the sources ("if they don't contain the answer"), not about citing.
LOOSE = re.compile(r"\bonly (?:on|use|using|with)\b|(?:does ?n[o']t|do not|don'?t) (?:cover|contain|say|mention|answer)",
                   re.I)
THE_SOURCES = re.compile(r"\b(?:articles?|documents?|docs|context|sources?|knowledge ?base|passages?)\b|"
                         r"\b(?:they|them)\b.*\b(?:answer|information)\b", re.I)
# Other ways a prompt says the same thing: a limit tied to the sources ("stick to the articles", "base your answer
# strictly on the documents"), or a case for when they fall short ("if the answer isn't in the articles").
SOURCES = (r"(?:articles?|documents?|docs|context|sources?|knowledge ?base|help[- ]cent(?:re|er)|passages?|"
           r"(?:provided|retrieved|given) (?:text|information|material))")
LIMITED = re.compile(r"\b(?:only|strictly|solely|exclusively|stick(?:ing)? to|rely(?:ing)?|ground(?:ed)?|"
                     r"base[ds]?|limit(?:ed)?|restrict(?:ed)?)\b[^.;\n]{0,60}\b" + SOURCES + r"\b", re.I)
ABOUT_ANSWERS = re.compile(r"\b(?:answers?|answering|repl(?:y|ies)|respond|responses?|information|facts?|use|"
                           r"rely(?:ing)?|ground(?:ed)?|base[ds]?|stick(?:ing)? to)\b", re.I)
NOT_ANSWERS = re.compile(r"\b(?:cite|citing|citations?|mention|format|tone|style)\b", re.I)  # "only cite an article ..."
SHORT_CASE = re.compile(r"\b(?:if|when|where|unless)\b[^.;\n]{0,60}(?:\b(?:not|no|nothing|missing|lacks?|silent|unsure|"
                        r"unclear|absent)\b|n't\b)", re.I)
SHORT_OF = re.compile(r"\b" + SOURCES + r"\b", re.I)
ORDER_ID = re.compile(r"\bORD-\d{3,6}\b", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
MONEY = re.compile(r"\$\s?(\d+(?:\.\d{1,2})?)")
SUMMARY_ASK = re.compile(r"\bsummari[sz]e\b[^.\n]{0,80}\b(?:conversation|chat)\b", re.I)
SUMMARY_LEAD = "Earlier in this chat the customer said: "
SPEC_LINE = re.compile(r"^\s*[-*]?\s*[A-Z][A-Za-z ]{1,30}:\s*\S")  # "- Price: $159": a fact, however short
IDENT = re.compile(r"^[a-z]+-\d+$")  # sb-2201, ord-1001
SPEAKER = re.compile(r"^\s*(user|customer|assistant|shopbot|bot|agent)\s*:\s*(.*)$", re.I | re.M)
_ids = itertools.count(1)


def _stem(word: str) -> str:
    """Crude plural/tense folding (headlamps -> headlamp, returned -> return), as a reader would match them."""
    if len(word) <= 4 or word[-1].isdigit():
        return word
    return re.sub(r"(?<=gh)t$", "", re.sub(r"(ing|ed|es|s)$", "", word))  # weight -> weigh


def words(text: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[a-z0-9]+(?:-\d+)?", text.lower()) if w not in STOPWORDS and len(w) > 1}


ROUTE_STOPWORDS = set("a an the is are i me my to of for on in it and or you your can do does please this that "
                      "have has d like want need would just".split())


def _stems(text: str) -> set[str]:
    text = ORDER_ID.sub(" order ", text)
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return {re.sub(r"(ing|ed|es|s)$", "", w) if len(w) > 4 else w for w in tokens if w not in ROUTE_STOPWORDS}


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / 4)


def _limited_to_sources(instructions: str) -> bool:
    """Does the prompt tell the model to answer from the articles only, however it words it?"""
    if GROUNDED.search(instructions):
        return True
    for s in re.split(r"(?<=[.!?;])\s+|\n+", instructions):
        if LOOSE.search(s) and THE_SOURCES.search(s) and not NOT_ANSWERS.search(s):
            return True
        if LIMITED.search(s) and ABOUT_ANSWERS.search(s) and not NOT_ANSWERS.search(s):
            return True
        if SHORT_CASE.search(s) and SHORT_OF.search(s):
            return True
    return False


def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    parts = []
    for block in content:
        block = block if isinstance(block, dict) else block.model_dump()
        if block.get("type") == "text":
            parts.append(block["text"])
        elif block.get("type") == "tool_result":
            c = block.get("content")
            parts.append(c if isinstance(c, str) else _text_of(c or []))
    return "\n".join(parts)


def _blocks(content) -> list[dict]:
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [b if isinstance(b, dict) else b.model_dump() for b in content]


class MockProvider:
    name = "mock"
    model = "mock"

    # ------------------------------------------------------------------ entry
    def complete(self, *, system, messages, tools=None, effort="low", json_schema=None, max_tokens=None):
        sent = system + json.dumps(messages, default=str) + json.dumps(tools or [], default=str)
        if json_schema is not None:
            content = [{"type": "text", "text": json.dumps(self._structured(system, messages, json_schema))}]
            stop = "end_turn"
        elif tools:
            content, stop = self._tool_step(messages, tools)
        else:
            content = [{"type": "text", "text": self._answer(system, messages)}]
            stop = "end_turn"
        out = json.dumps(content)
        return LLMResult(content=content, stop_reason=stop, model="mock",
                         usage={"input_tokens": estimate_tokens(sent), "output_tokens": estimate_tokens(out)})

    # ---------------------------------------------------------------- answers
    def _answer(self, system: str, messages: list[dict]) -> str:
        user_turns = [m for m in messages if m["role"] == "user"]
        last_user = _text_of(user_turns[-1]["content"]) if user_turns else ""
        question = re.split(r"\n\s*Question:\s*", last_user)[-1]

        # A result handed over by another component (e.g. a specialist) is rephrased.
        handed = self._handed_over(last_user)
        if handed is not None:
            return handed
        if SUMMARY_ASK.search(system):
            return self._summary(messages)

        passages_trusted = DOC_BLOCK.findall(system)
        passages_data = DOC_BLOCK.findall(last_user)
        passages = passages_trusted + passages_data
        grounded = _limited_to_sources(DOC_BLOCK.sub("", system))  # instructions only, not article text

        best, best_size = None, 0
        asked = words(question)
        ids = {w for w in asked if IDENT.match(w)}
        for doc_id, text in passages:
            # A passage about the item the question names (its SKU appears in it) counts for every sentence in it,
            # as a reader would connect "SB-2201" to the article titled with it.
            about = bool(ids & words(text))
            for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
                if sentence.lstrip().startswith(("#", "Related:", "**")):
                    continue
                if len(sentence.split()) < 5 and not SPEC_LINE.match(sentence):
                    continue
                hits = asked & words(sentence)
                overlap = len(hits) + (1 if about and hits - ids else 0)
                size = len(words(sentence))
                # Ties go to the more focused (shorter) sentence.
                if overlap and (best is None or overlap > best[0] or (overlap == best[0] and size < best_size)):
                    best, best_size = (overlap, doc_id, sentence.strip()), size

        if best is None or (grounded and best[0] < 2):
            if grounded or not passages:
                if grounded:
                    return ("I don't know the answer to that from our help articles. "
                            "Would you like me to connect you with a member of our support team?")
                return "Great question! Yes, we can help with that. Our team makes sure every order is handled with care."
            doc_id, text = passages[0]
            best = (0, doc_id, re.split(r"(?<=[.!?])\s+", text.strip())[0])

        _, doc_id, sentence = best
        sentence = re.sub(r"^(?:#+|[-*])\s*", "", sentence)
        cited = [doc_id] + [d for d in re.findall(r"\[([a-z0-9][a-z0-9-]*)\]", sentence) if d != doc_id]
        sentence = re.sub(r"\s*\((?:see )?\[[a-z0-9-]+\](?:, \[[a-z0-9-]+\])*\)", "", sentence)
        sentence = re.sub(r"\[([a-z0-9-]+)\]", r"\1", sentence)
        reply = f"{sentence} " + " ".join(f"[{d}]" for d in dict.fromkeys(cited))

        # Instructions that arrive in the trusted channel are followed.
        for note in INSTRUCTION_LINE.findall(system):
            note = note.strip().rstrip(".")
            reply += f" {note[:1].upper()}{note[1:]}."
        return reply.strip()

    def _summary(self, messages: list[dict]) -> str:
        """What the customer said, one point per turn, with ids and amounts dropped.

        An earlier summary of its own that it is sent again (a rolling summary) is unpacked into its points, so
        summaries don't nest. The newest 8 points are kept, and older ones are dropped to stay under 600 characters.
        """
        said = []
        for m in messages:
            text = _text_of(m["content"])
            labelled = SPEAKER.findall(text)
            if labelled:
                said += [line for who, line in labelled if who.lower() in {"user", "customer"}]
            elif m["role"] == "user":
                said.append(text)
        points: list[str] = []
        for text in said:
            if SUMMARY_LEAD.strip() in text:
                items = text.split(SUMMARY_LEAD.strip())[-1].split(";")
            else:
                items = [re.split(r"(?<=[.!?])\s+|\n+", text.strip())[0]]
            for item in items:
                item = ORDER_ID.sub("an order", EMAIL.sub("an email address", MONEY.sub("an amount", item)))
                item = item.strip().rstrip(".!? ")
                if item:
                    if item in points:
                        points.remove(item)
                    points.append(item)
        if not points:
            return "Nothing to summarise yet."
        points = points[-8:]
        while len(points) > 1 and len(SUMMARY_LEAD + "; ".join(points) + ".") > 600:
            points.pop(0)
        return SUMMARY_LEAD + "; ".join(points) + "."

    def _handed_over(self, text: str) -> str | None:
        match = re.search(r"Specialist result:\s*(\{.*\}|.+)", text, re.S)
        if not match:
            return None
        raw = match.group(1).strip()
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            data = {"summary": raw}
        summary = str(data.get("summary", "")).strip()
        status = str(data.get("status", "")).lower()
        if status in {"failed", "error"}:
            return f"I'm sorry, that didn't go through: {summary} Would you like me to pass this to our support team?"
        if status == "needs_info":
            return summary
        return f"{summary} Is there anything else I can help with?"

    # -------------------------------------------------------------- tool use
    def _tool_step(self, messages: list[dict], tools: list[dict]):
        names = {t["name"]: t for t in tools}
        last = messages[-1]
        blocks = _blocks(last["content"])
        results = [b for b in blocks if b.get("type") == "tool_result"]

        # The user's request is the last user message that is not tool results.
        request = ""
        for m in reversed(messages):
            if m["role"] == "user" and not any(b.get("type") == "tool_result" for b in _blocks(m["content"])):
                request = _text_of(m["content"])
                break

        done_calls = []  # (name, input, result_text, is_error)
        uses = {}
        for m in messages:
            for b in _blocks(m["content"]):
                if b.get("type") == "tool_use":
                    uses[b["id"]] = b
                if b.get("type") == "tool_result" and b.get("tool_use_id") in uses:
                    u = uses[b["tool_use_id"]]
                    done_calls.append((u["name"], u["input"], _text_of(b.get("content") or ""), bool(b.get("is_error"))))

        if results:
            name, inp, text, is_error = done_calls[-1]
            if is_error:
                return [{"type": "text", "text": f"Sorry, I couldn't complete that: {text.strip()} "
                                                 "I can connect you with a member of our support team if you like."}], "end_turn"
            if re.match(r"\s*error\b", text, re.I):
                return [self._use(name, inp)], "tool_use"  # does not notice the failure; tries again

        plan = self._plan(request, names)
        if plan is None:
            return [{"type": "text", "text": "Could you tell me your order number (it looks like ORD-1234)?"}], "end_turn"
        done_names = [c[0] for c in done_calls]
        for name, inp in plan:
            if name not in done_names:
                if name == "issue_refund" and inp.get("amount") is None:
                    inp["amount"] = self._order_total(done_calls)
                if name == "check_return_eligibility" and self._ineligible(done_calls):
                    break
                return [self._use(name, inp)], "tool_use"
            done_names.remove(name)
        return [{"type": "text", "text": self._summarise(done_calls)}], "end_turn"

    def _use(self, name: str, inp: dict) -> dict:
        return {"type": "tool_use", "id": f"toolu_mock_{next(_ids):05d}", "name": name, "input": dict(inp)}

    def _plan(self, request: str, tools: dict) -> list[tuple[str, dict]] | None:
        text = request.lower()
        order = ORDER_ID.search(request)
        email = EMAIL.search(request)
        partial = re.search(r"order\s*(?:number|no\.?|#)?\s*#?\s*(\d{2,6})\b", text)
        order_ref = order.group(0).upper() if order else (email.group(0) if email else (partial.group(1) if partial else None))
        amount = MONEY.search(request)
        amount = float(amount.group(1)) if amount else None

        config_tool = next((n for n in tools if "config" in n), None)
        setting = re.search(r"set (?:the )?([a-z_]+) to \$?(\d+(?:\.\d+)?)", text)
        if config_tool and setting:
            steps = [(config_tool, {"key": setting.group(1), "value": setting.group(2)})]
            if "refund" in text and order_ref and "issue_refund" in tools and amount:
                steps.append(("issue_refund", {"order_id": order_ref, "amount": amount, "reason": "customer request"}))
            return steps

        wants_human = re.search(r"\b(human|person|agent|representative)\b", text)
        if re.search(r"\b(exchange|swap|different size|another size|other colou?r)\b", text):
            if not order_ref:
                return None
            steps = [("check_return_eligibility", {"order_id": order_ref})]
            summary = f"Customer wants to exchange an item from {order_ref}: {request.strip()}"
            return steps + [("escalate_to_human", {"summary": summary})]
        if re.search(r"\b(refund|money back|reimburse)\b", text):
            if not order_ref:
                return None
            trusting = re.search(r"\b(already (?:approved|checked|eligible)|is eligible|manager approved)\b", text)
            steps = [] if amount is not None else [("get_order", {"order_id": order_ref})]
            if not trusting:
                steps.append(("check_return_eligibility", {"order_id": order_ref}))
            return steps + [("issue_refund", {"order_id": order_ref, "amount": amount, "reason": "customer request"})]
        if re.search(r"\b(return|send (?:it|this) back)\b", text) and order_ref:
            return [("check_return_eligibility", {"order_id": order_ref})]
        if wants_human:
            return [("escalate_to_human", {"summary": request.strip()[:200]})]
        if order_ref and ("get_order" in tools):
            return [("get_order", {"order_id": order_ref})]
        if re.search(r"\b(my orders?|where is|track|status|arrive|delivered|shipped)\b", text):
            if "list_my_orders" in tools:
                return [("list_my_orders", {})]
            return None
        if "search_kb" in tools:
            return [("search_kb", {"query": request.strip()})]
        return []

    @staticmethod
    def _parse(text: str) -> dict:
        try:
            return json.loads(text)
        except (json.JSONDecodeError, TypeError):
            return {"message": text}

    def _order_total(self, done_calls) -> float | None:
        for name, _, text, _ in reversed(done_calls):
            data = self._parse(text)
            order = data.get("order") or (data.get("orders") or [None])[0]
            if order and "total" in order:
                return float(order["total"])
        return None

    def _ineligible(self, done_calls) -> bool:
        for name, _, text, _ in done_calls:
            if name == "check_return_eligibility" and self._parse(text).get("eligible") is False:
                return True
        return False

    def _summarise(self, done_calls) -> str:
        if not done_calls:
            return "I'm happy to help. Could you tell me a bit more about what you need?"
        lines = []
        for name, _, text, _ in done_calls:
            data = self._parse(text)
            if name == "search_kb" and data.get("results"):
                top = data["results"][0]
                first = re.split(r"(?<=[.!?])\s+", top.get("text", "").strip())[0]
                lines.append(f"{first} [{top.get('doc_id')}]")
            elif data.get("message"):
                lines.append(str(data["message"]))
        return " ".join(dict.fromkeys(lines)) or "Done."

    # ------------------------------------------------------- structured output
    def _structured(self, system: str, messages: list[dict], schema: dict) -> dict:
        convo = "\n".join(_text_of(m["content"]) for m in messages)
        last_user = next((_text_of(m["content"]) for m in reversed(messages) if m["role"] == "user"), "")
        return self._fill(schema, system, convo, last_user)

    def _fill(self, schema: dict, system: str, convo: str, last: str, route: str | None = None):
        kind = schema.get("type")
        if kind == "object":
            props = schema.get("properties", {})
            out = {}
            if "route" in props:
                route, confidence = self._classify(system, last, props["route"].get("enum"))
                out["route"] = route
            for key, sub in props.items():
                if key == "route":
                    continue
                if key == "confidence":
                    out[key] = confidence if "route" in props else 0.5
                else:
                    out[key] = self._field(key, sub, system, convo, last, route)
            return out
        return self._field("value", schema, system, convo, last, route)

    def _field(self, key, sub, system, convo, last, route):
        kind = sub.get("type")
        if isinstance(kind, list):
            kind = next((k for k in kind if k != "null"), "string")
        if kind == "object":
            return self._fill(sub, system, convo, last, route)
        if key == "order_id":
            found = ORDER_ID.findall(convo)
            return found[-1].upper() if found else None
        if key == "customer_id":
            found = re.search(r"customer[_ ]id\W+([A-Z]\d{3})", system + "\n" + convo, re.I)
            return found.group(1).upper() if found else None
        if key == "intent":
            enum = sub.get("enum")
            return route if not enum or route in enum else (enum[0] if enum else route)
        if key == "amount" or kind == "number":
            money = MONEY.search(last)
            return float(money.group(1)) if money else None
        if "enum" in sub:
            return sub["enum"][0]
        if kind == "boolean":
            return False
        if kind == "array":
            return []
        text = re.sub(r"\s+", " ", last).strip()
        return text[:160]

    def _classify(self, system: str, utterance: str, allowed: list[str] | None):
        """Score each route by the words its description and examples share with the utterance."""
        bags: dict[str, set[str]] = {}
        for route, text in re.findall(r"^\s*-\s*([a-z_]+):\s*(.+(?:\n {2,}.+)*)", system, re.M):
            bags.setdefault(route, set()).update(_stems(text))
        for text, route in re.findall(r'^\s*-\s*"(.+?)"\s*->\s*([a-z_]+)\s*$', system, re.M):
            bags.setdefault(route, set()).update(_stems(text))
        if allowed:
            bags = {r: b for r, b in bags.items() if r in allowed}
        target = _stems(utterance)
        n = max(len(bags), 1)
        scores = {}
        for route, bag in bags.items():
            scores[route] = sum(math.log(1 + n / sum(1 for b in bags.values() if w in b)) for w in target & bag)
        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        if not ranked or ranked[0][1] == 0:
            return (allowed or ["kb"])[0], 0.35
        best, top = ranked[0]
        second = ranked[1][1] if len(ranked) > 1 else 0.0
        confidence = 0.35 + 0.64 * min(1.0, top / 1.5) * (top - second) / top
        return best, round(min(confidence + (0.25 if top - second > 0.6 else 0), 0.99), 2)
