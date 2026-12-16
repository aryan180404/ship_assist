# Ship-Assist — Shopzilla shipping support AI

Policy-grounded customer-support chat for a Flipkart-style marketplace, designed from the 85,907 support
tickets in the Kaggle dataset [eCommerce Customer Service Satisfaction](https://www.kaggle.com/datasets/ddosad/ecommerce-customer-service-satisfaction) (by Dhruv D; "Shopzilla" is the dataset's
pseudonym for the marketplace). Three LLMs behind an intent router and a 0.8 confidence gate.

> **Prototype / MVP built to demonstrate capability. Not a production system.** The orders are made up, and the raw
> CSV is not in this repo (`scripts/build_data.py` reads it from your Downloads folder).

## Which replies are live

The live site, https://shipassist-omega.vercel.app, currently runs in **offline mode**: no model key is set on Vercel,
so no LLM is called. Replies come from the order system (code), the guardrail rules and policy retrieval; routing,
guardrails and the confidence gate still run, and the header shows "Offline mode". The three LLM routes run when
`GROQ_API_KEY` is set, locally or on Vercel; the header then shows "Live". The `?mock=1` URL flag is a separate
developer option that shows canned replies with no backend at all.

| Piece | Where |
|---|---|
| Models | Fast LLM (GPT-OSS 20B) · Frontier LLM (GPT-OSS 120B) · Summary LLM (Qwen3.8 27B), all on one Groq key |
| Policy (RAG corpus, 78 clauses) | `data/guidelines.md` · summary `docs/guidelines-summary.md` |
| Backend (FastAPI) | `backend/` |
| Chat UI | `frontend/` → http://127.0.0.1:8000/ |
| How it works (route explorer, token savings, demo orders) | `frontend/architecture.html` → http://127.0.0.1:8000/architecture.html |
| Demo conversation (one order, one long thread, "How it worked" summary) | `frontend/demo.html` → http://127.0.0.1:8000/demo.html |
| Use cases (what it can handle, with tap-to-try examples) | `frontend/usecases.html` → http://127.0.0.1:8000/usecases.html |
| Architecture deck | `deck/` → http://127.0.0.1:8000/deck/ (also opens from the chat header) |
| Architecture notes | `docs/ARCHITECTURE.md`, `docs/architecture.svg` |
| Knowledge graph (graphify) | `graphify-out/` |

## Why it is cheap

Two things drive the cost of AI support: **bloated context**, where the whole policy and the full chat history are sent on every turn, and **top-tier models answering easy questions**. Ship-Assist tackles both:

- **3-tier routing.** Code handles cancellations, return and replacement pickups and refund status at 0 AI tokens. The Fast LLM answers simple questions. The Frontier LLM is reserved for complex or high-risk cases. Risk comes from complexity signals (anger, legal, fraud, safety, value over ₹25k, several intents, repeat contact, an unclear intent) plus a risk prior mined from customer-satisfaction scores in the 85,907 Kaggle tickets (`data/case_stats.json`).
- **Lean context.** Retrieval sends the top policy clauses instead of all 78. After 6 messages, older turns are folded into a summary. Together these cut **estimated tokens by about 88%** (about 1.8k vs 15.6k a message) on routine questions (an estimate: vs sending the full policy and history to a frontier model on every message; tokens estimated as characters / 4).
- **Confidence gate.** Below 0.8 confidence, the bot shares verified order facts and offers a handoff to a person.

## How it decides

- **Intent.** A TF-IDF + logistic regression classifier, blended with a MiniLM nearest-neighbour vote when MiniLM is
  installed, picks one of 59 sub-categories taken from the dataset (`backend/intent.py`, `backend/semantic_intent.py`).
  If it is under 0.8 sure, it backs off to the parent group, then asks the Summary LLM; if still unsure, the intent is
  `unclear`. The live site has no MiniLM, so it uses TF-IDF alone.
