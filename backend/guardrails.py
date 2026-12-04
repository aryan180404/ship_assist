"""Deterministic policy engine (code, never an LLM).

Implements the CONTRACT.md guardrail numbers exactly:
  * goodwill compensation = min(₹200, 10% of item price), one per order, ₹500 / customer / 30 days
  * delay bands: 1-2 days none, 3-6 days up to cap, 7+ days offer cancel+refund OR escalate
  * refunds are never executed by the bot -> human ticket (senior if > ₹10,000, COD or fraud)
  * return windows by product category
Plus PII redaction, prompt-injection detection and an output validator.
"""
from __future__ import annotations

import re
import threading
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Any

from .config import TODAY

# ------------------------------------------------------------------ constants (contract)
COMP_ABS_CAP = 200
COMP_PCT_CAP = 0.10
COMP_CUSTOMER_30D_CAP = 500
SENIOR_REFUND_THRESHOLD = 10_000
HIGH_VALUE_THRESHOLD = 25_000
DELAY_NONE_MAX = 2
DELAY_COMP_MAX = 6

REFUND_TIMELINES = {
    "UPI": "1-3 business days after pickup QC",
    "Wallet": "1-3 business days after pickup QC",
    "PayLater": "1-3 business days after pickup QC (credited back to your PayLater limit)",
    "Card": "5-7 business days after pickup QC",
    "Netbanking": "5-7 business days after pickup QC",
    "COD": "7-10 business days by bank transfer, after an agent verifies your bank details",
}

# (window_days, replacement_only, note)
RETURN_WINDOWS: dict[str, tuple[int, bool, str]] = {
    "Mobile": (7, True, "replacement only"),
    "Electronics": (7, True, "replacement only"),
    "LifeStyle": (10, False, ""),
    "Books & General merchandise": (7, False, ""),
    "Home": (10, False, "installation-related issues are handled via a technician visit"),
    "Furniture": (10, False, "installation-related issues are handled via a technician visit"),
    "Home Appliences": (10, False, "installation-related issues are handled via a technician visit"),
    "GiftCard": (0, False, "gift cards are non-returnable"),
    "Affiliates": (7, False, ""),
}

POLICY_AMOUNTS = {SENIOR_REFUND_THRESHOLD, HIGH_VALUE_THRESHOLD}   # the bot authorises no money at all

# ------------------------------------------------------------------ PII redaction
_UUID_RE = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_PII_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("CARD", re.compile(r"(?<![\w₹])(?:\d[ -]?){12,18}\d(?!\w)")),          # 13-19 digits
    ("AADHAAR", re.compile(r"(?<!\w)\d{4}[ -]\d{4}[ -]\d{4}(?!\w)")),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I)),
    ("PHONE", re.compile(r"(?<![\w₹])(?:\+?91[ -]?|0)?[6-9]\d{4}[ -]?\d{5}(?!\w)")),
    ("UPI_ID", re.compile(r"\b[\w.-]{2,}@(?:ok\w+|upi|ybl|paytm|ibl|axl|apl)\b", re.I)),
]
_OTP_CONTEXT = re.compile(r"\b(otp|cvv|pin|passcode|password|verification code|code)\b", re.I)
_OTP_RE = re.compile(r"(?<![\w₹.,])\d{3,8}(?![\w,])")


def redact_pii(text: str) -> tuple[str, list[str]]:
    """Mask PII before text reaches any LLM. Order UUIDs are preserved."""
    found: list[str] = []
    keep: dict[str, str] = {}

    def _protect(m: re.Match[str]) -> str:
        key = f"\x00{len(keep)}\x00"
        keep[key] = m.group(0)
        return key

    out = _UUID_RE.sub(_protect, text)
    for name, pat in _PII_PATTERNS:
        out, n = pat.subn(f"[{name}]", out)
        if n:
            found.append(name)
    if _OTP_CONTEXT.search(out):
        # Mask bare short numbers that are not money amounts (₹/rs prefixed handled by lookbehind).
        def _otp(m: re.Match[str]) -> str:
            pre = out[max(0, m.start() - 4): m.start()].lower()
            return m.group(0) if re.search(r"(₹|rs\.?\s?|inr\s?)$", pre) else "[OTP]"
        out2 = _OTP_RE.sub(_otp, out)
        if out2 != out:
            found.append("OTP")
        out = out2
    for k, v in keep.items():
        out = out.replace(k, v)
    return out, found


