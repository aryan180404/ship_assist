"""Demo order scenarios (orders 1-10 in data/demo_orders.json).

The order system can do much more than "refund or customer care": share live tracking, chase the
delivery partner, ask for and receive a photo, change an address, reschedule a delivery or a pickup,
report a refund date. Each of these is decided and worded by code from the order's own data, so it
costs 0 tokens and cannot invent anything. Anything outside these paths falls back to the normal
pipeline (Fast/Frontier LLM over the policy, or a person).
"""
from __future__ import annotations

import json
import random
import re
from datetime import date, timedelta
from functools import lru_cache
from typing import Any

from .config import DATA_DIR, TODAY

ORDER_REF = re.compile(r"\border\s*(?:id|no\.?|number)?\s*[#:]?\s*(\d{1,2})\b|#\s?(\d{1,2})\b", re.I)
WHERE = re.compile(r"\b(where|status|track\w*|when|reach|arriv\w*|deliver\w*|late|delay\w*|update|come|kab)\b", re.I)
CHASE = re.compile(r"\b(chase|prioriti[sz]e|escalate|follow up|check with|ask the (courier|delivery))\b", re.I)
RESCHEDULE = re.compile(r"\b(reschedul\w*|another day|move it|change (the )?(date|day|slot)|not (be )?(home|available)|"
                        r"won'?t be (home|there|available)|missed|come (tomorrow|on|again)|deliver (it )?(tomorrow|on))\b", re.I)
ADDRESS = re.compile(r"\b(address|deliver (it )?to|ship (it )?to)\b", re.I)
PIN = re.compile(r"\b\d{6}\b")
CANCEL = re.compile(r"\bcancel\w*\b", re.I)
# "thanks" only counts as a goodbye when nothing else is being asked ("thanks, one more thing" is not)
SMALLTALK_THANKS = re.compile(r"^(?![\s\S]*\b(one more|also|but|another|question|help me|can you|could you|where|what|how|order)\b)"
                              r"(?![\s\S]*\?)\s*(thanks?|thank you|thx|ty|great,? thanks|ok(ay)? thanks|that'?s all|perfect)"
                              r"\b[\s\S]{0,40}$", re.I)
DAMAGE = re.compile(r"\b(damag\w*|crack\w*|broken|smash\w*|scratch\w*|dent\w*|defect\w*|not working|dead on arrival)\b", re.I)
WRONG = re.compile(r"\b(wrong|size|colou?r|different|instead)\b", re.I)
MISSING = re.compile(r"\b(missing|only \d|one box|not in the (box|package)|empty)\b", re.I)
REFUND_KEYS = re.compile(r"\b(refund\w*|money|paisa)\b", re.I)
PICKUP_KEYS = re.compile(r"\b(pick ?up|collect\w*)\b", re.I)
SMALLTALK_HI = re.compile(r"^\s*(hi|hello|hey|namaste|good (morning|afternoon|evening))[\s!.]*$", re.I)
def _any(*rs: re.Pattern) -> re.Pattern:
    return re.compile("|".join(f"(?:{r.pattern})" for r in rs), re.I)


WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
SCENARIO_KEYS: dict[str, re.Pattern] = {}   # filled below, once every pattern exists


SCENARIO_KEYS.update({
    "stuck_in_transit": _any(WHERE, CHASE),
    "out_for_delivery": _any(WHERE, RESCHEDULE),
    "very_late": _any(WHERE, CHASE),
    "missed_delivery": _any(WHERE, RESCHEDULE),
    "pickup_reschedule": _any(PICKUP_KEYS, RESCHEDULE),
    "refund_in_progress": REFUND_KEYS,
    "not_shipped": _any(ADDRESS, WHERE),
    "damaged": DAMAGE,
    "wrong_item": WRONG,
    "missing_item": MISSING,
})


@lru_cache(maxsize=1)
def demo_orders() -> dict[str, dict[str, Any]]:
    p = DATA_DIR / "demo_orders.json"
    if not p.exists():
        return {}
    return {o["order_id"]: o for o in json.loads(p.read_text(encoding="utf-8"))}


def find_demo(text: str) -> dict[str, Any] | None:
    db = demo_orders()
    if text.strip() in db:                      # sticky session id ("3")
        return db[text.strip()]
    for m in ORDER_REF.finditer(text):
        oid = m.group(1) or m.group(2)
        if oid in db:
            return db[oid]
    return None


