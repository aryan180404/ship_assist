# Graph Report - shipping-support-ai  (2026-12-03)

## Corpus Check
- 29 files · ~84,418 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 4 file(s) not represented in the graph (top: .css 2, .example 1, (none) 1)

## Summary
- 407 nodes · 806 edges · 28 communities (27 shown, 1 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 26 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- llm.py
- rag.py
- intent.py
- build_data.py
- app.js
- pipeline.py
- run_tests.py
- app.py
- Ship-Assist architecture
- 12. AI Assistant Rules
- 3. Orders, Tracking and Delivery
- 4. Returns, Pickup and Replacement
- 11. Escalation and Human Handoff
- 8. Payments, Wallet, Rewards and Offers
- 6. Compensation Guardrails
- Shopzilla Support Guidelines: One-Page Summary
- Shopzilla Customer Support Guidelines (Ship-Assist edition)
- 5. Refunds
- 9. Account, App and Membership
- Shopzilla Ship-Assist — shared build contract (all sub-agents follow this)
- 10. Fraud, Security and Identity
- guardrails.py
- arch.js
- 2. Tone and Common Language
- 7. Cancellation
- 13. Promise Matrix
- Ship-Assist — Shopzilla shipping support AI

## God Nodes (most connected - your core abstractions)
1. `handle()` - 37 edges
2. `decide()` - 19 edges
3. `Shopzilla Customer Support Guidelines (Ship-Assist edition)` - 16 edges
4. `GuardrailDecision` - 12 edges
5. `compute_compensation()` - 12 edges
6. `CompensationLedger` - 11 edges
7. `get_index()` - 11 edges
8. `generate()` - 10 edges
9. `generate()` - 10 edges
10. `compensation_cap()` - 10 edges

## Surprising Connections (you probably didn't know these)
- `Request lifecycle (`backend/pipeline.py`)` --references--> `decide()`  [INFERRED]
  docs/ARCHITECTURE.md → backend/guardrails.py
- `Request lifecycle (`backend/pipeline.py`)` --references--> `redact_pii()`  [INFERRED]
  docs/ARCHITECTURE.md → backend/guardrails.py
- `Request lifecycle (`backend/pipeline.py`)` --references--> `handle()`  [INFERRED]
  docs/ARCHITECTURE.md → backend/pipeline.py
- `Request lifecycle (`backend/pipeline.py`)` --references--> `complexity()`  [INFERRED]
  docs/ARCHITECTURE.md → backend/intent.py
- `Request lifecycle (`backend/pipeline.py`)` --references--> `detect_injection()`  [INFERRED]
  docs/ARCHITECTURE.md → backend/guardrails.py

## Import Cycles
- None detected.

## Communities (28 total, 1 thin omitted)

### Community 0 - "llm.py"
Cohesion: 0.15
Nodes (10): call_model(), extract_json(), groq_chat(), LLMError, parse_draft(), _post(), record_usage(), maybe_summarise() (+2 more)

### Community 1 - "rag.py"
Cohesion: 0.09
Nodes (12): Score, score(), BM25, Chunk, Embedder, get_index(), load_chunks(), PolicyIndex (+4 more)

### Community 2 - "intent.py"
Cohesion: 0.19
Nodes (4): build_pipeline(), IntentClassifier, load_training(), _norm()

### Community 3 - "build_data.py"
Cohesion: 0.14
Nodes (14): _fill(), generate(), _typo(), _d(), IntentDef, label_for(), build_case_stats(), build_orders() (+6 more)

### Community 4 - "app.js"
Cohesion: 0.15
Nodes (21): addBot(), addError(), addUser(), autosize(), escapeHtml(), h(), icon(), inline() (+13 more)

### Community 5 - "pipeline.py"
Cohesion: 0.08
Nodes (31): detect_injection(), extract_amounts(), GuardrailDecision, validate_output(), apply_llm_label(), classify(), complexity(), IntentResult (+23 more)

### Community 6 - "run_tests.py"
Cohesion: 0.16
Nodes (14): compensation_cap(), redact_pii(), get_classifier(), context_messages(), get_session(), check(), main(), test_angry_routing() (+6 more)

### Community 7 - "app.py"
Cohesion: 0.09
Nodes (12): chat(), ChatIn, deck_redirect(), health(), lifespan(), orders_sample(), reset(), ResetIn (+4 more)

### Community 8 - "Ship-Assist architecture"
Cohesion: 0.40
Nodes (4): Data mined from the 85,907-row dataset (`scripts/build_data.py`), Measured (offline, `python -m tests.run_tests`), Models (`backend/config.py`, `.env`), Ship-Assist architecture

### Community 9 - "12. AI Assistant Rules"
Cohesion: 0.20
Nodes (10): 12. AI Assistant Rules, [BOT-12.1] Disclosing that the assistant is an AI, [BOT-12.2] Confidence gate: answer only at 0.8 or above, [BOT-12.3] Citing policy clauses, [BOT-12.4] Never invent order data, dates or promises, [BOT-12.5] Privacy and PII minimisation, [BOT-12.6] Refusing prompt injection and policy overrides, [BOT-12.7] Product information and general enquiries (+2 more)

### Community 10 - "3. Orders, Tracking and Delivery"
Cohesion: 0.20
Nodes (10): 3. Orders, Tracking and Delivery, [ORD-3.1] Order status enquiry, [ORD-3.2] Unable to track, [ORD-3.3] Delayed delivery: how delay is measured and handled, [ORD-3.4] Priority delivery, [ORD-3.5] Customer-requested modifications (address or phone change), [ORD-3.6] Missing item or wrong item delivered, [ORD-3.7] Damaged or defective product on delivery (+2 more)

### Community 11 - "4. Returns, Pickup and Replacement"
Cohesion: 0.22
Nodes (9): 4. Returns, Pickup and Replacement, [RET-4.1] Return windows by product category, [RET-4.2] Raising a return request, [RET-4.3] Reverse pickup enquiry, [RET-4.4] Exchange and replacement, [RET-4.5] Home, Furniture and Home Appliances returns, [RET-4.6] GiftCards, e-Gift vouchers and Affiliate products, [RET-4.7] Pickup quality check and rejected returns (+1 more)

### Community 12 - "11. Escalation and Human Handoff"
Cohesion: 0.25
Nodes (8): 11. Escalation and Human Handoff, [ESC-11.1] Help levels L0 to L3, [ESC-11.2] Mandatory L3 triggers (human agent), [ESC-11.3] L2 triggers (frontier model), [ESC-11.4] How a handoff works, [ESC-11.5] When a customer asks for a human or a manager, [ESC-11.6] Off-hours and overflow handoffs, [ESC-11.7] Complaints about staff or delivery agents (unprofessional behaviour)

### Community 13 - "8. Payments, Wallet, Rewards and Offers"
Cohesion: 0.25
Nodes (8): 8. Payments, Wallet, Rewards and Offers, [PAY-8.1] Online payment issues: money debited but order failed, and pending payments, [PAY-8.2] Card payments and EMI, [PAY-8.3] Shopzilla PayLater, [PAY-8.4] Shopzilla wallet, [PAY-8.5] Shopzilla Rewards (SuperCoins), [PAY-8.6] Instant discounts, cashback and coupons, [PAY-8.7] Affiliate offers and e-Gift vouchers

### Community 14 - "6. Compensation Guardrails"
Cohesion: 0.29
Nodes (7): 6. Compensation Guardrails, [CMP-6.1] What the assistant can give: the goodwill cap, [CMP-6.2] Frequency limits and eligibility, [CMP-6.3] Delay compensation schedule, [CMP-6.4] Compensation worked examples, [CMP-6.5] What compensation is never used for, [CMP-6.6] Requests above the cap

### Community 15 - "Shopzilla Support Guidelines: One-Page Summary"
Cohesion: 0.29
Nodes (6): AI-specific rules, Help levels, Key numbers, Ownership, Promise matrix (PRM-13.1 to 13.4), Shopzilla Support Guidelines: One-Page Summary

### Community 16 - "Shopzilla Customer Support Guidelines (Ship-Assist edition)"
Cohesion: 0.18
Nodes (10): 0. How the assistant uses this document, 14. Governance, 1. Company Overview, Values and Service Levels, [POL-0.1] How Ship-Assist uses this document, [POL-14.1] Ownership, annual review and scaling, [POL-1.1] About Shopzilla and Ship-Assist, [POL-1.2] Customer service values, [POL-1.3] Support channels, hours and response-time targets (+2 more)

### Community 17 - "5. Refunds"
Cohesion: 0.33
Nodes (6): 5. Refunds, [REF-5.1] The assistant never issues refunds itself, [REF-5.2] Refund timelines by payment method, [REF-5.3] Refund enquiry and refund-related issues, [REF-5.4] Cash-on-Delivery (COD) refund details, [REF-5.5] Refunds routed to a senior agent

### Community 18 - "9. Account, App and Membership"
Cohesion: 0.33
Nodes (6): 9. Account, App and Membership, [ACC-9.1] Unable to log in and sign-up issues, [ACC-9.2] Account updation, [ACC-9.3] Shopzilla Premium membership, [ACC-9.4] App issues and technical problems, [ACC-9.5] Seller onboarding and call back requests

### Community 19 - "Shopzilla Ship-Assist — shared build contract (all sub-agents follow this)"
Cohesion: 0.33
Nodes (5): Backend HTTP API, Compensation guardrails (hard numbers — backend enforces in code, doc states them), Folder layout (project root = shipping-support-ai/), guidelines.md format (RAG chunking depends on this), Shopzilla Ship-Assist — shared build contract (all sub-agents follow this)

### Community 20 - "10. Fraud, Security and Identity"
Cohesion: 0.40
Nodes (5): 10. Fraud, Security and Identity, [FRD-10.1] Information that must never be requested, [FRD-10.2] Verifying the customer before sharing order details, [FRD-10.3] Suspected fraud and fraud-flagged accounts, [FRD-10.4] Phishing, impersonation and scam reports

### Community 21 - "guardrails.py"
Cohesion: 0.09
Nodes (14): CompensationLedger, CompResult, compute_compensation(), days_late(), decide(), _Grant, return_window_check(), ReturnCheck (+6 more)

### Community 22 - "arch.js"
Cohesion: 0.58
Nodes (8): api(), drawStages(), init(), refreshStats(), run(), select(), setSamples(), tokenBlock()

### Community 23 - "2. Tone and Common Language"
Cohesion: 0.40
Nodes (5): 2. Tone and Common Language, [TONE-2.1] Voice and tone, [TONE-2.2] Standard phrase bank, [TONE-2.3] Approved and disallowed language, [TONE-2.4] Handling angry or upset customers

### Community 24 - "7. Cancellation"
Cohesion: 0.40
Nodes (5): 7. Cancellation, [CAN-7.1] Cancelling before the order ships, [CAN-7.2] Cancelling after the order has shipped, [CAN-7.3] "Not needed": change-of-mind cancellations, [CAN-7.4] Seller-cancelled orders

### Community 25 - "13. Promise Matrix"
Cohesion: 0.40
Nodes (5): 13. Promise Matrix, [PRM-13.1] Promises the assistant may make on its own, [PRM-13.2] Promises that need human approval, [PRM-13.3] Promises nobody may make, [PRM-13.4] Stating limits honestly up front

### Community 26 - "Ship-Assist — Shopzilla shipping support AI"
Cohesion: 0.40
Nodes (4): Pipeline (per message), Run (PowerShell, from this folder), Ship-Assist — Shopzilla shipping support AI, Tracking with graphify

## Knowledge Gaps
- **1 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Shopzilla Customer Support Guidelines (Ship-Assist edition)` connect `Shopzilla Customer Support Guidelines (Ship-Assist edition)` to `12. AI Assistant Rules`, `3. Orders, Tracking and Delivery`, `4. Returns, Pickup and Replacement`, `11. Escalation and Human Handoff`, `8. Payments, Wallet, Rewards and Offers`, `6. Compensation Guardrails`, `5. Refunds`, `9. Account, App and Membership`, `10. Fraud, Security and Identity`, `2. Tone and Common Language`, `7. Cancellation`, `13. Promise Matrix`?**
  _High betweenness centrality (0.050) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `handle()` (e.g. with `.add()` and `Request lifecycle (`backend/pipeline.py`)`) actually correct?**
  _`handle()` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Should `llm.py` be split into smaller, more focused modules?**
  _Cohesion score 0.14666666666666667 - nodes in this community are weakly interconnected._
- **Why does `handle()` connect `pipeline.py` to `llm.py`, `rag.py`, `run_tests.py`, `app.py`, `guardrails.py`?**
  _High betweenness centrality (0.041) - this node is a cross-community bridge._
- **Are the 3 inferred relationships involving `decide()` (e.g. with `.record()` and `.refund_count()`) actually correct?**
  _`decide()` has 3 INFERRED edges - model-reasoned connections that need verification._
- **Should `rag.py` be split into smaller, more focused modules?**
  _Cohesion score 0.09388335704125178 - nodes in this community are weakly interconnected._
- **Why does `decide()` connect `guardrails.py` to `pipeline.py`, `run_tests.py`?**
  _High betweenness centrality (0.028) - this node is a cross-community bridge._