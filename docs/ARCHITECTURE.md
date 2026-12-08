# Ship-Assist architecture

![architecture](architecture.svg)

## Request lifecycle (`backend/pipeline.py`)

| # | Step | Module | Notes |
|---|---|---|---|
| 1 | PII redaction | `guardrails.redact_pii` | card, phone, OTP, Aadhaar, PAN, UPI, email masked before any LLM or log; order UUIDs and ₹ amounts preserved |
| 2 | Prompt-injection filter | `guardrails.detect_injection` | refusal citing BOT-12.6, no model call |
| 3 | Order lookup tool | `orders.py` | UUID or ≥8-hex prefix → `data/orders.json`; sticky per session; injected as VERIFIED ORDER DATA (logged-in session ⇒ verified per FRD-10.2) |
| 4 | Intent | `intent.py` + `semantic_intent.py` | TF-IDF+LogReg ⊕ MiniLM kNN (50/50) over 59 dataset sub-categories → if < 0.8, hierarchical backoff to policy group when sibling mass ≥ 0.8 → else Summary LLM zero-shot → else `unclear` |
| 5 | Complexity signals | `intent.complexity` | multi-intent, anger, legal, fraud, safety, harassment, human request, sensitive data, value > ₹25k, repeat contact, CSAT-mined risk prior, long message |
| 6 | Guardrail engine + order system | `guardrails.decide`, `orders.apply_action` | runs **once per turn**; does routine actions itself (cancel unshipped / 7+ day late orders, book return or replacement pickups, refund status), confirmed by code with 0 tokens; never grants compensation; a person for compensation, COD/overdue/repeat refunds, fraud, legal, safety |
| 7 | Policy RAG | `rag.py` | clause chunks from `guidelines.md`; BM25 + MiniLM → RRF(k=60) → ×1.25 intent-group boost → pinned guardrail clauses; fixed-scale relevance (calibrated cosine + saturating BM25) |
| 8 | Memory | `memory.py` | > 6 messages: Summary LLM folds aged-out turns into a structured summary incrementally; model sees summary + last 2 messages |
| 9 | Semantic cache | `pipeline._CACHE` | generic questions only (no order), same intent, cos > 0.95 |
| 10 | Router | `pipeline.handle` | hard L3 → templated human handoff; simple → Fast LLM; complex/unclear → Frontier LLM |
| 11 | Output validator | `guardrails.validate_output` | drops sentences with unapproved ₹ amounts, refund promises, credential requests |
| 12 | Confidence gate | `confidence.py` | .35 self + .35 groundedness + .2 retrieval + .1 intent − penalties; Fast LLM < 0.8 → Frontier LLM with draft + critique → < 0.8 → human ticket `SZ-######` |

## Models (`backend/config.py`, `.env`)
- **Fast LLM** Groq `openai/gpt-oss-20b` (reasoning_effort low): initial/simple queries, JSON mode.
- **Frontier LLM** frontier-size: Groq `openai/gpt-oss-120b` (same `GROQ_API_KEY`; set `FRONTIER_MODEL` to change).
- **Summary LLM** Groq `qwen/qwen3.8-27b`: summariser + zero-shot intent fallback (chosen live: gpt-oss-20b returned empty summaries when reasoning ate the token budget).
- Frontier LLM runs with reasoning_effort medium and a 3,000-token budget; 429 rate limits get one short retry.
- **Offline mode** (no key): deterministic extractive responder, same routing and gates.

## Data mined from the 85,907-row dataset (`scripts/build_data.py`)
- `case_stats.json`: per category / sub-category volume, avg CSAT, % CSAT ≤ 2, median response minutes, risk.
- `orders.json`: 300 orders re-dated around 2026-11-28 with statuses; demo orders cover each guardrail branch.
- `intent_train.json`: utterances synthesised from the dataset's sub-category taxonomy (templates × slots, Hinglish, typos).

## Measured (offline, `python -m tests.run_tests`)
- 69/69 checks pass (guardrail math, PII, injection, routing, anger→Frontier LLM, memory window, mocked live Groq path, Groq-only endpoint check).
- Intent on hand-written paraphrases (group level): TF-IDF 0.80 → blend 0.90 (20 paraphrases; the blend needs MiniLM, which the slim Vercel build omits, so the live site runs the 0.80 path). Template-derived held-out accuracy (0.98–1.0) is optimistic.
- Live LLM paths are implemented but untested until API keys are provided.
