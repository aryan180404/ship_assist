# Graph Report - shipping-support-ai  (2026-12-04)

## Corpus Check
- 33 files · ~90,490 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 7 file(s) not represented in the graph (top: (none) 3, .css 3, .example 1)

## Summary
- 475 nodes · 935 edges · 31 communities (29 shown, 2 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 32 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `83867467`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- demo.js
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
- 6. Compensation
- Shopzilla Support Guidelines: One-Page Summary
- Shopzilla Customer Support Guidelines (Ship-Assist edition)
- 5. Refunds
- 9. Account, App and Membership
- Shopzilla Ship-Assist — shared build contract (all sub-agents follow this)
- 10. Fraud, Security and Identity
- orders.py
- arch.js
- 1. Company Overview, Values and Service Levels
- 7. Cancellation
- 2. Tone and Common Language
- Ship-Assist — Shopzilla shipping support AI
- Contract v2: demo scenarios, photos, path summary, demo conversation
- 13. Promise Matrix

## God Nodes (most connected - your core abstractions)
1. `handle()` - 44 edges
2. `decide()` - 18 edges
3. `Shopzilla Customer Support Guidelines (Ship-Assist edition)` - 16 edges
4. `get_index()` - 14 edges
5. `GuardrailDecision` - 13 edges
6. `CompensationLedger` - 10 edges
7. `validate_output()` - 10 edges
8. `generate()` - 10 edges
9. `generate()` - 10 edges
10. `3. Orders, Tracking and Delivery` - 10 edges

## Surprising Connections (you probably didn't know these)
- `Request lifecycle (`backend/pipeline.py`)` --references--> `apply_action()`  [INFERRED]
  docs/ARCHITECTURE.md → backend/orders.py
- `Request lifecycle (`backend/pipeline.py`)` --references--> `redact_pii()`  [INFERRED]
  docs/ARCHITECTURE.md → backend/guardrails.py
- `Request lifecycle (`backend/pipeline.py`)` --references--> `detect_injection()`  [INFERRED]
  docs/ARCHITECTURE.md → backend/guardrails.py
- `Request lifecycle (`backend/pipeline.py`)` --references--> `decide()`  [INFERRED]
  docs/ARCHITECTURE.md → backend/guardrails.py
- `Request lifecycle (`backend/pipeline.py`)` --references--> `validate_output()`  [INFERRED]
  docs/ARCHITECTURE.md → backend/guardrails.py

## Import Cycles
- None detected.

## Communities (31 total, 2 thin omitted)

### Community 0 - "demo.js"
Cohesion: 0.22
Nodes (16): ApiError, clearError(), el(), escapeHtml(), inline(), jumpTo(), renderBot(), renderError() (+8 more)

### Community 1 - "rag.py"
Cohesion: 0.15
Nodes (7): Score, score(), _check(), BM25, Embedder, PolicyIndex, tokenize()

### Community 2 - "intent.py"
Cohesion: 0.06
Nodes (16): _f(), Settings, _writable_cache(), apply_llm_label(), build_pipeline(), IntentClassifier, IntentResult, load_training() (+8 more)

### Community 3 - "build_data.py"
Cohesion: 0.12
Nodes (14): _fill(), generate(), _typo(), _d(), IntentDef, label_for(), build_case_stats(), build_orders() (+6 more)

### Community 4 - "app.js"
Cohesion: 0.13
Nodes (25): addBot(), addError(), addUser(), autosize(), clearPhoto(), closeDemo(), escapeHtml(), h() (+17 more)

### Community 5 - "pipeline.py"
Cohesion: 0.07
Nodes (29): call_model(), Draft, est_tokens(), extract_json(), groq_chat(), LLMError, parse_draft(), _post() (+21 more)

### Community 6 - "run_tests.py"
Cohesion: 0.07
Nodes (30): compensation_cap(), CompensationLedger, decide(), detect_injection(), extract_amounts(), _Grant, GuardrailDecision, redact_pii() (+22 more)

### Community 7 - "app.py"
Cohesion: 0.12
Nodes (11): chat(), ChatIn, deck_redirect(), demo_script(), health(), lifespan(), orders_sample(), reset() (+3 more)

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

### Community 14 - "6. Compensation"
Cohesion: 0.29
Nodes (7): 6. Compensation, [CMP-6.1] The assistant never grants compensation, [CMP-6.2] How a human agent decides compensation, [CMP-6.3] Delays: what the assistant does, [CMP-6.4] Words to use when compensation comes up, [CMP-6.5] What compensation is never used for, [CMP-6.6] Repeated or escalating requests

### Community 15 - "Shopzilla Support Guidelines: One-Page Summary"
Cohesion: 0.29
Nodes (6): AI-specific rules, Help levels, Key numbers, Ownership, Promise matrix (PRM-13.1 to 13.4), Shopzilla Support Guidelines: One-Page Summary

### Community 16 - "Shopzilla Customer Support Guidelines (Ship-Assist edition)"
Cohesion: 0.33
Nodes (5): 0. How the assistant uses this document, 14. Governance, [POL-0.1] How Ship-Assist uses this document, [POL-14.1] Ownership, annual review and scaling, Shopzilla Customer Support Guidelines (Ship-Assist edition)

### Community 17 - "5. Refunds"
Cohesion: 0.33
Nodes (6): 5. Refunds, [REF-5.1] How refunds happen: the system, not the assistant, [REF-5.2] Refund timelines by payment method, [REF-5.3] Refund enquiry and refund-related issues, [REF-5.4] Cash-on-Delivery (COD) refund details, [REF-5.5] Refunds routed to a senior agent

### Community 18 - "9. Account, App and Membership"
Cohesion: 0.33
Nodes (6): 9. Account, App and Membership, [ACC-9.1] Unable to log in and sign-up issues, [ACC-9.2] Account updation, [ACC-9.3] Shopzilla Premium membership, [ACC-9.4] App issues and technical problems, [ACC-9.5] Seller onboarding and call back requests

### Community 19 - "Shopzilla Ship-Assist — shared build contract (all sub-agents follow this)"
Cohesion: 0.33
Nodes (5): Backend HTTP API, Folder layout (project root = shipping-support-ai/), guidelines.md format (RAG chunking depends on this), Money rules (backend enforces in code, doc states them), Shopzilla Ship-Assist — shared build contract (all sub-agents follow this)

### Community 20 - "10. Fraud, Security and Identity"
Cohesion: 0.40
Nodes (5): 10. Fraud, Security and Identity, [FRD-10.1] Information that must never be requested, [FRD-10.2] Verifying the customer before sharing order details, [FRD-10.3] Suspected fraud and fraud-flagged accounts, [FRD-10.4] Phishing, impersonation and scam reports

### Community 21 - "orders.py"
Cohesion: 0.10
Nodes (18): days_late(), return_window_check(), ReturnCheck, apply_action(), describe(), find_order(), mentions_order_id(), order_block() (+10 more)

### Community 22 - "arch.js"
Cohesion: 0.41
Nodes (11): api(), drawStages(), init(), plainDetail(), refreshStats(), run(), select(), setSamples() (+3 more)

### Community 23 - "1. Company Overview, Values and Service Levels"
Cohesion: 0.40
Nodes (5): 1. Company Overview, Values and Service Levels, [POL-1.1] About Shopzilla and Ship-Assist, [POL-1.2] Customer service values, [POL-1.3] Support channels, hours and response-time targets, [POL-1.4] Equal treatment, exceptions and judgment

### Community 24 - "7. Cancellation"
Cohesion: 0.40
Nodes (5): 7. Cancellation, [CAN-7.1] Cancelling before the order ships, [CAN-7.2] Cancelling after the order has shipped, [CAN-7.3] "Not needed": change-of-mind cancellations, [CAN-7.4] Seller-cancelled orders

### Community 25 - "2. Tone and Common Language"
Cohesion: 0.40
Nodes (5): 2. Tone and Common Language, [TONE-2.1] Voice and tone, [TONE-2.2] Standard phrase bank, [TONE-2.3] Approved and disallowed language, [TONE-2.4] Handling angry or upset customers

### Community 26 - "Ship-Assist — Shopzilla shipping support AI"
Cohesion: 0.29
Nodes (6): Demo orders 1–10, Deploy on Vercel, Pipeline (per message), Run (PowerShell, from this folder), Ship-Assist — Shopzilla shipping support AI, Tracking with graphify

### Community 28 - "Contract v2: demo scenarios, photos, path summary, demo conversation"
Cohesion: 0.33
Nodes (5): Chat request, Chat response (additions), Contract v2: demo scenarios, photos, path summary, demo conversation, Demo conversation, Demo orders

### Community 29 - "13. Promise Matrix"
Cohesion: 0.40
Nodes (5): 13. Promise Matrix, [PRM-13.1] Promises the assistant may make on its own, [PRM-13.2] Promises that need human approval, [PRM-13.3] Promises nobody may make, [PRM-13.4] Stating limits honestly up front

## Knowledge Gaps
- **2 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `handle()` connect `run_tests.py` to `rag.py`, `intent.py`, `pipeline.py`, `app.py`, `orders.py`?**
  _High betweenness centrality (0.044) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `handle()` (e.g. with `.add()` and `Request lifecycle (`backend/pipeline.py`)`) actually correct?**
  _`handle()` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Should `intent.py` be split into smaller, more focused modules?**
  _Cohesion score 0.06448979591836734 - nodes in this community are weakly interconnected._
- **Why does `Shopzilla Customer Support Guidelines (Ship-Assist edition)` connect `Shopzilla Customer Support Guidelines (Ship-Assist edition)` to `12. AI Assistant Rules`, `3. Orders, Tracking and Delivery`, `4. Returns, Pickup and Replacement`, `11. Escalation and Human Handoff`, `8. Payments, Wallet, Rewards and Offers`, `6. Compensation`, `5. Refunds`, `9. Account, App and Membership`, `10. Fraud, Security and Identity`, `1. Company Overview, Values and Service Levels`, `7. Cancellation`, `2. Tone and Common Language`, `13. Promise Matrix`?**
  _High betweenness centrality (0.036) - this node is a cross-community bridge._
- **Are the 3 inferred relationships involving `decide()` (e.g. with `.record_refund_ticket()` and `.refund_count()`) actually correct?**
  _`decide()` has 3 INFERRED edges - model-reasoned connections that need verification._
- **Should `build_data.py` be split into smaller, more focused modules?**
  _Cohesion score 0.12473118279569892 - nodes in this community are weakly interconnected._
- **Why does `decide()` connect `run_tests.py` to `pipeline.py`, `orders.py`?**
  _High betweenness centrality (0.028) - this node is a cross-community bridge._