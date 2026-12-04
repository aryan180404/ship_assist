# Contract v2: demo scenarios, photos, path summary, demo conversation

Shared by the backend (orchestrator), the chat UI sub-agent and the demo-page sub-agent.

## Demo orders
`data/demo_orders.json` holds 10 made-up orders, ids **"1" to "10"**, Indian cities, each with a scenario.
Customers refer to them as "order 3", "order #3" or "#3".

`GET /api/orders/sample` → array of 10:
```json
{"order_id": "1", "item": "Bluetooth speaker", "title": "Left Mumbai, hasn't reached Pune",
 "description": "one sentence on what the bot does", "try": "sample customer message",
 "expect": "Order system", "status": "in_transit", "product_category": "Electronics",
 "item_price": 2499, "city": "Pune"}
```
(`scenario` = `title` and `lesson` = `description` are also included for older clients.)

## Chat request
`POST /api/chat`
```json
{"session_id": "…", "message": "…", "explore": false,
 "attachment": {"kind": "photo", "name": "crack.jpg"}}
```
`attachment` is optional. The UI never uploads image bytes: it shows the picked photo locally (object URL) and sends
only this flag. If the message text is empty and a photo is attached, the UI sends `"message": "Here is the photo."`.

## Chat response (additions)
- `route`: `"action"` (done by the order system, 0 tokens) | `"llm1"` (Fast LLM) | `"llm2"` (Frontier LLM)
  | `"fallback"` (verified facts + offer of help) | `"human"` (customer care).
- `model_name`: `"order system"` | `"safety filter"` | `"support agent"` | a model id (don't show raw ids in UI).
- **`path`**: two short plain-English lines (separated by `\n`) describing the optimised path, e.g.
  `"Answered by the order system from live tracking: no AI model needed.\nUsed 0 tokens instead of ~15,600 (100% saved)."`
- `tokens`: `{used, baseline, saved_pct, measured, frontier}` as before.
- `awaiting`: `"photo"` when the bot has asked the customer for a photo, else `null`. The UI may highlight the
  photo button when this is set.

## Demo conversation
`GET /api/demo-script` → `{"title": str, "messages": [{"text": str, "attachment": {"kind":"photo","name":str}|null}]}`
(about 10 customer messages; the page plays them in order in ONE fresh session and aggregates the responses).
