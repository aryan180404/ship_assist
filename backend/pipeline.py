"""The confidence cascade.

redact PII -> injection filter -> intent (+LLM3 zero-shot fallback) -> order lookup ->
guardrail decision (ONCE per turn) -> policy RAG -> memory pack (LLM3 summary) ->
semantic cache -> LLM1 / LLM2 -> output validator -> confidence gate 0.8 ->
(LLM1 < gate -> LLM2 with draft + critique) -> (LLM2 < gate -> human handoff ticket)
"""
from __future__ import annotations

import json
import random
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np

from . import confidence as conf_mod
from .config import DATA_DIR, settings
from .guardrails import INJECTION_REFUSAL, GuardrailDecision, decide, detect_injection, redact_pii, validate_output
from .intent import apply_llm_label, classify, mark_unclear
from .llm import USAGE, Draft, call_model, est_tokens, extract_json, groq_chat, record_usage
from .memory import Session, context_messages, get_session, maybe_summarise
from .memory import public as memory_public
from . import scenarios
from .orders import apply_action, find_order, order_block
from .rag import Hit, context_block, get_index
from .semantic_intent import blend
from .taxonomy import BY_LABEL, LABELS

GATE = settings.confidence_gate
_CASE_STATS: dict[str, Any] | None = None
_CACHE: list[tuple[str, np.ndarray, dict[str, Any]]] = []   # semantic answer cache


def case_stats() -> dict[str, Any]:
    global _CASE_STATS
    if _CASE_STATS is None:
        p = DATA_DIR / "case_stats.json"
        _CASE_STATS = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return _CASE_STATS


class Trace:
    def __init__(self) -> None:
        self.steps: list[dict[str, Any]] = []
        self.t = time.perf_counter()

    def add(self, step: str, detail: str) -> None:
        now = time.perf_counter()
        self.steps.append({"step": step, "detail": detail, "ms": int((now - self.t) * 1000)})
        self.t = now


SYSTEM_TEMPLATE = """You are Ship-Assist, Shopzilla's AI customer-support assistant for orders, shipping, returns,
refunds and payments. You are an AI and must never claim to be human.

HARD RULES
1. Answer ONLY from POLICY CONTEXT, VERIFIED ORDER DATA and GUARDRAIL DECISION below. If they do not cover
   the question, say you will connect the customer with the team and set needs_human=true.
2. Cite the clause ids you used in square brackets, e.g. [RET-4.1]. Cite only ids present in POLICY CONTEXT.
   Order facts are labelled "per your order details".
3. Money: mention only amounts listed under "Allowed ₹ amounts". Never promise refunds, credits or dates that
   the GUARDRAIL DECISION does not authorise. You NEVER issue refunds yourself.
4. Never ask for OTP, CVV, PIN, passwords or full card numbers. The customer is already verified.
5. Warm, polite and natural, like a kind support agent (max ~120 words). Use 1 short apology at most. Never say
   you are unsure or "not confident"; if the context doesn't cover it, say a teammate will help. {first_turn}
6. HISTORICAL SIGNAL is not policy; use it only to pick tone.
7. You only explain. Never say you did something ("I've raised a trace", "I've escalated", "I've booked a
   pickup", "I'll contact the courier"): the system takes actions, and a person follows up when needed.

Return ONLY JSON: {{"reply": str, "cited_ids": [str], "self_confidence": float 0-1,
"needs_human": bool, "reason": str}}

CITABLE IDS (cite only these; cross-references inside clause text are NOT citable): {citable}

POLICY CONTEXT (priority knowledge, use strictly)
{policy}

VERIFIED ORDER DATA
{order}

GUARDRAIL DECISION (binding, computed by code)
{decision}

HISTORICAL SIGNAL (from 85.9k past tickets; not policy)
{history}
"""


def history_line(label: str) -> str:
    st = case_stats().get("sub_categories", {}).get(label)
    if not st:
        return "none"
    return (f"'{label}': {st['count']} past tickets, avg CSAT {st['avg_csat']}/5, "
            f"{st['pct_csat_le2']}% rated ≤2, median first response {st['median_response_min']} min. "
            f"{'High-dissatisfaction topic: be extra clear and empathetic.' if st['risk'] >= 0.18 else ''}")


