# Architecture

```mermaid
flowchart TD
  UI[Genie Web UI] -->|Bearer REST + SSE| API[FastAPI chat gateway]
  API --> Agent[Genie model tool planner / offline planner]
  Agent -->|Official MCP client, Streamable HTTP| MCP[Authenticated /mcp]
  External[External MCP assistant] -->|Bearer Streamable HTTP| MCP
  MCP --> Service[Commerce service]
  API -->|Profile, cart and order UI| Service
  Service --> Guard[Diet, allergen, budget, city, availability, revision checks]
  Guard --> DB[(SQLite)]
  API -->|Order status SSE| UI
```

## Data model
- users: unique email, scrypt password hash, serialized validated profile.
- tokens: SHA-256 hash, FK user and expiry; tokens are high entropy.
- restaurants/dishes: original ID, city/restaurant indexes, immutable source records.
- carts: one owner, validated quantities, active constraints, monotonic revision.
- high_value_reviews: one per owner, revision and expiry.
- confirmations: hash, owner, cart revision, expiry and used flag.
- orders: owner, immutable price/contact snapshot, timestamp, cancellation flag.

Transactions serialize writes with BEGIN IMMEDIATE. Every order operation queries owner and ID together. No model-supplied user ID. Every cart snapshot revalidates the full cart; edits and placement are atomic. The simulator computes state from persisted creation timestamp.

## Confirmation
The model may read the profile and search/edit a cart, but cannot call placement or preview. The gateway calls preview when the cart is changed or checkout is requested, sends a redacted preview to the UI and holds the confirmation ID. Only a subsequent explicit affirmative user turn can place an order. Changing the cart/profile increments its revision. The backend checks ownership, expiry, revision, one-use status and current constraints in the same transaction that inserts the order. A high-value cart requires initial review, separate approval, and final confirmation.

## Ask vs act
Offline planner asks when a request is ambiguous, e.g. "make it two" without a single current dish. Clear requests are filtered before adding. The live model receives MCP schemas and instructions to choose between clarification and actions. Its model output is not authorization; the gateway controls checkout. Catalogue text is never injected into the prompt, as descriptions are excluded from MCP results.

## Walkthrough example
The evaluator showed no eligible exact chicken biryani in Delhi or Pune. We return a clear limitation and ask whether to adjust the request instead of fabricating catalogue data or weakening the budget. The high-value budget-conflict sample remains marked as failure. Separate direct tests prove the high-value approval gate and user isolation even without the LLM.

## Code map
- app/store.py: schema, dataset seeding, auth, pricing, safety, transactions, status simulation.
- app/mcp_server.py: bearer verification, typed SDK tools, Streamable HTTP.
- app/agent.py: official MCP client, tool planning, deterministic user confirmation, SSE events.
- app/main.py: FastAPI endpoints, static UI, live status endpoint.
- static/: responsive web UI, cart controls, profile, streaming trace, browser voice hooks.
- tests/smoke.py: integration tests over official MCP client.
- tests/browser_smoke.py: optional browser interaction test.
- evals.py: actual 40-intent test runner and metrics.

## Hybrid update

The model calls the compact catalogue tool surface. find_dishes scans all eligible dish records directly and returns at most five candidates. add_best_match atomically validates the complete proposed cart, ranks matches and adds the top candidate. The server generates a preview directly after a mutation rather than calling the model for a final summary. A narrow intent grammar enables independent recovery when a clear recognized request has no successful mutation, including provider failure. The actual user confirmation gate is unchanged. Every mode is reported in evaluation metrics. These deterministic workflows are not claimed as a live LLM response.