def nice(d: date | str) -> str:
    d = date.fromisoformat(d) if isinstance(d, str) else d
    return f"{d.strftime('%a')}, {d.day} {d.strftime('%b')}"


def parse_day(text: str, today: date = TODAY) -> date | None:
    t = text.lower()
    if "day after tomorrow" in t:
        return today + timedelta(days=2)
    if "tomorrow" in t or "kal" in t.split():
        return today + timedelta(days=1)
    for i, w in enumerate(WEEKDAYS):
        if re.search(rf"\b{w}|\b{w[:3]}\b", t):
            ahead = (i - today.weekday()) % 7 or 7
            return today + timedelta(days=ahead)
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s*(?:of\s*)?([a-z]{3})[a-z]*\b", t) or \
        re.search(r"\b([a-z]{3})[a-z]*\s*(\d{1,2})(?:st|nd|rd|th)?\b", t)
    if m:
        a, b = m.groups()
        day, mon = (a, b) if a.isdigit() else (b, a)
        if mon[:3] in MONTHS and day.isdigit():
            try:
                d = date(today.year, MONTHS[mon[:3]], int(day))
                return d if d > today else date(today.year + 1, d.month, d.day)
            except ValueError:
                return None
    return None


def _ref(prefix: str) -> str:
    return f"{prefix}-{random.randint(100000, 999999)}"


def smalltalk(text: str, first_turn: bool) -> str | None:
    if SMALLTALK_THANKS.match(text):
        return "You're very welcome! I'm glad I could help. If anything else comes up with your orders, just message me here."
    if SMALLTALK_HI.match(text):
        return ("Hi! I'm Ship-Assist, Shopzilla's AI assistant. How can I help with your order today? "
                "You can share an order number, like \"order 3\".")
    return None