# ------------------------------------------------------------------ offline responder
def _first_sentences(text: str, n: int = 2) -> str:
    text = re.sub(r"\*\*|^- ", "", text, flags=re.M).replace("\n", " ")
    parts = re.split(r"(?<=[.!?])\s+", text)
    return " ".join(parts[:n]).strip()


def offline_draft(which: str, *, hits: list[Hit], decision: GuardrailDecision, order: dict[str, Any] | None,
                  first_turn: bool) -> Draft:
    """Deterministic extractive answer used when no API key is configured."""
    lines: list[str] = []
    if first_turn:
        lines.append("Hi, I'm Ship-Assist, Shopzilla's AI support assistant.")
    if order:
        s = f"Per your order details, order {order['order_id'][:8]} ({order['product_category']}) is {order['status'].replace('_', ' ')}"
        s += f", promised for {order['promised_date']}" if not order.get("delivered_date") else f", delivered on {order['delivered_date']}"
        lines.append(s + ".")
        if decision.days_late:
            n = decision.days_late
            lines.append(f"It is {n} day{'s' if n != 1 else ''} past the promised date, and I'm sorry for the wait.")
    top = next((h for h in hits if not h.forced), hits[0] if hits else None)
    cited: list[str] = []
    if top and not order:   # with an order, the verified order facts answer it; a clause excerpt only adds noise
        lines.append(f"{_first_sentences(top.chunk.body)} [{top.chunk.id}]")
        cited.append(top.chunk.id)
    elif top:
        cited.append(top.chunk.id)
    for st in decision.next_steps[:2]:
        lines.append(st.rstrip(".") + ".")
    lines.append("Is there anything else I can help you with?")
    best = max((h.score for h in hits if not h.forced), default=0.0)
    return Draft(reply=" ".join(lines), cited_ids=cited + (["CMP-6.1"] if decision.compensation else []),
                 # extractive answers are as good as their evidence: strong retrieval, or verified order data
                 self_confidence=0.9 if (best >= 0.5 or (order and best >= 0.35)) else 0.5, needs_human=best < 0.2,
                 reason="offline extractive responder", model=f"offline-{'fast' if which == 'llm1' else 'frontier'}")


# ------------------------------------------------------------------ human handoff
def _sla(ticket: str) -> str:
    ist = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
    when = "shortly" if 9 <= ist.hour < 21 else "as soon as they are back online"
    return f"Your ticket ID is **{ticket}**. Our customer care team will contact you here {when}."


HELP_LINE = "If there's anything else, just reply here and our customer care team will reach out to you."
# Accepting the offer of help = a plain "yes" (nothing else said), or clearly asking for a person.
# "Okay, so it actually arrived broken" carries new information and is handled normally instead.
_YES_HELP = re.compile(r"^\s*(yes|yeah|yep|yup|y|ok|okay|please|sure|haan|ha|han)( please| pls)?[\s.!]*$|"
                       r"still need help|need (more )?help|not (resolved|solved)|contact me|call me|connect me|"
                       r"talk to (someone|a person|a human|customer care)", re.I)


