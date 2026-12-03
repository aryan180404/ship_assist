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

POLICY_AMOUNTS = {COMP_ABS_CAP, COMP_CUSTOMER_30D_CAP, SENIOR_REFUND_THRESHOLD, HIGH_VALUE_THRESHOLD}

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


@dataclass
class CompResult:
    amount: int
    reason: str
    band: str


def compute_compensation(order: dict[str, Any], days_late: int, ledger: CompensationLedger = LEDGER,
                         today: date = TODAY) -> CompResult:
    """Pure calculation (does not record). Delay bands from the contract."""
    if days_late <= 0:
        return CompResult(0, "not delayed", "on_time")
    if days_late <= DELAY_NONE_MAX:
        return CompResult(0, f"{days_late} day(s) late: apology + ETA only", "1-2")
    if days_late > DELAY_COMP_MAX:
        return CompResult(0, f"{days_late} days late: offer cancel + full refund or escalate", "7+")
    if order.get("fraud_flag"):
        return CompResult(0, "account/order has a fraud flag - no compensation (CMP-6.2)", "3-6")
    cap = compensation_cap(order.get("item_price", 0))
    if ledger.order_grant(order["order_id"]):
        return CompResult(0, "goodwill already granted for this order (max one per order)", "3-6")
    remaining = COMP_CUSTOMER_30D_CAP - ledger.customer_total_30d(order.get("customer_id", "?"), today)
    amount = max(0, min(cap, remaining))
    if amount == 0:
        return CompResult(0, "customer reached ₹500 goodwill limit for 30 days", "3-6")
    return CompResult(amount, f"{days_late} days late: goodwill min(₹200, 10% of ₹{order.get('item_price')})"
                              f"{' limited by 30-day cap' if amount < cap else ''}", "3-6")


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

    def to_prompt(self) -> str:
        lines = [f"level={self.level}; action={self.action}; requires_human={self.requires_human}"
                 f"{'; senior_agent=True' if self.senior else ''}"]
        if self.compensation:
            lines.append(f"AUTHORISED goodwill: ₹{self.compensation['amount']} as {self.compensation['type']} "
                         "(already credited by the system - you may tell the customer).")
        else:
            lines.append("NO compensation is authorised this turn - do not offer or promise any money.")
        lines += [f"- {f}" for f in self.facts]
        if self.next_steps:
            lines.append("Next steps: " + " | ".join(self.next_steps))
        lines.append("Allowed ₹ amounts in reply: " + (", ".join(f"₹{a}" for a in sorted(self.allowed_amounts)) or "none"))
        return "\n".join(lines)

    def public(self) -> dict[str, Any]:
        d = asdict(self)
        d["allowed_amounts"] = sorted(self.allowed_amounts)
        return d


REFUND_WORDS = re.compile(r"\b(refund|money back|paisa wapas|paise wapas|return (my|the) money|reimburse)", re.I)
REFUND_INFO = re.compile(r"\b(how (long|many days|much time)|when (will|do|does|would)|timeline|how does|"
                         r"how do refunds|which (account|method)|kitne din|kab tak|policy)\b", re.I)