- **Route.** Code first: the guardrail engine (`backend/guardrails.py`) decides once per turn. Cancellations, pickups
  and refund status are done by the order system at 0 tokens. Compensation, fraud, legal, safety, COD bank details and
  "talk to a person" go to a person. Otherwise a simple question goes to the Fast LLM, and a complex, angry, multi-issue,
  high-value (over ₹25k), repeat-contact or unclear one goes to the Frontier LLM.
- **Confidence** (`backend/confidence.py`) = 0.35 × the model's self-rated confidence + 0.35 × groundedness + 0.2 ×
  retrieval score + 0.1 × intent confidence, minus penalties (0.1 if nothing is cited, 0.15 for a guardrail breach).
  Groundedness is half the share of citations that point to retrieved clauses, and half the share of sentences whose
  content words are at least 50% found in the retrieved policy, order and guardrail facts. Under 0.8, the bot shares the
  verified order facts and offers a person. The 0.8 threshold has not yet been tested against other values.
- **Policy retrieval** (`backend/rag.py`): keyword search (BM25) and embeddings (MiniLM; character n-gram TF-IDF on the
  live site) are merged by Reciprocal Rank Fusion, boosted toward the intent's group. The top 5 clauses are sent, plus
  any guardrail clauses that must be included, about 7 of the 78.

## Run (PowerShell, from this folder)

```powershell
pip install -r requirements.txt
```
```powershell
Copy-Item .env.example .env   # then paste your Groq key from https://console.groq.com/keys (the only key needed)
```
```powershell
python -m backend.app
```
Open http://127.0.0.1:8000. With no key it runs in **offline mode** (deterministic extractive answers,
same routing/guardrails) — the header shows which mode is active.

Rebuild mined data (needs the CSV): `python scripts/build_data.py`
Tests (offline, no keys): `python -m tests.run_tests`

## Pipeline (per message)
1. **PII redaction** (card, phone, OTP, Aadhaar, PAN, UPI, email) before anything reaches an LLM or the log
2. **Prompt-injection filter** → refusal citing BOT-12.6
3. **Order lookup tool** (`data/orders.json`, sampled from the dataset) → VERIFIED ORDER DATA block
4. **Intent**: TF-IDF+LogReg ⊕ MiniLM kNN blend over 59 dataset sub-categories → hierarchical group backoff
   → Summary LLM zero-shot fallback when < 0.8 → else `unclear` (→ Frontier LLM). Complexity signals: multi-intent, anger,
   legal, fraud, safety, human request, value > ₹25k, repeat contact, CSAT-mined risk prior
5. **Guardrail engine** (code, computed once per turn): no compensation from the bot (any request → a person);
   return windows; delay rules. **Routine requests are done by the order system and confirmed by code (0 tokens):**
   cancel an unshipped or 7+ day late order, book a return/replacement pickup, give refund status.
   A person only for compensation, COD refund bank details, overdue or repeat refunds, fraud/legal/safety, "talk to a human"
6. **Policy RAG**: BM25 + MiniLM → Reciprocal Rank Fusion → intent-group boost → must-include guardrail clauses
7. **Memory**: > 6 messages → Summary LLM folds older turns incrementally into a structured summary; last 2 kept verbatim
8. **Semantic answer cache** for generic questions (cos > 0.95, same intent, no order)
9. **Router**: simple → Fast LLM (Groq GPT-OSS 20B); complex/unclear/L2 → Frontier LLM (Groq `openai/gpt-oss-120b`, the largest model on Groq)
10. **Output validator** strips unauthorised ₹ amounts, refund promises, credential requests
11. **Confidence** = .35 self + .35 groundedness + .2 retrieval + .1 intent; **< 0.8** after both LLMs: verified order facts + "reply if you still need help" (a person joins only on reply). Before that, Fast LLM → Frontier LLM (draft + critique).

Measured (offline test suite, `python -m tests.run_tests`): 69/69 checks pass (incl. mocked live Groq path); intent accuracy at policy-group level on 20 hand-written paraphrases is 0.80 (TF-IDF only) → 0.90 (TF-IDF ⊕ MiniLM blend). The 0.90 needs MiniLM, which the slim Vercel build omits (see "Deploy on Vercel"); the live site therefore runs the 0.80 TF-IDF path. With only 20 paraphrases these figures are indicative, not a benchmark.