def soft_fallback(order: dict | None, decision: GuardrailDecision, first_turn: bool) -> str:
    """Low confidence but nothing that requires a person: share what the system knows for certain
    (verified order data), and offer customer care on reply instead of opening a ticket straight away."""
    intro = "I'm Ship-Assist, an AI assistant. " if first_turn else ""
    if order:
        short = order["order_id"][:8]
        status = order["status"].replace("_", " ")
        bits = [f"Here is the latest on order {short}: it is {status}"]
        if order.get("courier") and order["status"] not in {"placed", "cancelled"}:
            bits.append(f" with {order['courier']}")
        if order.get("city") and order["status"] in {"shipped", "out_for_delivery", "delayed"}:
            bits.append(f", on its way to {order['city']}")
        line = "".join(bits) + "."
        if order.get("delivered_date"):
            line += f" It was delivered on {order['delivered_date']}."
        elif order.get("promised_date"):
            line += f" The promised delivery date is {order['promised_date']}."
        if decision.days_late:
            n = decision.days_late
            line += f" That is {n} day{'s' if n != 1 else ''} late, and I'm sorry for the wait."
        if decision.action == "explain_refuse_or_return":
            line += " It hasn't been delivered yet, so you can refuse the delivery, or return it within the window once it arrives."
        if decision.action == "offer_cancel":
            line += " Reply \"cancel\" and I'll cancel it now with a full refund."
        return f"{intro}{line}\n{HELP_LINE}"
    return (f"{intro}I'd love to help with that! Could you share your order number, or tell me a little more? "
            "If you'd rather talk to someone, just reply and our customer care team will reach out to you.")


def _friendly(fact: str) -> str:
    """'Refund timeline for Card: 5-7 business days after pickup QC' -> a sentence a customer reads easily."""
    m = re.match(r"Refund timeline for (\w+): (.*)", fact)
    if not m:
        return fact
    mode, when = m.groups()
    to = {"UPI": "UPI", "Wallet": "your Shopzilla wallet", "PayLater": "your PayLater limit", "Card": "your card",
          "Netbanking": "your bank account", "COD": "your bank account"}.get(mode, mode)
    when = when.replace("after pickup QC", "after the pickup quality check").replace("-", "–")
    return f"Refunds to {to} take {when}"


def action_reply(act: dict, order: dict, ref: str, first_turn: bool) -> tuple[str, list[str]]:
    """Confirmation for something the order system just did. Written by code, so it can't over-promise."""
    short = order["order_id"][:8]
    what = (f"your {order['item'].split(' (')[0].lower()} (order {short})" if order.get("item")
            else f"order {short}")
    intro = "I'm Ship-Assist, an AI assistant. " if first_turn else ""
    money = _friendly(f"Refund timeline for {order.get('payment_mode')}: {act.get('timeline', '')}") + "."
    if act["kind"] == "cancel_order":
        why = " It was more than a week late, so the cancellation is free." if act.get("reason") == "late" else ""
        refund = (money.replace(" after the pickup quality check", "").replace(" (credited back to your PayLater limit)", "")
                  if act.get("refund") else "It was cash on delivery, so there is nothing to refund.")
        return (f"{intro}Done! I've cancelled {what}.{why} {refund}\nYour cancellation ID is **{ref}**.",
                ["CAN-7.1", "REF-5.2"])
    if act.get("replacement"):
        return (f"{intro}Done! I've booked a replacement for {what}. A courier will collect the item within "
                f"2 business days; please keep it in its original box. Once it passes the doorstep check, your "
                f"replacement is shipped.\nYour pickup ID is **{ref}**.", ["RET-4.4", "RET-4.3"])
    return (f"{intro}Done! I've booked a return pickup for {what}. A courier will collect it within 2 business "
            f"days; please keep it in its original box. Once it passes the doorstep check, {money[0].lower() + money[1:]}"
            f"\nYour pickup ID is **{ref}**.", ["RET-4.2", "REF-5.2"])