def handle(order: dict[str, Any], text: str, *, photo: bool, session: Any, commit: bool,
           explicit: bool = True) -> dict[str, Any] | None:
    """Return {reply, kind, ref, awaiting} when the order system can resolve this message, else None.
    explicit: the message itself named the order. If not, only clear follow-ups to this order are handled
    (a question the bot just asked, a reschedule/chase request); general questions go to the LLM."""
    sc = order.get("scenario")
    oid, item = order["order_id"], order.get("item", "order").split(" (")[0]
    awaiting_here = bool(session.awaiting and session.awaiting.get("order_id") == oid)
    # Only messages ABOUT this scenario (or answering the bot's question) are handled here; a policy question
    # about the same order ("how long is the replacement window?") goes to RAG + the LLM instead.
    keys = SCENARIO_KEYS.get(sc)
    if not (awaiting_here or photo or (keys is not None and keys.search(text))):
        return None
    state = session.scenario_state.setdefault(oid, {}) if commit else dict(session.scenario_state.get(oid, {}))
    last = (order.get("tracking") or [{}])[-1]

    def done(reply: str, kind: str, ref: str | None = None, awaiting: str | None = None) -> dict[str, Any]:
        if commit and ref:
            state["ref"] = ref
        session.awaiting = {"order_id": oid, "what": awaiting} if (awaiting and commit) else None
        return {"reply": reply, "kind": kind, "ref": ref, "awaiting": awaiting}

    # cancellations are executed by the guardrail engine's order-system action; not here
    if CANCEL.search(text):
        return None

    if sc == "stuck_in_transit":
        if state.get("ref"):
            return done(f"We're already on it. The courier team is checking with the delivery partner (follow-up "
                        f"**{state['ref']}**), and we'll update you here by tomorrow.", "status")
        ref = _ref("FU")
        return done(f"I'm sorry for the wait. Your {item.lower()} left the {last.get('place', 'hub')} on "
                    f"{nice(last['date'])} and is on its way to {order['city']} with {order['courier']}, but there's "
                    f"been no new scan since then. I've asked the courier team to check with the delivery partner, "
                    f"and we'll update you here within 24 hours.\nYour follow-up ID is **{ref}**.", "courier_followup", ref)

    if sc in {"damaged", "wrong_item", "missing_item"}:
        if state.get("ref") and not photo:      # already resolved: follow-up questions go to the LLM
            return None
        waiting = session.awaiting and session.awaiting.get("order_id") == oid and session.awaiting.get("what") == "photo"
        if photo:
            if sc == "damaged":
                ref = _ref("RP")
                return done("Thank you for the photo, and I'm really sorry about this. I've booked a free replacement: "
                            f"a courier will collect the {item.lower()} within 2 business days (please keep "
                            "it in its box), and your new one ships as soon as it's picked up.\n"
                            f"Your replacement ID is **{ref}**.", "replacement", ref)
            if sc == "wrong_item":
                ref = _ref("EX")
                return done("Thanks! I've booked an exchange: a courier will collect the UK 7 pair within 2 business days "
                            f"and your UK 9 pair ships as soon as it's picked up.\nYour exchange ID is **{ref}**.",
                            "exchange", ref)
            ref = _ref("MI")
            return done("Thank you. I've opened a check with the warehouse for the missing box. We'll update you here "
                        "within 48 hours, and if it can't be found we'll send it again at no cost.\n"
                        f"Your case ID is **{ref}**.", "investigation", ref)
        if commit:
            state["asked_photo"] = True
        ask = {
            "damaged": f"Oh no, I'm sorry your {item.lower()} arrived damaged. Could you share a photo of "
                       "the damage? Just tap the camera button below, and I'll arrange a replacement right away.",
            "wrong_item": "I'm sorry about the mix-up! Could you share a photo of the size label on the box? Then I'll "
                          "arrange the exchange straight away.",
            "missing_item": "I'm sorry one box is missing. Could you share a photo of the package and its label? It "
                            "helps our team check the packing record.",
        }[sc]
        return done(ask, "photo_request", awaiting="photo")

    if sc == "out_for_delivery":
        ag = order.get("agent", {})
        if RESCHEDULE.search(text):
            d = parse_day(text) or (TODAY + timedelta(days=1))
            ref = _ref("RS")
            return done(f"No problem! I've moved the delivery to **{nice(d)}**, between 10 am and 7 pm.\n"
                        f"Your reschedule ID is **{ref}**.", "reschedule_delivery", ref)
        cod = (f" It's cash on delivery, so please keep ₹{order['item_price']:,} ready (UPI to the delivery partner "
               f"works too).") if order.get("payment_mode") == "COD" else ""
        return done(f"Good news! Your {item.lower()} is out for delivery in {last.get('place', order['city'])} today "
                    f"with {ag.get('name', 'our delivery partner')}, between {ag.get('window', '10 am and 7 pm')}.{cod}",
                    "status")

    if sc == "not_shipped":
        waiting = session.awaiting and session.awaiting.get("order_id") == oid and session.awaiting.get("what") == "address"
        if ADDRESS.search(text) or waiting:
            m = re.search(r"\bto\s+(.+?)[.?!]*$", text, re.I)
            addr = (m.group(1) if m and PIN.search(m.group(1)) else (text.strip(" .?!") if PIN.search(text) else None))
            if addr:
                if commit:
                    session.order_overrides[f"{oid}:address"] = addr
                return done(f"Done! I've updated the delivery address for your {item.lower()} to **{addr}**. It hasn't "
                            f"shipped yet, so it will go straight there, expected by {nice(order['promised_date'])}.",
                            "address_update")
            return done("Of course! What's the new address? Please include the PIN code.", "address_request",
                        awaiting="address")
        return done(f"Your {item.lower()} is being packed in {order['origin']} and hasn't shipped yet, so it's expected "
                    f"by {nice(order['promised_date'])}. While it's still packing, I can change the address or cancel "
                    "it for you.", "status")

    if sc == "very_late":
        if CHASE.search(text):
            ref = _ref("FU")
            return done("I've asked the courier team to prioritise your study table and book the next truck slot. "
                        f"We'll update you here within 24 hours.\nYour follow-up ID is **{ref}**.", "courier_followup", ref)
        return done(f"I'm really sorry. Your study table has been held at the Jaipur hub since {nice(last['date'])} "
                    "because it's a bulky item waiting for a truck slot, so it's now more than a week late. I can cancel "
                    "it for a full refund to your PayLater limit, or ask the courier team to prioritise it. Just reply "
                    "\"cancel\" or \"chase it\".", "status")

    if sc == "refund_in_progress":
        rf = order.get("refund", {})
        return done(f"Your refund of ₹{rf.get('amount', order['item_price']):,} for the {item.lower()} was started on "
                    f"{nice(rf['started'])}, after the return passed its quality check. It's on its way to your "
                    f"{rf.get('to', 'original payment method')} account and should arrive by **{nice(rf['expected_by'])}**.",
                    "refund_status")

    if sc == "missed_delivery":
        waiting = session.awaiting and session.awaiting.get("order_id") == oid and session.awaiting.get("what") == "day"
        d = parse_day(text)
        if d and (RESCHEDULE.search(text) or waiting or WHERE.search(text)):
            ref = _ref("RS")
            return done(f"No problem! I've rescheduled delivery of your {item.lower()} for **{nice(d)}**, between 10 am "
                        f"and 7 pm. {order['courier']} will try again then.\nYour reschedule ID is **{ref}**.",
                        "reschedule_delivery", ref)
        return done(f"{order['courier']} tried to deliver your {item.lower()} on {nice(last['date'])} in "
                    f"{last.get('place', order['city'])}, but couldn't reach you. When would you like them to try "
                    "again? For example, \"tomorrow\" or \"Monday\".", "reschedule_request", awaiting="day")

    if sc == "pickup_reschedule":
        waiting = session.awaiting and session.awaiting.get("order_id") == oid and session.awaiting.get("what") == "day"
        d = parse_day(text)
        if d and d.isoformat() != order.get("pickup_date"):
            ref = _ref("RP")
            return done(f"Sure! I've moved the pickup for your {item.lower()} from {nice(order['pickup_date'])} to "
                        f"**{nice(d)}**. Your refund to your card starts once it passes the doorstep check.\n"
                        f"Your pickup ID is **{ref}**.", "reschedule_pickup", ref)
        if RESCHEDULE.search(text) or waiting:
            return done("Of course! Which day works better for the pickup?", "reschedule_request", awaiting="day")
        return done(f"Your return pickup for the {item.lower()} is booked for **{nice(order['pickup_date'])}**. Once it "
                    "passes the doorstep check, your refund to your card starts. Need a different day? Just tell me.",
                    "status")
    return None


