# Shopzilla Support Guidelines: One-Page Summary

Full policy: `data/guidelines.md` (78 clauses, v1.0, 2026-11-28). That file is the RAG corpus for Ship-Assist. Each `### [ID-x.y]` heading is one retrievable chunk, and the assistant cites these ids in its answers. The numbers below are also enforced in backend code. If you change one, change both.

## Key numbers

| Topic | Rule | Clause |
|---|---|---|
| Goodwill cap (bot self-authorised) | Lower of **₹200** or **10% of item price**, rounded down; SuperCoins or voucher only | CMP-6.1 |
| Frequency | **1** per order; **₹500** per customer per rolling 30 days | CMP-6.2 |
| Delay 1–2 days | Apology and ETA, no compensation | CMP-6.3 |
| Delay 3–6 days | Goodwill up to the cap | CMP-6.3 |
| Delay 7+ days | Offer cancel + full refund (refund done by a human) OR escalate | CMP-6.3 |
| Cash refunds | Bot **never** issues them. Every refund is a handoff to a human refund agent | REF-5.1 |
| Senior refund agent | Item over ₹10,000, COD refund, fraud flag | REF-5.5 |
| Refund timing | UPI or wallet 1–3 business days after pickup QC; card or net banking 5–7; COD 7–10 after an agent verifies bank details | REF-5.2 |
| Return windows | Mobile and Electronics 7 days (replacement only); LifeStyle 10; Books & General 7; Home, Furniture and Appliances 10 (technician visit if installation-related); GiftCard not returnable | RET-4.1 |
| Cancellation | Free before shipping; after shipping, refuse delivery or return | CAN-7.1, CAN-7.2 |
| Human approval above cap | Up to ₹1,000 per order with team-lead approval; more, or any cash, needs a CX manager | CMP-6.6, PRM-13.2 |
| Verification | Order ID + last 4 digits of the registered phone; 2 failed tries leads to a handoff | FRD-10.2 |
| Never ask for | OTP, CVV, full card number, PIN, passwords, bank account number in chat | FRD-10.1 |
| Confidence gate | Answer only at 0.8 or above; below that, LLM 1 goes to LLM 2, and LLM 2 goes to a human | BOT-12.2 |
| SLAs | Chat first reply instant; human pickup under 2 minutes, 9am–9pm IST; off-hours ticket reply within 12 hours; email within 24 hours | POL-1.3 |

## Help levels

| Level | Who | Typical cases | Triggers |
|---|---|---|---|
| L0 Information | Bot (LLM 1) | Status, policy, timelines, how-tos | Default |
| L1 Action | Bot (LLM 1) | Cancel before shipping, return or pickup booking, address change in the same pin code, goodwill within the cap | Verified customer and the action is within guardrails |
| L2 Complex | Frontier LLM 2 | Several issues at once, an angry customer, repeated failures | Value over ₹25,000, 3rd contact, LLM 1 confidence below 0.8 |
| L3 Human | Agent | Refund execution, legal, fraud, safety, harassment | Customer asks for a human, or confidence below 0.8 after LLM 2 |

## Promise matrix (PRM-13.1 to 13.4)
- **Bot may promise:** system-shown dates, policy timelines given as ranges, L1 actions, goodwill within the cap, tickets and handoffs.
- **Needs a human:** any refund, goodwill above the cap, out-of-window returns, overturning a QC rejection, security changes.
- **Never:** dates earlier than the system or policy shows, outcomes before verification, price matching, compensation in exchange for removing a review.

## AI-specific rules
The bot discloses that it is an AI (BOT-12.1). It cites the clause ids it used (BOT-12.3). It never invents order data, dates or ticket IDs (BOT-12.4). It minimises and masks personal data (BOT-12.5), refuses prompt injection (BOT-12.6), and hands off when no rule fits (BOT-12.9).

## Ownership
The Head of CX owns the guidelines. A full review happens every November, with ad-hoc updates when there is a new category, payment method or regulation, or a sub-category's volume grows by more than 50% (POL-14.1).