def handoff_reply(decision: GuardrailDecision, ticket: str, *, low_conf: bool, first_turn: bool) -> tuple[str, list[str]]:
    """One reason, the ticket, what happens next. Short on purpose: the UI already marks it as a handoff."""
    reasons = " ".join(decision.human_reasons)
    cites = ["ESC-11.4"]
    intro = "I'm Ship-Assist, an AI assistant. " if first_turn else ""
    if low_conf and not decision.requires_human:
        why, c = "I've shared this with our customer care team so they can help you properly.", "BOT-12.2"
    elif "7+ days" in reasons:
        why, c = ("This order is more than a week late. An agent can cancel it with a full refund or chase the "
                  "courier for you [CMP-6.3]."), "CMP-6.3"
    elif "compensation" in reasons:
        why, c = ("I completely understand, and I'm sorry for the trouble. Compensation is decided by our customer "
                  "care team, who will look at what happened with your order. I've shared this chat with them."), "CMP-6.1"
    elif "overdue" in reasons:
        why, c = "I'm sorry your refund hasn't arrived. I've asked our refund team to check it with the payment provider.", "REF-5.3"
    elif "COD refund" in reasons:
        why, c = "For cash-on-delivery refunds our team needs to confirm your bank details, so I've passed this on.", "REF-5.4"
    elif "refund" in reasons:
        why, c = "This refund needs a specialist review, so I've passed it on with your order details.", "REF-5.5"
    elif any(k in reasons for k in ("legal", "fraud", "safety", "harassment")):
        why, c = "This needs a specialist, so I've escalated it as a priority [ESC-11.2].", "ESC-11.2"
    elif "asked for a human" in reasons:
        why, c = "Of course! I've asked a member of our customer care team to join you.", "ESC-11.5"
    else:
        why, c = "I've passed this to our support team [ESC-11.4].", "ESC-11.4"
    cites.append(c)
    lines = [intro + why]
    nxt = [_friendly(f) for f in decision.facts if f.startswith("Refund timeline")] + decision.next_steps
    if nxt:
        lines.append(nxt[0].rstrip(".") + ".")
    lines.append(_sla(ticket))
    return "\n".join(lines), cites


_CH_RE = re.compile(r"\b[A-Z]{2,5}-(\d{1,2}\.\d{1,2})\b")


def chapters(text: str) -> str:
    """Customer-facing citations use chapter numbers only: [REF-5.1] -> [5.1], (CMP-6.1) -> (6.1)."""
    return _CH_RE.sub(r"\1", text)


# ------------------------------------------------------------------ helpers
async def zero_shot_intent(text: str) -> tuple[str | None, float]:
    if not settings.groq_enabled:
        return None, 0.0
    sys = ("Classify the customer-support message into exactly one label from this list. Return JSON "
           '{"label": str, "confidence": float 0-1}. Use "unclear" if none fits.\nLABELS: ' + " | ".join(LABELS))
    try:
        obj = extract_json(await groq_chat(settings.llm3_model, sys, [{"role": "user", "content": text}],
                                           max_tokens=60)) or {}
        lab = obj.get("label")
        return (lab if lab in BY_LABEL else None), float(obj.get("confidence", 0))
    except Exception:  # noqa: BLE001
        return None, 0.0


async def generate(which: str, *, system: str, msgs: list[dict[str, str]], hits: list[Hit],
                   decision: GuardrailDecision, order: dict[str, Any] | None, first_turn: bool) -> Draft:
    live = settings.groq_enabled if which == "llm1" else settings.frontier_enabled
    if not live:
        d = offline_draft(which, hits=hits, decision=decision, order=order, first_turn=first_turn)
        # what the call WOULD have cost (estimate), so offline demos still show the token story
        record_usage(d.model, est_tokens(system) + sum(est_tokens(m["content"]) for m in msgs),
                     est_tokens(d.reply), measured=False)
        return d
    return await call_model(which, system, msgs)


def _ticket(s: Session) -> str:
    t = f"SZ-{random.randint(100000, 999999)}"
    s.tickets.append(t)
    return t


# ------------------------------------------------------------------ main entry
def _naive_baseline(s: Session, reply: str) -> int:
    """Tokens a naive design would spend on this turn: one frontier call carrying the WHOLE policy
    document and the FULL un-summarised history, for every message (no routing, no rules, no cache)."""
    idx = get_index()
    policy = sum(est_tokens(c.text) for c in idx.chunks)
    history = sum(est_tokens(m["content"]) for m in s.messages)
    return est_tokens(SYSTEM_TEMPLATE) + policy + history + est_tokens(reply)


def token_report(calls: list[dict[str, Any]], baseline: int) -> dict[str, Any]:
    used = sum(c["prompt"] + c["completion"] for c in calls)
    frontier = sum(c["prompt"] + c["completion"] for c in calls if c["model"] == settings.frontier_model
                   or c["model"] == "offline-frontier")
    return {"used": used, "frontier": frontier, "baseline": baseline,
            "saved_pct": round(100 * (1 - used / baseline), 1) if baseline else 0.0,
            "measured": bool(calls) and all(c["measured"] for c in calls), "calls": calls}