REFUND_REQUEST = re.compile(r"\b(i (want|need|demand|would like)|give me|process (my|the|a)|initiate|start|"
                            r"get my money|not (received|got|credited)|still (not|haven't|hasn't)|overdue|"
                            r"where is my refund|refund (me|my|this|it))\b", re.I)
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
        d.allowed_amounts |= {price, compensation_cap(price)}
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

    # --- refunds: never executed by the bot
    refund_ask = group == "REF" or bool(REFUND_WORDS.search(text))
    # A question ABOUT refunds (timelines, status, method) is L0 info the bot may answer (REF-5.2/5.3);
    # only a request to GET a refund (or a complaint that one is overdue) goes to a human refund agent.
    refund_info = refund_ask and bool(REFUND_INFO.search(text)) and not REFUND_REQUEST.search(text)
    if refund_info:
        mode = order.get("payment_mode") if order else None
        d.facts.append(f"Refund timeline for {mode}: {REFUND_TIMELINES.get(mode, '5-7 business days after pickup QC')}"
                       if mode else "Refund timelines: UPI/wallet 1-3 business days after pickup QC; cards/netbanking "
                                    "5-7; COD 7-10 by bank transfer after bank details are verified by an agent")
        d.facts.append("Informational refund question: explain the timeline; do not promise or start a refund")
        d.action = "refund_info"
        refund_ask = False
    if refund_ask:
        price = int(order.get("item_price", 0)) if order else 0
        cod = bool(order and order.get("payment_mode") == "COD")
        second = bool(order and ledger.refund_count(order["order_id"]) >= 1)
        senior = (price > SENIOR_REFUND_THRESHOLD or cod or bool(order and order.get("fraud_flag"))
                  or "fraud" in sig or "legal_threat" in sig or second)
        human("refund requested - refunds are executed only by a human refund agent", senior=senior)
        d.action = "refund_handoff"
        mode = order.get("payment_mode") if order else None
        if mode:
            d.facts.append(f"Refund timeline for {mode}: {REFUND_TIMELINES.get(mode, '5-7 business days after pickup QC')}")
        else:
            d.facts.append("Refund timelines: UPI/wallet 1-3 business days after pickup QC; cards/netbanking 5-7; "
                           "COD 7-10 by bank transfer after bank details are verified by an agent")
        if senior:
            d.facts.append("Routed to a senior refund agent (specialist review) - do not reveal the internal reason")

    # --- delay compensation
    if order and d.days_late and group in {"ORD", "CAN"} and not refund_ask:
        comp = compute_compensation(order, d.days_late, ledger, today)
        d.facts.append(f"Delay band {comp.band}: {comp.reason}")
        if comp.band == "7+":
            d.action = "offer_cancel_refund_or_escalate"
            d.next_steps.append("Offer: cancel with full refund (processed by a human refund agent) or escalate to the courier team")
            human("delivery 7+ days late - cancel+refund or escalation needed")
        elif comp.amount > 0:
            if commit:
                ledger.record(order["order_id"], order.get("customer_id", "?"), comp.amount, today)
            d.compensation = {"amount": comp.amount, "type": "SuperCoins"}
            d.allowed_amounts.add(comp.amount)
            d.action = "goodwill_compensation"
            d.level = "L1"
        elif comp.band == "1-2":
            d.action = "apologise_with_eta"

    # --- demand above cap
    demanded = [a for a in extract_amounts(text) if COMP_DEMAND.search(text)]
    if demanded and order and max(demanded) > compensation_cap(order.get("item_price", 0)) and not refund_ask:
        d.facts.append("Customer demand exceeds the bot's self-authorised goodwill limit; human approval needed")

    # --- returns
    if order and group == "RET":
        rc = return_window_check(order, today)
        d.return_check = asdict(rc)
        if rc.window_days == 0:
            d.facts.append(f"{order['product_category']}: {rc.note}")
        elif rc.days_since_delivery is None:
            d.facts.append(rc.note)
        else:
            d.facts.append(
                f"Return window for {order['product_category']}: {rc.window_days} days"
                f"{' (' + rc.note + ')' if rc.note else ''}; delivered {rc.days_since_delivery} day(s) ago -> "
                f"{'ELIGIBLE' if rc.eligible else 'OUTSIDE window'}")
            if rc.eligible:
                d.action = "replacement_request" if rc.replacement_only else "return_request"
                d.level = "L1"
                d.next_steps.append("Reverse pickup within 2 business days; item must pass doorstep QC")
        if order.get("item_price", 0) > HIGH_VALUE_THRESHOLD and label in {"Damaged", "Wrong", "Missing", "Product related Issues"}:
            d.facts.append("High-value item (> ₹25,000): a specialist reviews the damage/missing report")

    # --- cancellation
    if order and group == "CAN" and label != "Seller Cancelled Order":
        st = order["status"]
        if st == "placed":
            d.action = "cancel_before_ship"
            d.level = "L1"
            if order.get("payment_mode") != "COD":
                human("prepaid cancellation - refund to source is processed by a human refund agent")
        elif st in {"shipped", "out_for_delivery", "delayed"}:
            d.facts.append("Order already shipped: customer may refuse delivery or return within the window")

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
