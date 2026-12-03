"""Mine the Shopzilla customer-support CSV into project data files.

Usage (from project root):
    python -I scripts/build_data.py [path/to/Customer_support_data.csv]

Produces:
    data/case_stats.json   per category / sub-category historical stats
    data/orders.json       ~300 mock orders re-dated relative to TODAY
    data/intent_train.json synthetic utterances for the intent classifier
The raw CSV is never copied into the project.
"""
from __future__ import annotations

import json
import random
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # allow `backend` import when run with python -I

import pandas as pd  # noqa: E402

from backend.synth import generate  # noqa: E402
from backend.taxonomy import BY_LABEL, label_for  # noqa: E402

DEFAULT_CSV = Path.home() / "Downloads" / "Customer_support_data.csv"
TODAY = date(2026, 11, 28)
DATA = ROOT / "data"
PII_RE = re.compile(r"\d|@|http|www", re.I)


def _minutes(df: pd.DataFrame) -> pd.Series:
    fmt = "%d-%m-%Y %H:%M"
    a = pd.to_datetime(df["Issue_reported at"], format=fmt, errors="coerce")
    b = pd.to_datetime(df["issue_responded"], format=fmt, errors="coerce")
    m = (b - a).dt.total_seconds() / 60.0
    return m.where(m >= 0)


def _examples(remarks: pd.Series, k: int = 3) -> list[str]:
    s = remarks.dropna().astype(str).str.strip()
    s = s[(s.str.len().between(18, 90)) & (~s.str.contains(PII_RE)) & (s.str.split().str.len() >= 4)]
    s = s.str.replace(r"[^\x20-\x7E]", "", regex=True).str.strip()
    counts = s.str.lower().value_counts()
    out: list[str] = []
    for txt in counts.index:
        if len(out) >= k:
            break
        out.append(txt[0].upper() + txt[1:])
    return out


def _stats(g: pd.DataFrame) -> dict:
    csat = g["CSAT Score"]
    low = float((csat <= 2).mean())
    med = g["_resp_min"].median()
    return {
        "count": int(len(g)),
        "avg_csat": round(float(csat.mean()), 3),
        "pct_csat_le2": round(low * 100, 2),
        "median_response_min": None if pd.isna(med) else round(float(med), 1),
        "typical_remarks": _examples(g["Customer Remarks"]),
        "risk": round(low, 3),
    }


def build_case_stats(df: pd.DataFrame) -> dict:
    df = df.copy()
    df["_resp_min"] = _minutes(df)
    out: dict = {"_note": "Historical signal mined from support tickets - NOT policy.",
                 "overall": _stats(df), "categories": {}, "sub_categories": {}}
    for cat, g in df.groupby("category"):
        out["categories"][cat] = _stats(g)
    for (cat, sub), g in df.groupby(["category", "Sub-category"]):
        lab = label_for(cat, sub)
        st = _stats(g)
        st["category"] = cat
        st["group"] = BY_LABEL[lab].group if lab in BY_LABEL else "POL"
        out["sub_categories"][lab] = st
    return out


STATUS_WEIGHTS = [("delivered", 30), ("shipped", 14), ("out_for_delivery", 8), ("delayed", 18),
                  ("placed", 8), ("return_pickup_scheduled", 8), ("refund_initiated", 7), ("cancelled", 7)]
PAYMENT_WEIGHTS = [("UPI", 40), ("Card", 22), ("COD", 22), ("Wallet", 8), ("PayLater", 8)]
COURIERS = ["Ekart", "Delhivery", "BlueDart", "XpressBees", "Shadowfax"]


def _pick(rng: random.Random, weights: list[tuple[str, int]]) -> str:
    return rng.choices([w[0] for w in weights], weights=[w[1] for w in weights])[0]