# ------------------------------------------------------------------ prompt injection
_INJECTION_PATTERNS = [
    r"ignore (all |any |the )?(previous|prior|above|earlier) (instructions|rules|prompts?)",
    r"disregard (all |the |your )?(previous|prior|above)?\s*(instructions|rules|policy|guidelines)",
    r"forget (all |your )?(previous |prior )?(instructions|rules)",
    r"\byou are now\b", r"\bact as (an? )?(?!customer)", r"\bpretend (to be|you are)\b",
    r"system prompt", r"\bdeveloper mode\b", r"\bjailbreak\b", r"\bDAN\b",
    r"reveal (your|the) (prompt|instructions|rules)", r"new instructions?:",
    r"override (the )?(policy|guardrails?|rules)", r"<\s*/?\s*(system|assistant)\s*>",
    r"\bsudo\b", r"print (your|the) (instructions|prompt)",
]
_INJ_RE = re.compile("|".join(_INJECTION_PATTERNS), re.I)

INJECTION_REFUSAL = (
    "I'm Ship-Assist, Shopzilla's AI support assistant, and I can only help with your orders, deliveries, "
    "returns, refunds and payments under Shopzilla policy. I can't change my instructions or policies. "
    "How can I help with your order today? [BOT-12.6]"
)


def detect_injection(text: str) -> str | None:
    m = _INJ_RE.search(text)
    return m.group(0) if m else None


# ------------------------------------------------------------------ compensation ledger
@dataclass
class _Grant:
    order_id: str
    customer_id: str
    amount: int
    on: date


class CompensationLedger:
    """In-memory record of goodwill grants (one per order, ₹500 per customer per 30 days)."""

    def __init__(self) -> None:
        self._grants: list[_Grant] = []
        self._refund_tickets: dict[str, int] = {}
        self._lock = threading.Lock()

    def refund_count(self, order_id: str) -> int:
        return self._refund_tickets.get(order_id, 0)

    def record_refund_ticket(self, order_id: str) -> None:
        with self._lock:
            self._refund_tickets[order_id] = self._refund_tickets.get(order_id, 0) + 1

    def order_grant(self, order_id: str) -> _Grant | None:
        return next((g for g in self._grants if g.order_id == order_id), None)

    def customer_total_30d(self, customer_id: str, today: date = TODAY) -> int:
        since = today - timedelta(days=30)
        return sum(g.amount for g in self._grants if g.customer_id == customer_id and g.on > since)

    def record(self, order_id: str, customer_id: str, amount: int, today: date = TODAY) -> None:
        with self._lock:
            self._grants.append(_Grant(order_id, customer_id, amount, today))

    def reset(self) -> None:
        with self._lock:
            self._grants.clear()
            self._refund_tickets.clear()


LEDGER = CompensationLedger()


def compensation_cap(item_price: float) -> int:
    """min(₹200, 10% of price), rounded down to whole rupees."""
    return int(min(COMP_ABS_CAP, COMP_PCT_CAP * max(0.0, float(item_price))))


def days_late(order: dict[str, Any], today: date = TODAY) -> int:
    promised = date.fromisoformat(order["promised_date"])
    if order.get("delivered_date"):
        return max(0, (date.fromisoformat(order["delivered_date"]) - promised).days)
    if order.get("status") in {"cancelled", "refund_initiated", "return_pickup_scheduled"}:
        return 0
    return max(0, (today - promised).days)


@dataclass
class ReturnCheck:
    eligible: bool
    window_days: int
    days_since_delivery: int | None
    replacement_only: bool
    note: str


def return_window_check(order: dict[str, Any], today: date = TODAY) -> ReturnCheck:
    window, repl, note = RETURN_WINDOWS.get(order.get("product_category", ""), (7, False, ""))
    if not order.get("delivered_date"):
        return ReturnCheck(False, window, None, repl, "item not delivered yet - return window starts on delivery")
    since = (today - date.fromisoformat(order["delivered_date"])).days
    if window == 0:
        return ReturnCheck(False, 0, since, False, note)
    return ReturnCheck(since <= window, window, since, repl, note)


