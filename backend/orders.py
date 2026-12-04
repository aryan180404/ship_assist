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
    from .scenarios import find_demo
    demo = find_demo(text)          # demo orders 1-10 ("order 3", "#3")
    if demo:
        return demo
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
    """The 10 demo scenario orders (ids 1-10) shown in the UI."""
    from .scenarios import demo_orders
    demo = list(demo_orders().values())
    if demo:
        keys = ("order_id", "item", "title", "description", "try", "expect", "status", "product_category",
                "item_price", "city", "payment_mode")
        return [{**{k: o.get(k) for k in keys}, "scenario": o["title"], "lesson": o["description"]} for o in demo]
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
                             days_late, return_window_check)
    short, price = o["order_id"][:8], int(o["item_price"])
    late = days_late(o)
    if o["status"] == "refund_initiated":
        senior = price > SENIOR_REFUND_THRESHOLD or o.get("payment_mode") == "COD"
        return {"scenario": "Refund in progress" + (" · cash on delivery" if o.get("payment_mode") == "COD" else ""),
                "lesson": (f"Cash on delivery: a person must confirm bank details before the refund, so this one goes "
                           f"to customer care." if o.get("payment_mode") == "COD" else
                           "Refund already started: the bot gives the status and timeline; a person steps in only if it is overdue."),
                "expect": "Human agent", "try": f"I still haven't received my refund for {short}"}
    if price > HIGH_VALUE_THRESHOLD:
        rc = return_window_check(o)
        return {"scenario": f"High value · ₹{price:,}",
                "lesson": f"Over ₹25,000 marks the turn complex, so it skips the fast LLM and goes to the frontier LLM. "
                          f"{o['product_category']} has a {rc.window_days}-day "
                          f"{'replacement' if rc.replacement_only else 'return'} window.",
                "expect": "Frontier LLM", "try": f"my {short} phone arrived damaged, what are my options?"}
    if late > DELAY_COMP_MAX:
        return {"scenario": f"{late} days late",
                "lesson": "7+ days late: the bot offers to cancel it now with a full refund. Reply \"cancel\" and the "
                          "order system does it, no person needed.", "expect": "Fast LLM", "try": f"my order {short} still hasn't come"}
    if late > DELAY_NONE_MAX:
        return {"scenario": f"{late} days late",
                "lesson": "The bot explains the delay and the order status. It never grants compensation: if the "
                          "customer asks for some, a human agent decides, after checking why it is late.",
                "expect": "Fast LLM", "try": f"my order {short} is late, where is it?"}
    if o["status"] == "placed":
        return {"scenario": "Not shipped yet",
                "lesson": "Not shipped yet, so the order system cancels it on the spot and refunds the original "
                          "payment automatically.", "expect": "Order system", "try": f"please cancel my order {short}"}
    return {"scenario": o["status"].replace("_", " ").capitalize(),
            "lesson": "A plain status question: the cheapest path. The fast LLM answers from verified order "
                      "data; no frontier call.", "expect": "Fast LLM", "try": f"when will my parcel {short} arrive?"}


def order_block(order: dict[str, Any] | None) -> str:
    if not order:
        return "No order is linked to this conversation. If the customer needs order-specific help, ask for the order ID."
    keep = ["order_id", "item", "product_category", "item_price", "status", "order_date", "promised_date",
            "delivered_date", "payment_mode", "courier", "origin", "city"]
    lines = [f"{k}: {order.get(k)}" for k in keep if order.get(k) is not None]
    for ev in order.get("tracking", []):
        lines.append(f"tracking {ev['date']} {ev['place']}: {ev['event']}")
    return ("Logged-in session: customer identity is already verified per FRD-10.2 - do NOT ask for "
            "phone digits or other verification.\n" + "\n".join(lines))


def apply_action(order: dict[str, Any], kind: str, *, commit: bool, overrides: dict | None = None) -> str:
    """The 'order system' side of an automated action. Returns the reference number.
    The change is recorded per chat session (overrides), never in the shared mock database, so every
    visitor of the public demo starts from the same orders. Dry runs (commit=False) record nothing."""
    import random
    ref = ("CN-" if kind == "cancel_order" else "RP-") + str(random.randint(100000, 999999))
    if commit and overrides is not None:
        overrides[order["order_id"]] = "cancelled" if kind == "cancel_order" else "return_pickup_scheduled"
    return ref