Token-saving figures (e.g. the "~88% fewer tokens" in the deck and the per-reply "saved" line) are **estimates**: tokens are approximated as characters / 4 (`backend/llm.py`), compared with a naive baseline that sends the whole policy document plus the full un-summarised history to the frontier model on every message (`backend/pipeline.py`). They are not billed token counts.
All three LLMs run on Groq with one `GROQ_API_KEY`; live calls are implemented but need your key to exercise.

Built by Aryan Agarwal — https://aryanagarwalsportfolio.vercel.app/

## Tracking with graphify
`graphify-out/` holds a knowledge graph of the code + policy (383 nodes, 740 edges; open `graphify-out/graph.html`).
Keep it current after changes (no LLM needed):
```powershell
python -m graphify update .
```
Useful queries: `python -m graphify god-nodes`, `python -m graphify explain "decide()"`,
`python -m graphify affected "decide()"` (what breaks if the rules engine changes).
Live re-indexing while you code: `python -m graphify watch .`

## Deploy on Vercel
The repo is set up for Vercel's FastAPI zero-config:
- **Entrypoint:** root `app.py` re-exports `backend.app:app`.
- **Dependencies:** `requirements.txt` is the slim runtime set (no PyTorch). Retrieval and intent use the built-in character-n-gram TF-IDF fallback instead of MiniLM; `requirements-dev.txt` is the full local install. **Consequence:** the live Vercel build runs the TF-IDF intent path (0.80 on the hand-written paraphrase check), not the MiniLM blend (0.90) quoted for local runs.
- **Upload:** `.vercelignore` drops tests, docs, the graph and the scripts.
- **Python:** `.python-version` pins 3.14 (the version the tests ran on).
- **Cache:** written to `/tmp` when the code directory is read-only.

Steps:
1. Import `aryan180404/ship_assist` in Vercel (framework preset: FastAPI; no build command needed).
2. Add an environment variable `GROQ_API_KEY` (Project → Settings → Environment Variables), then redeploy.
3. Open `/` for the chat, `/architecture.html` for the route explorer, `/deck/` for the slides.

Limits to know:
- **Conversation memory lives in the function instance.** When Vercel starts a new instance, a chat loses its earlier turns. That's fine for a demo; production would move sessions into a store such as Redis or Postgres.
- **First request after a cold start takes ~9 s** while the policy index and intent classifier are built.
- **Retrieval without embeddings** put the right clause first in 8/10 test questions and in the top 3 in 9/10; the 0.8 gate hands off when it misses.

## Demo orders 1–10
Ten made-up orders (`data/demo_orders.json`) across Indian cities, each a different kind of help the order
system handles itself at 0 tokens (`backend/scenarios.py`):

| # | Scenario | What the bot does |
|---|---|---|
| 1 | Left Mumbai, no scan before Pune | shares last scan, asks the courier team to chase the delivery partner (FU- id) |
| 2 | Phone arrived damaged | asks for a photo, then books a free replacement (RP- id) |
| 3 | Out for delivery today | delivery partner's name and time window, COD amount |
| 4 | Wrong size delivered | asks for a photo of the label, then books an exchange (EX- id) |
| 5 | Not shipped yet | changes the delivery address (or cancels) |
| 6 | 8 days late | apologises, offers cancel with full refund or "chase it" |
| 7 | Refund in progress | exact date the money should arrive |
| 8 | Missed delivery attempt | reschedules for the day you name (RS- id) |
| 9 | Return pickup booked | moves the pickup to another day |
| 10 | One box missing | asks for a photo of the package, opens a warehouse check (MI- id) |

Photos are shown in the chat but never uploaded; the backend only receives `attachment: {kind: "photo"}`.
Every reply carries a two-line `path` explaining the route it took and the tokens it saved.