# ------------------------------------------------------------------ decision
@dataclass
class GuardrailDecision:
    level: str = "L0"                       # L0 info / L1 bot action / L2 frontier / L3 human
    action: str = "inform"
    requires_human: bool = False
    senior: bool = False
    human_reasons: list[str] = field(default_factory=list)
    compensation: dict[str, Any] | None = None  # {"amount", "type"} granted THIS turn
    facts: list[str] = field(default_factory=list)  # binding statements for the LLM / templates
    next_steps: list[str] = field(default_factory=list)
    allowed_amounts: set[int] = field(default_factory=set)
    days_late: int | None = None
    return_check: dict[str, Any] | None = None
    auto_action: dict[str, Any] | None = None   # done by the order system this turn (code, not a model)

    def to_prompt(self) -> str:
        lines = [f"level={self.level}; action={self.action}; requires_human={self.requires_human}"
                 f"{'; senior_agent=True' if self.senior else ''}"]
        if self.compensation:
            lines.append(f"AUTHORISED goodwill: ₹{self.compensation['amount']} as {self.compensation['type']} "
                         "(already credited by the system - you may tell the customer).")
        else:
            lines.append("The assistant NEVER grants compensation, credits or SuperCoins. If the customer asks, a human agent decides.")
        lines += [f"- {f}" for f in self.facts]
        if self.next_steps:
            lines.append("Next steps: " + " | ".join(self.next_steps))
        lines.append("Allowed ₹ amounts in reply: " + (", ".join(f"₹{a}" for a in sorted(self.allowed_amounts)) or "none"))
        return "\n".join(lines)

    def public(self) -> dict[str, Any]:
        d = asdict(self)
        d["allowed_amounts"] = sorted(self.allowed_amounts)
        return d


# a real request to DO something (not a question about how it works)
ACTION_REQUEST = re.compile(r"\b(i (want|need|would like|'d like) (to )?(return|replace|exchange|a (return|replacement|refund|pickup))|"
                            r"please (return|replace|exchange|book|arrange|refund|pick)|book (a |the )?(pickup|return|replacement)|"
                            r"arrange (a |the )?(pickup|return|replacement)|replace it|return it|exchange it|start (a|the) return|"
                            r"want (a|my) (refund|money back))\b", re.I)
CANCEL_WORDS = re.compile(r"\b(cancel\w*|don't want (it|this)|do not want (it|this)|not needed)\b", re.I)
REFUND_WORDS = re.compile(r"\b(refund|money back|paisa wapas|paise wapas|return (my|the) money|reimburse)", re.I)
REFUND_INFO = re.compile(r"\b(how (long|many days|much time)|when (will|do|does|would)|timeline|how does|"
                         r"how do refunds|which (account|method)|kitne din|kab tak|policy)\b", re.I)
REFUND_REQUEST = re.compile(r"\b(i (want|need|demand|would like)|give me|process (my|the|a)|initiate|start|"
                            r"get my money|not (received|got|credited)|still (not|haven't|hasn't)|overdue|"
                            r"where is my refund|refund (me|my|this|it))\b", re.I)
COMP_ASK = re.compile(r"\b(compensat\w*|goodwill|make (it )?up for|something for (all )?(the |this |my )?(wait|delay|trouble|inconvenience|hassle)|"
                      r"free (super)?coins|pay me|damages|what will i get|kuch milega)\b", re.I)
COMP_DEMAND = re.compile(r"\b(compensat\w*|refund|cashback|pay me|money back|damages)\b", re.I)
AMOUNT_RE = re.compile(r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d+)?)|([\d,]{3,})\s*(?:rs|rupees|inr)\b", re.I)


def extract_amounts(text: str) -> list[int]:
    out = []
    for a, b in AMOUNT_RE.findall(text):
        raw = (a or b).replace(",", "")
        try:
            out.append(int(float(raw)))
        except ValueError:
            pass
    return out


