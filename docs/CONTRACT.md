# Shopzilla Ship-Assist — shared build contract (all sub-agents follow this)

Brand: "Shopzilla" (the dataset's anonymised name for a Flipkart-style marketplace). Product: **Ship-Assist**, an AI customer-support chat for shipping/e-commerce orders. Currency INR (₹).
Portfolio link (must appear in the deck and in the chat UI footer/about): https://aryanagarwalsportfolio.vercel.app/

## Folder layout (project root = shipping-support-ai/)
- data/guidelines.md        — policy document = RAG corpus (priority #1 knowledge source)
- data/orders.json          — mock order DB sampled from the dataset (built by backend)
- data/case_stats.json      — per category/sub-category stats mined from the dataset (built by backend)
- backend/                  — FastAPI app (python), `python -m backend.app` or `uvicorn backend.app:app --port 8000` from project root
- frontend/index.html (+ css/js) — chat UI, served at `/`
- deck/index.html           — architecture HTML deck, served at `/deck` ; chat UI opens it in an overlay/iframe
- docs/                     — architecture notes

## guidelines.md format (RAG chunking depends on this)
- Every clause is a `###` heading whose text starts with a clause id in brackets, e.g. `### [REF-2.3] Refund caps for delayed delivery`
- `##` = section (e.g. `## 2. Refund & Compensation Policy`). Body of a clause = plain prose + bullet lists, ~60-200 words, self-contained (each chunk must make sense alone).
- Ids: POL (company), TONE, ORD (orders/tracking/delay), RET (returns/pickup/replacement), REF (refunds), CMP (compensation guardrails), CAN (cancellation), PAY (payments/wallet/EMI/paylater), ACC (account/login), FRD (fraud/security), ESC (escalation & human handoff), BOT (AI-specific rules: disclosure, privacy, what bot must never do), PRM (promise matrix: self-authorised / approval-needed / never).

## Money rules (backend enforces in code, doc states them)
- The bot NEVER grants compensation (no SuperCoins, vouchers, credits or cash). Any compensation request goes to a human agent, who weighs the cause and length of the delay. (Revised: the original ₹200 / 10% goodwill cap was removed as a loophole.)
- Delays: 1–6 days late → apology + status, no compensation; 7+ days → human (cancel + full refund or escalate); compensation asked → human.
- Bot can NEVER issue a cash refund itself. Any refund (any amount) → it explains policy + timelines and creates a handoff ticket to a human refund agent. Refunds above ₹10,000 item value or COD refunds or fraud flags → senior agent.
- Refund timelines: UPI/wallet 1–3 business days after pickup QC, cards/netbanking 5–7, COD via bank transfer 7–10 after bank details verified by an agent.
- Return windows: Mobile/Electronics 7 days (replacement only), LifeStyle 10 days, Books & General 7 days, Home/Furniture/Appliances 10 days (installation-related → technician visit), GiftCard non-returnable.
- Help levels by condition: L0 info (bot alone), L1 actions within guardrails (bot), L2 complex/multi-issue/angry/high-value > ₹25,000 (frontier LLM 2), L3 human (refund execution, legal threats, fraud, safety, harassment, customer asks for human, confidence < 0.8 after LLM 2).

## Backend HTTP API
POST /api/chat   body {"session_id": str, "message": str}
→ {
  "reply": str,
  "route": "llm1" | "llm2" | "human",
  "model_name": str,
  "intent": {"label": str, "category": str, "confidence": float, "complexity": "simple"|"complex", "signals": [str]},
  "confidence": float,            // final answer confidence 0..1 (gate = 0.8)
  "citations": [{"id": "REF-2.3", "title": str, "score": float}],
  "escalated": bool, "ticket_id": str|null,
  "compensation": {"amount": int, "type": str} | null,
  "memory": {"summarised": bool, "summary": str|null, "turns": int},
  "trace": [{"step": str, "detail": str, "ms": int}],
  "latency_ms": int
}
POST /api/reset  {"session_id"} → {"ok": true}
GET  /api/health → {"groq": bool, "frontier": bool, "frontier_model": str, "llm1_model": str, "mode": "live"|"offline"}
GET  /api/orders/sample → [{"order_id","product_category","item_price","status"}...] (5 demo orders for UI quick-chips)