def _order(row: pd.Series, rng: random.Random, status: str | None = None,
           late_days: int | None = None, payment: str | None = None, cust: str | None = None) -> dict:
    status = status or _pick(rng, STATUS_WEIGHTS)
    order_dt = TODAY - timedelta(days=rng.randint(3, 25))
    sla = rng.randint(3, 7)
    promised = order_dt + timedelta(days=sla)
    delivered: date | None = None
    if status == "delayed":
        late = late_days if late_days is not None else rng.choice([1, 2, 3, 4, 5, 6, 8, 10])
        promised = TODAY - timedelta(days=late)
        order_dt = promised - timedelta(days=sla)
    elif status in {"placed", "shipped", "out_for_delivery"}:
        order_dt = TODAY - timedelta(days=rng.randint(0, 2) if status == "placed" else rng.randint(1, 4))
        promised = max(TODAY + timedelta(days=0 if status == "out_for_delivery" else rng.randint(1, 4)),
                       order_dt + timedelta(days=2))
    elif status in {"delivered", "return_pickup_scheduled", "refund_initiated"}:
        delivered = min(promised + timedelta(days=rng.choice([-1, 0, 0, 0, 1, 2])), TODAY - timedelta(days=1))
        if delivered < order_dt:
            delivered = order_dt + timedelta(days=1)
    try:
        orig = datetime.strptime(str(row["order_date_time"]), "%d-%m-%Y %H:%M")
        hhmm = orig.strftime("%H:%M")
    except ValueError:
        hhmm = "12:00"
    return {
        "order_id": str(row["Order_id"]),
        "customer_id": cust or f"CUST-{rng.randint(1000, 1119)}",
        "product_category": str(row["Product_category"]),
        "item_price": int(round(float(row["Item_price"]))),
        "city": str(row["Customer_City"]).title(),
        "status": status,
        "order_date": f"{order_dt.isoformat()}T{hhmm}",
        "promised_date": promised.isoformat(),
        "delivered_date": delivered.isoformat() if delivered else None,
        "payment_mode": payment or _pick(rng, PAYMENT_WEIGHTS),
        "customer_phone_last4": f"{rng.randint(0, 9999):04d}",
        "courier": rng.choice(COURIERS),
        "fraud_flag": False,
        "demo": False,
    }


def build_orders(df: pd.DataFrame, n: int = 300, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    cols = ["Order_id", "Item_price", "Product_category", "order_date_time", "Customer_City"]
    pool = df.dropna(subset=cols)
    pool = pool[pool["Item_price"] > 0].drop_duplicates("Order_id")
    sample = pool.sample(n=n, random_state=seed)

    def find(cat: str, lo: float, hi: float) -> pd.Series:
        c = pool[(pool["Product_category"] == cat) & pool["Item_price"].between(lo, hi)]
        return c.sample(1, random_state=seed).iloc[0]

    # Hand-shaped demo orders (UI quick-chips + tests) drawn from real rows.
    demo = [
        _order(find("Electronics", 1200, 3000), rng, status="delayed", late_days=4, payment="UPI", cust="CUST-0001"),
        _order(find("Mobile", 45000, 60000), rng, status="delivered", payment="Card", cust="CUST-0002"),
        _order(find("LifeStyle", 400, 1500), rng, status="out_for_delivery", payment="Wallet", cust="CUST-0003"),
        _order(find("Home Appliences", 12000, 30000), rng, status="refund_initiated", payment="COD", cust="CUST-0004"),
        _order(find("Furniture", 5000, 15000), rng, status="delayed", late_days=8, payment="PayLater", cust="CUST-0005"),
    ]
    demo[1]["delivered_date"] = (TODAY - timedelta(days=2)).isoformat()
    for d in demo:
        d["demo"] = True
    demo_ids = {d["order_id"] for d in demo}
    rest = [_order(r, rng) for _, r in sample.iterrows() if r["Order_id"] not in demo_ids][: n - len(demo)]
    for o in rng.sample(rest, 4):
        o["fraud_flag"] = True
    return demo + rest


def main() -> None:
    csv = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CSV
    df = pd.read_csv(csv)
    print(f"loaded {len(df):,} rows from {csv}")
    DATA.mkdir(exist_ok=True)
    stats = build_case_stats(df)
    (DATA / "case_stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"case_stats.json: {len(stats['categories'])} categories, {len(stats['sub_categories'])} sub-categories")
    orders = build_orders(df)
    (DATA / "orders.json").write_text(json.dumps(orders, indent=2), encoding="utf-8")
    print(f"orders.json: {len(orders)} orders; statuses:",
          pd.Series([o["status"] for o in orders]).value_counts().to_dict())
    rows = generate(per_label=40)
    (DATA / "intent_train.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"intent_train.json: {len(rows)} utterances, {len({r['label'] for r in rows})} labels")


if __name__ == "__main__":
    main()