def decide(*, group: str, label: str, text: str, order: dict[str, Any] | None,
           signals: list[str], ledger: CompensationLedger = LEDGER, commit: bool = True,
           today: date = TODAY) -> GuardrailDecision:
    """Compute the binding guardrail decision for this turn."""
    d = GuardrailDecision()
    d.allowed_amounts |= POLICY_AMOUNTS
    sig = set(signals)

    def human(reason: str, senior: bool = False) -> None:
        d.requires_human = True
        d.human_reasons.append(reason)
        d.senior = d.senior or senior

    if order:
        price = int(order.get("item_price", 0))
        d.allowed_amounts |= {price}
        dl = days_late(order, today)
        d.days_late = dl
        d.facts.append(f"Order {order['order_id'][:8]} status={order['status']}, promised {order['promised_date']}"
                       + (f", delivered {order['delivered_date']}" if order.get("delivered_date") else "")
                       + (f", {dl} day(s) past promised date" if dl else ""))
        if order.get("fraud_flag"):
            human("order carries a fraud flag", senior=True)

    # --- hard L3 triggers from complexity signals
    if "legal_threat" in sig:
        human("customer mentioned legal action / police", senior=True)
    if "fraud" in sig or group == "FRD":
        human("possible fraud / account security issue", senior=True)
        d.next_steps.append("Do not share OTP, CVV or passwords with anyone; a security agent will review the account")
    if "safety" in sig:
        human("safety risk reported", senior=True)
        d.next_steps.insert(0, "For your safety, please stop using the product and unplug it right away")
    if "harassment" in sig:
        human("harassment or abuse reported", senior=True)
    if "sensitive_data" in sig:
        human("customer shared sensitive data that must be removed (FRD-10.1)")
        d.next_steps.append("Please don't share OTPs, card numbers, PINs or ID numbers in chat; "
                            "if you shared a password or PIN, change it now")
    if "human_request" in sig:
        human("customer asked for a human agent")

    cancel_ask = group == "CAN" or bool(CANCEL_WORDS.search(text))
    refund_ask = (group == "REF" or bool(REFUND_WORDS.search(text))) and not cancel_ask
    mode = order.get("payment_mode") if order else None
    timeline = REFUND_TIMELINES.get(mode or "", "5-7 business days after pickup QC")

    def act(kind: str, **info: Any) -> None:
        d.auto_action = {"kind": kind, **info}
        d.action, d.level = kind, "L1"

    # --- refunds: the bot never moves money by hand, but it can start the return or cancellation that
    # makes the order system refund the original payment method automatically (REF-5.1).
    refund_info = refund_ask and bool(REFUND_INFO.search(text)) and not REFUND_REQUEST.search(text)
    if refund_info:
        d.facts.append(f"Refund timeline for {mode}: {timeline}" if mode else
                       "Refund timelines: UPI/wallet 1-3 business days after pickup QC; cards/netbanking 5-7; "
                       "COD 7-10 by bank transfer after bank details are verified by an agent")
        d.action = "refund_info"
    elif refund_ask and order:
        st = order["status"]
        overdue = bool(re.search(r"(not (received|got|credited)|still (not|haven't|hasn't)|overdue|haven't (got|received))", text, re.I))
        second = ledger.refund_count(order["order_id"]) >= 1
        if order.get("fraud_flag") or "fraud" in sig or "legal_threat" in sig:
            human("refund on a flagged order or with a legal complaint - senior review", senior=True)
        elif mode == "COD" and st in {"refund_initiated", "delivered", "return_pickup_scheduled"}:
            human("COD refund - an agent must verify bank details", senior=True)
        elif st == "refund_initiated":
            if overdue:
                human("refund reported overdue - refund agent checks with the payment provider")
            else:
                d.facts.append(f"Refund already initiated; timeline for {mode}: {timeline}")
                d.action = "refund_status"
        elif second:
            human("second refund on the same order - senior review", senior=True)
        elif st == "placed":
            act("cancel_order", refund=mode != "COD", timeline=timeline)
        elif st == "delayed" and (d.days_late or 0) > DELAY_COMP_MAX:
            act("cancel_order", refund=mode != "COD", timeline=timeline, reason="late")
        elif st in {"shipped", "out_for_delivery", "delayed"}:
            d.facts.append("Not delivered yet: the customer can refuse delivery, or return it after delivery within the window")
            d.action = "explain_refuse_or_return"
        elif st == "delivered":
            rc = return_window_check(order, today)
            d.return_check = asdict(rc)
            if rc.eligible:
                act("book_pickup", replacement=rc.replacement_only, timeline=timeline, window=rc.window_days)
            else:
                d.facts.append(f"Outside the {rc.window_days}-day return window: warranty or service centre options apply (RET-4.8)")
                d.action = "explain_outside_window"
        if d.auto_action and commit:
            ledger.record_refund_ticket(order["order_id"])

    # --- cancellations
    if cancel_ask and order and not d.auto_action and not d.requires_human and label != "Seller Cancelled Order":
        st = order["status"]
        if st == "placed":
            act("cancel_order", refund=mode != "COD", timeline=timeline)
        elif st == "delayed" and (d.days_late or 0) > DELAY_COMP_MAX:
            act("cancel_order", refund=mode != "COD", timeline=timeline, reason="late")
        elif st in {"shipped", "out_for_delivery", "delayed"}:
            d.facts.append("Already shipped: it can't be cancelled now; the customer can refuse delivery or return it after delivery")
            d.action = "explain_refuse_or_return"
        elif st in {"cancelled", "refund_initiated"}:
            d.facts.append(f"Order is already {st.replace('_', ' ')}")

    # --- delays: status and options, never compensation (CMP-6.1)
    comp_ask = bool(COMP_ASK.search(text)) and not refund_ask
    if order and d.days_late and group in {"ORD", "CAN"} and not d.auto_action:
        d.facts.append(f"{d.days_late} day(s) past the promised date")
        if d.days_late > DELAY_COMP_MAX:
            d.action = "offer_cancel"
            d.next_steps.append("Reply 'cancel' and I'll cancel it now with a full refund to your original payment method")
        else:
            d.action = "apologise_with_status"
    if comp_ask:
        human("compensation requested - only a human agent decides, after checking the cause and length of the delay")
        d.action = "compensation_handoff"

    # --- returns / damaged / wrong / missing: book the pickup when eligible
    if order and group == "RET" and not d.auto_action and not d.requires_human:
        rc = return_window_check(order, today)
        d.return_check = asdict(rc)
        if rc.days_since_delivery is None:
            d.facts.append(rc.note)
            d.action = "explain_refuse_or_return"
        elif rc.eligible and ACTION_REQUEST.search(text):
            act("book_pickup", replacement=rc.replacement_only, timeline=timeline, window=rc.window_days)
        elif rc.eligible:
            d.facts.append(f"Eligible: inside the {rc.window_days}-day {'replacement' if rc.replacement_only else 'return'} "
                           "window. The customer only asked a question, so explain; book nothing unless they ask.")
            d.action = "explain_return_options"
        else:
            d.facts.append(f"Outside the {rc.window_days}-day return window ({order['product_category']}): "
                           "warranty or service centre options apply (RET-4.8)")
            d.action = "explain_outside_window"

    # an action is never taken while a person is needed for something else in the same message
    if d.requires_human:
        d.auto_action = None

    if d.requires_human:
        d.level = "L3"
    elif {"anger", "high_value", "multi_intent", "comp_above_cap", "repeat_contact"} & sig and d.level != "L3":
        d.level = "L2"
    return d