def make_path(route: str, model: str, steps: list[dict[str, Any]], tokens: dict[str, Any], memory: dict[str, Any]) -> str:
    """Two short plain-English lines describing the optimised path a message took."""
    names = {s["step"] for s in steps}
    used, base = tokens.get("used", 0), tokens.get("baseline", 0)
    saved = f"{round(100 * (1 - used / base))}%" if base else "100%"
    if route == "action" and model == "quick reply":
        first = "A quick reply written by code: no AI model needed."
    elif route == "action":
        first = ("Handled by the order system from the order's own data and tracking: no AI model needed."
                 if used == 0 else
                 "Handled by the order system from the order's own data; a small model only helped read the message.")
    elif model == "safety filter":
        first = "The safety filter stopped an attempt to change the assistant's rules: no AI model used."
    elif route == "human":
        first = ("This needs a person, so customer care got the chat with a ticket: no AI model used." if used == 0
                 else "This needs a person, so customer care got the chat with a ticket.")
    elif route == "fallback":
        first = "No sure answer, so it shared only verified facts and offered customer care, instead of guessing."
    elif route == "llm2":
        first = ("The fast LLM's draft wasn't good enough, so the frontier LLM rewrote it from the policy."
                 if "cascade" in names else
                 "Flagged as tricky, so it went straight to the frontier LLM, with only the relevant policy clauses.")
    else:
        first = "Policy search found the relevant clauses and the fast LLM answered, passing the 0.8 confidence check."
    if memory.get("new_summary_this_turn"):
        first += " The summary LLM also shortened the earlier chat."
    second = (f"Used 0 tokens instead of ~{base:,} for a naive design ({saved} saved)." if used == 0 else
              f"Used {used:,} tokens instead of ~{base:,} for a naive design ({saved} saved).")
    return f"{first}\n{second}"


DEMO_SCRIPT = {
    "title": "One order, one long chat",
    "order": {"order_id": "2", "item": "Phone (128 GB)", "title": "Arrived damaged"},
    "messages": [
        {"text": "Hi! I bought a phone last week, order 2. What's the return or replacement window for phones?",
         "attachment": None},
        {"text": "And does a replacement cost me anything?", "attachment": None},
        {"text": "Okay, so it actually arrived with a cracked screen.", "attachment": None},
        {"text": "Here is the photo.", "attachment": {"kind": "photo", "name": "cracked-screen.jpg"}},
        {"text": "Should I send the charger and the box back with it?", "attachment": None},
        {"text": "Honestly, this is the second phone from you that arrived broken. I'm really frustrated, "
                 "I need it for work by Monday!", "attachment": None},
        {"text": "Is there any way to get the replacement faster, like priority delivery?", "attachment": None},
        {"text": "Can I get something for all this trouble?", "attachment": None},
        {"text": "Will the new phone come with the full warranty?", "attachment": None},
        {"text": "Thank you, that's all!", "attachment": None},
    ],
}