STATS: dict[str, Any] = {"turns": 0, "by_route": {}, "used": 0, "frontier": 0, "baseline": 0, "llm_free_turns": 0}


async def handle(session_id: str, message: str, *, explore: bool = False,
                 attachment: dict | None = None) -> dict[str, Any]:
    """explore=True: a what-if run from the architecture page; nothing is committed to the session ledger
    and the semantic cache is bypassed so the real route is always shown."""
    t_start = time.perf_counter()
    tr = Trace()
    s = get_session(session_id)
    first_turn = s.turns == 0
    message = message.strip()[:4000]
    calls: list[dict[str, Any]] = []
    USAGE.set(calls)

    def finish(reply: str, route: str, model: str, intent: dict[str, Any], confidence: float,
               citations: list[dict[str, Any]], escalated: bool = False, ticket: str | None = None,
               comp: dict[str, Any] | None = None, summarised_now: bool = False,
               awaiting: str | None = None) -> dict[str, Any]:
        reply = re.sub(r"\s*[\[(](?:[A-Z]{2,5}-)?\d{1,2}\.\d{1,2}[\])]", "", reply)
        citations = [{**c, "id": chapters(c["id"])} for c in citations]
        if route == "human":
            model = "support agent"
        s.messages.append({"role": "assistant", "content": reply})
        tokens = token_report(list(calls), _naive_baseline(s, reply))
        STATS["turns"] += 1
        key = "rule" if model == "guardrail" else route   # code-only refusals are not LLM 1 turns
        STATS["by_route"][key] = STATS["by_route"].get(key, 0) + 1
        STATS["used"] += tokens["used"]; STATS["frontier"] += tokens["frontier"]; STATS["baseline"] += tokens["baseline"]
        STATS["llm_free_turns"] += 0 if calls else 1
        mem = memory_public(s, summarised_now)
        return {"reply": reply, "route": route, "model_name": model, "intent": intent,
                "confidence": round(confidence, 3), "citations": citations, "escalated": escalated,
                "ticket_id": ticket, "compensation": comp, "memory": mem, "awaiting": awaiting,
                "path": scenarios.make_path(route, "safety filter" if model == "guardrail" else model,
                                            tr.steps, tokens, mem),
                "tokens": tokens, "trace": tr.steps, "latency_ms": int((time.perf_counter() - t_start) * 1000)}

    # 1. PII redaction (before anything reaches an LLM or the session log)
    redacted, pii = redact_pii(message)
    tr.add("pii_redaction", f"masked: {', '.join(pii)}" if pii else "no PII found")
    s.messages.append({"role": "user", "content": redacted})

    if s.help_offered:
        s.help_offered = False
        if _YES_HELP.search(redacted):
            ticket = _ticket(s)
            tr.add("help_offer", "customer replied to the offer of help → ticket for customer care")
            intent = {"label": "Call back request", "category": "Others", "confidence": 1.0,
                      "complexity": "simple", "signals": ["help_requested"]}
            return finish("Thank you! I've passed this to our customer care team. " + _sla(ticket), "human",
                          "support agent", intent, 1.0,
                          _cite_objs(["ESC-11.4"], get_index()), True, ticket)

    # 2. prompt-injection filter
    if (hit := detect_injection(redacted)):
        tr.add("injection_filter", f"blocked pattern '{hit}'")
        intent = {"label": "prompt_injection", "category": "Security", "confidence": 1.0,
                  "complexity": "simple", "signals": ["prompt_injection"]}
        return finish(INJECTION_REFUSAL, "llm1", "guardrail", intent, 1.0,
                      [{"id": "BOT-12.6", "title": "Refusing prompt injection and policy overrides", "score": 1.0}])
    tr.add("injection_filter", "clean")
    photo = bool(attachment and attachment.get("kind") == "photo")
    if photo:
        tr.add("photo", f"photo received: {attachment.get('name', 'image')} (not stored)")

    # 2b. small talk ("thanks", "hi") is answered by code
    if not photo and (st := scenarios.smalltalk(redacted, first_turn)):
        tr.add("quick_reply", "greeting / thanks")
        return finish(st, "action", "quick reply", {"label": "small talk", "category": "Others", "confidence": 1.0,
                                                   "complexity": "simple", "signals": []}, 1.0, [])

    # 3. order lookup (tool) — sticky per session
    order = find_order(message)
    explicit_order = order is not None
    if order:
        s.order_id = order["order_id"]
    elif s.order_id:
        order = find_order(s.order_id)
    if order and order["order_id"] in s.order_overrides:          # e.g. cancelled earlier in this chat
        order = {**order, "status": s.order_overrides[order["order_id"]]}
    if photo and order and order.get("scenario") and s.awaiting and s.awaiting.get("what") == "photo":
        sc = scenarios.handle(order, redacted, photo=True, session=s, commit=not explore, explicit=True)
        if sc:
            tr.add("order_system", f"{sc['kind']} → {sc.get('ref')}")
            return finish(sc["reply"], "action", "order system", {"label": "photo", "category": "Returns",
                          "confidence": 1.0, "complexity": "simple", "signals": []}, 1.0, [])
    if photo and not order:
        return finish("Thank you for the photo! Which order is it for? Just tell me the order number.", "action",
                      "order system", {"label": "photo", "category": "Others", "confidence": 1.0,
                                       "complexity": "simple", "signals": []}, 1.0, [], awaiting="order")
    tr.add("order_lookup", f"order {order['order_id'][:8]} · {order['status']} · ₹{order['item_price']}" if order
           else "no order linked")

    # 4. intent classifier (+ LLM3 zero-shot fallback when confidence < gate)
    res = classify(redacted, order=order, prior_labels=s.prior_labels, case_stats=case_stats(),
                   pii_types=pii, gate=GATE)
    lex_top = res.top
    res.top = blend(res.top, redacted)
    res.label, res.confidence = res.top[0]
    res.category = BY_LABEL[res.label].category
    res.guess = res.label if res.confidence < GATE else None
    tr.add("intent_classifier", f"TF-IDF {lex_top[0][0]}:{lex_top[0][1]:.2f} ⊕ MiniLM-kNN → "
           f"{res.label} p={res.confidence:.2f} · {res.complexity}"
           + (f" · signals: {', '.join(res.signals)}" if res.signals else ""))
    if res.confidence < GATE:
        # hierarchical backoff: sibling sub-labels of the same policy group share probability mass
        g = BY_LABEL[res.label].group
        mass = sum(p for lab_, p in res.top if BY_LABEL[lab_].group == g)
        if mass >= GATE:
            tr.add("intent_group_backoff", f"sub-label p={res.confidence:.2f} but group {g} mass={mass:.2f} ≥ {GATE}")
            res.confidence, res.source, res.guess = mass, "group-backoff", None
    if res.confidence < GATE:
        lab, c = await zero_shot_intent(redacted)
        if lab and c >= GATE:
            apply_llm_label(res, lab, c)
            tr.add("intent_llm3_fallback", f"{settings.llm3_model} → {lab} ({c:.2f})")
        else:
            mark_unclear(res)
            tr.add("intent_llm3_fallback", "unavailable offline" if not settings.groq_enabled
                   else f"no confident label ({c:.2f}) → unclear, route to LLM 2")
    if res.label != "unclear":
        s.prior_labels.append(res.label)
    intent_pub = res.public()
    group = BY_LABEL[res.label].group if res.label in BY_LABEL else (res.guess and BY_LABEL[res.guess].group)

    # 5. guardrail decision — computed exactly ONCE per turn and shared by every route
    decision = decide(group=group or "", label=res.label, text=redacted, order=order, signals=res.signals,
                      commit=not explore)
    tr.add("guardrail_engine", f"{decision.level} · {decision.action}"
           + (f" · human: {'; '.join(decision.human_reasons)}" if decision.requires_human else ""))
    comp = decision.compensation

    # 5a. demo scenarios: tracking, follow-ups, photos, address changes, reschedules, refund dates (code, 0 tokens).
    # Hard human triggers (compensation, fraud, legal, safety, asking for a person) always win.
    soft_only = all("refund" in r for r in decision.human_reasons)
    cancelling = bool(decision.auto_action and decision.auto_action["kind"] == "cancel_order")
    if order and order.get("scenario") and not cancelling and (not decision.requires_human or soft_only):
        sc = scenarios.handle(order, redacted, photo=photo, session=s, commit=not explore, explicit=explicit_order)
        if sc:
            tr.add("order_system", f"{sc['kind']}" + (f" → {sc['ref']}" if sc.get("ref") else "")
                   + (" (dry run)" if explore else ""))
            return finish(sc["reply"], "action", "order system", intent_pub, 1.0, [], awaiting=sc.get("awaiting"))

    # 5b. routine in-policy requests are DONE by the order system, confirmed by code: no model, 0 tokens
    if order and order.get("scenario") and decision.auto_action and decision.auto_action["kind"] != "cancel_order":
        decision.auto_action = None          # demo scenarios run their own photo-first flow
    if decision.auto_action and order and not decision.requires_human:
        ref = apply_action(order, decision.auto_action["kind"], commit=not explore, overrides=s.order_overrides)
        reply, cites = action_reply(decision.auto_action, order, ref, first_turn)
        tr.add("order_system", f"{decision.auto_action['kind']} → {ref}" + (" (dry run)" if explore else ""))
        return finish(reply, "action", "order system", intent_pub, 1.0, _cite_objs(cites, get_index()))

    # 6. policy RAG
    idx = get_index()
    q_clean = re.sub(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b|\b[0-9a-f]{8,}\b", " ", redacted, flags=re.I)
    query = q_clean if not s.summary else f"{q_clean}\n(context: {s.summary[:200]})"
    hits = idx.search(query, group=group, label=res.guess or res.label,
                      extra_ids=(["ESC-11.4"] if decision.requires_human else [])
                      + (["CMP-6.1", "CMP-6.3"] if (decision.compensation or decision.days_late) else []))
    retrieval = max((h.score for h in hits if not h.forced), default=0.0)
    tr.add("policy_rag", f"{idx.emb.kind if idx.emb else '?'} + BM25 → RRF · top "
           + ", ".join(f"{h.chunk.id}{'*' if h.forced else ''}({h.score:.2f})" for h in hits[:6]))
    citations_all = {h.chunk.id: h for h in hits}

    # 7. memory (LLM3 rolling summary + last 2 messages)
    summarised_now, sum_model = await maybe_summarise(s)
    if summarised_now:
        tr.add("memory_llm3", f"{sum_model} folded older turns into summary; keeping last 2 messages verbatim")

    # 8a. hard L3 → policy-mandated human handoff (deterministic template, no LLM needed)
    if decision.requires_human:
        ticket = _ticket(s)
        reply, cites = handoff_reply(decision, ticket, low_conf=False, first_turn=first_turn)
        tr.add("route", "L3 policy trigger → human handoff")
        return finish(reply, "human", "handoff", intent_pub, 1.0, _cite_objs(cites, idx), True, ticket, comp,
                      summarised_now)

    # 8b. semantic answer cache (generic questions only)
    qv = None
    if not order and res.label != "unclear" and not explore:
        qv = idx.encode_query(redacted)
        for lab, vec, resp in _CACHE:
            if lab == f"{res.label}|{first_turn}" and float(vec @ qv) > 0.95:
                tr.add("semantic_cache", f"hit (cos {float(vec @ qv):.3f}) → skipped LLM call")
                return finish(resp["reply"], resp["route"], resp["model_name"] + " (cached)", intent_pub,
                              resp["confidence"], resp["citations"], summarised_now=summarised_now)

    # 9. route + generate
    simple = res.complexity == "simple" and res.label != "unclear" and decision.level != "L2"
    which = "llm1" if simple else "llm2"
    tr.add("router", f"{'simple' if simple else 'complex/unclear/L2 (' + decision.level + ')'} → {which.upper()}")
    pol = context_block(hits)
    system = SYSTEM_TEMPLATE.format(
        first_turn="This is the first message: briefly say you are Shopzilla's AI assistant." if first_turn else "",
        citable=", ".join(citations_all), policy=pol, order=order_block(order), decision=decision.to_prompt(), history=history_line(res.guess or res.label))
    ctx_text = pol + "\n" + order_block(order) + "\n" + decision.to_prompt() + "\n" + " ".join(decision.next_steps)
    msgs = context_messages(s)

    draft = await generate(which, system=system, msgs=msgs, hits=hits, decision=decision, order=order,
                           first_turn=first_turn)
    reply, viol, sc = _check(draft, decision, ctx_text, set(citations_all), retrieval, res.confidence)
    tr.add(f"{which}_answer", f"{draft.model}{' ERROR ' + draft.error if draft.error else ''} · confidence {sc.detail()}"
           + (f" · validator removed: {', '.join(viol)}" if viol else ""))

    if which == "llm1" and (sc.value < GATE or draft.needs_human):
        critique = (f"A faster model drafted this answer but it scored {sc.value:.2f} (< {GATE}) "
                    f"[{', '.join(sc.penalties) or 'weak grounding'}; needs_human={draft.needs_human}]. "
                    f"Draft: \"{draft.reply[:600]}\". Write a better, fully grounded answer with citations.")
        tr.add("cascade", "LLM 1 below gate → escalating to LLM 2 with draft + critique")
        which = "llm2"
        # critique goes into the system prompt so user/assistant turns keep strict alternation
        draft = await generate("llm2", system=system + f"\n\nINTERNAL REVIEW (not from the customer)\n{critique}",
                               msgs=msgs, hits=hits, decision=decision, order=order, first_turn=first_turn)
        reply, viol, sc = _check(draft, decision, ctx_text, set(citations_all), retrieval, res.confidence)
        tr.add("llm2_answer", f"{draft.model} · confidence {sc.detail()}")

    if sc.value < GATE or draft.needs_human or not reply:
        # Not certain, but nothing here needs a person by policy: give the facts we know and
        # offer customer care on reply, rather than opening a ticket the customer may not need.
        reply = soft_fallback(order, decision, first_turn)
        s.help_offered = True
        tr.add("confidence_gate", f"{sc.value:.2f} < {GATE} after {which.upper()} → verified facts + offer of help")
        return finish(reply, "fallback", "order data" if order else "none", intent_pub, sc.value, [], False, None,
                      comp, summarised_now)

    tr.add("confidence_gate", f"{sc.value:.2f} ≥ {GATE} → answer released")
    cited = [c for c in dict.fromkeys(draft.cited_ids + conf_mod.CITE.findall(reply)) if c in citations_all]
    out = finish(reply, which, draft.model, intent_pub, sc.value,
                 [citations_all[c].public() for c in cited], False, None, comp, summarised_now)
    if qv is not None and not comp and not explore:
        _CACHE.append((f"{res.label}|{first_turn}", qv, {k: out[k] for k in ("reply", "route", "model_name", "confidence", "citations")}))
        del _CACHE[:-200]
    return out


def _check(draft: Draft, decision: GuardrailDecision, ctx_text: str, retrieved: set[str], retrieval: float,
           intent_conf: float) -> tuple[str, list[str], conf_mod.Score]:
    reply, viol = validate_output(draft.reply, decision, ctx_text) if draft.reply else ("", [])
    sc = conf_mod.score(reply, draft.cited_ids, retrieved_ids=retrieved, context_text=ctx_text,
                        self_conf=draft.self_confidence, retrieval=retrieval, intent_conf=intent_conf,
                        violations=viol)
    return reply, viol, sc


def _cite_objs(ids: list[str], idx: Any) -> list[dict[str, Any]]:
    return [{"id": i, "title": idx.by_id[i].title, "score": 1.0} for i in dict.fromkeys(ids) if i in idx.by_id]