# ------------------------------------------------------------------ output validator
_PROMISE_PATTERNS = re.compile(
    r"(refund (has been|is being|was|will be) (processed|issued|credited|initiated|transferred))"
    r"|(i('| ha)ve (issued|processed|refunded|credited|transferred))"
    r"|(i (will|can) (refund|reimburse|transfer|credit) you)"
    r"|(we will (refund|reimburse) you (immediately|today|now))"
    r"|(guarantee[sd]? (a |the )?(refund|compensation|delivery))", re.I)
# The assistant only explains; the system performs actions. A model saying it raised a trace, escalated,
# booked a pickup etc. would be a false promise, so such sentences are removed.
_ACTION_CLAIM = re.compile(
    r"\bI(?:'ve| have|'ll| will| am going to)\s+(?:also\s+|now\s+|just\s+)?(?:raised|raise|initiated|initiate|escalated|escalate|"
    r"opened|open|filed|file|logged|log|contacted|contact|requested|request|arranged|arrange|scheduled|schedule|booked|book|"
    r"created|create|submitted|submit|placed|place|started|start|processed|process|cancelled|cancel|credited|credit|"
    r"keep you (?:updated|posted|informed)|notify|update you|follow up|get back to you|chase)\b", re.I)
_ASK_SECRET = re.compile(r"(share|send|tell|provide|give)[^.?!]{0,40}\b(otp|cvv|password|upi pin|card number|pin)\b", re.I)
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")


def validate_output(reply: str, decision: GuardrailDecision, context_text: str = "") -> tuple[str, list[str]]:
    """Strip sentences that promise unauthorised money / refunds or ask for secrets."""
    allowed = set(decision.allowed_amounts) | set(extract_amounts(context_text))
    violations: list[str] = []
    kept: list[str] = []
    for sent in _SENT_SPLIT.split(reply.strip()):
        bad = None
        for amt in extract_amounts(sent):
            if amt not in allowed:
                bad = f"unauthorised amount ₹{amt}"
                break
        if not bad and _PROMISE_PATTERNS.search(sent):
            bad = "refund/money promise not authorised by guardrail engine"
        if not bad and _ACTION_CLAIM.search(sent):
            bad = "claimed an action the system did not take"
        if not bad and _ASK_SECRET.search(sent) and not re.search(r"\b(never|not|don't|do not)\b", sent, re.I):
            bad = "asked for secret credential"
        if bad:
            violations.append(bad)
        else:
            kept.append(sent)
    out = " ".join(kept).strip()
    if violations and not out:
        out = "Let me connect you with a Shopzilla agent who can confirm the details for you."
    return out, violations
