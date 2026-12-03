"""Order lookup tool over data/orders.json. The LLM never invents order data:
facts are injected as a VERIFIED ORDER DATA block built from this lookup only."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any

from .config import DATA_DIR

UUID_RE = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
PREFIX_RE = re.compile(r"\b[0-9a-f]{8,}\b", re.I)


@lru_cache(maxsize=1)
def _orders() -> dict[str, dict[str, Any]]:
    rows = json.loads((DATA_DIR / "orders.json").read_text(encoding="utf-8"))
    return {r["order_id"].lower(): r for r in rows}


def find_order(text: str) -> dict[str, Any] | None:
    db = _orders()
    if (m := UUID_RE.search(text)) and m.group(0).lower() in db:
        return db[m.group(0).lower()]
    for m in PREFIX_RE.finditer(text):
        p = m.group(0).lower()
        if not re.search(r"[a-f]", p) and len(p) < 10:  # plain numbers are not order ids
            continue
        hits = [o for k, o in db.items() if k.startswith(p)]
        if len(hits) == 1:
            return hits[0]
    return None


def mentions_order_id(text: str) -> bool:
    return bool(UUID_RE.search(text) or re.search(r"\b[0-9a-f]{8}\b", text, re.I))


def sample_orders() -> list[dict[str, Any]]:
    """Demo orders that exercise each guardrail branch (plus one 'placed' order)."""
    db = list(_orders().values())
    demo = [o for o in db if o.get("demo")]
    placed = next((o for o in db if o["status"] == "placed" and o not in demo), None)
    if placed:
        demo.append(placed)
    return [{"order_id": o["order_id"], "product_category": o["product_category"],
             "item_price": o["item_price"], "status": o["status"], "payment_mode": o.get("payment_mode"),
             **describe(o)} for o in demo]


def describe(o: dict[str, Any]) -> dict[str, str]:
    """What each demo order demonstrates, derived from its real data + the guardrail rules."""
    from .guardrails import (DELAY_COMP_MAX, DELAY_NONE_MAX, HIGH_VALUE_THRESHOLD, SENIOR_REFUND_THRESHOLD,
                             compensation_cap, days_late, return_window_check)
    short, price = o["order_id"][:8], int(o["item_price"])
    late = days_late(o)
    if o["status"] == "refund_initiated":
        senior = price > SENIOR_REFUND_THRESHOLD or o.get("payment_mode") == "COD"
        return {"scenario": "Refund in progress" + (" · senior agent" if senior else ""),
                "lesson": f"Refunds are never executed by the bot. ₹{price:,} {o.get('payment_mode')} "
                          f"{'crosses the senior-agent rule (> ₹10,000 or COD)' if senior else 'goes to a refund agent'}.",
                "expect": "Human agent", "try": f"I still haven't received my refund for {short}"}
    if price > HIGH_VALUE_THRESHOLD:
        rc = return_window_check(o)
        return {"scenario": f"High value · ₹{price:,}",
                "lesson": f"Over ₹25,000 marks the turn complex, so it skips the fast model and goes to LLM 2. "
                          f"{o['product_category']} has a {rc.window_days}-day "
                          f"{'replacement' if rc.replacement_only else 'return'} window.",
                "expect": "LLM 2", "try": f"my {short} phone arrived damaged, what are my options?"}
    if late > DELAY_COMP_MAX:
        return {"scenario": f"{late} days late",
                "lesson": "7+ days late: no SuperCoins. The customer is offered cancel + full refund or escalation, "
                          "so it goes to a human.", "expect": "Human agent", "try": f"my order {short} still hasn't come"}
    if late > DELAY_NONE_MAX:
        return {"scenario": f"{late} days late · ₹{compensation_cap(price)} goodwill",
                "lesson": f"3–6 days late: code grants min(₹200, 10% of ₹{price:,}) = ₹{compensation_cap(price)} "
                          "in SuperCoins, once per order. The model only phrases it.",
                "expect": "LLM 1", "try": f"my order {short} is late, where is it?"}
    if o["status"] == "placed":
        return {"scenario": "Not shipped yet",
                "lesson": "Cancelling before dispatch is free (CAN-7.1). A prepaid refund still goes to a human "
                          "refund agent.", "expect": "Human agent", "try": f"please cancel my order {short}"}
    return {"scenario": o["status"].replace("_", " ").capitalize(),
            "lesson": "A plain status question: the cheapest path. The fast model answers from verified order "
                      "data; no frontier call.", "expect": "LLM 1", "try": f"when will my parcel {short} arrive?"}


def order_block(order: dict[str, Any] | None) -> str:
    if not order:
        return "No order is linked to this conversation. If the customer needs order-specific help, ask for the order ID."
    keep = ["order_id", "product_category", "item_price", "status", "order_date", "promised_date",
            "delivered_date", "payment_mode", "courier", "city"]
    lines = [f"{k}: {order.get(k)}" for k in keep if order.get(k) is not None]
    return ("Logged-in session: customer identity is already verified per FRD-10.2 - do NOT ask for "
            "phone digits or other verification.\n" + "\n".join(lines))
