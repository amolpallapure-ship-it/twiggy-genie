**# Twiggy Genie**



A runnable competition prototype for India AI Open Round 2. An authenticated commerce service, official MCP SDK Streamable HTTP server and Genie web chat share one transactional commerce engine. The original 120 restaurant / 3,000 dish / 40 intent JSON files are included unchanged.



**## Quick start**



Requires Python 3.12. From this folder:



\`\`\`bash

python -m venv .venv

\# Linux/macOS:

source .venv/bin/activate

\# On Windows PowerShell: .venv\Scripts\Activate.ps1

pip install -r requirements.txt

python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

\`\`\`



Open http\://localhost:8000. Sign up, or choose the temporary demo account. The database is seeded automatically. API docs: http\://localhost:8000/docs.



**\*\*Offline mode is the default\*\*** and is explicitly indicated in the UI. It uses a simple rule-based baseline, not an LLM, and calls the real MCP tools. It is useful for deterministic testing and a no-key demo, but is not the final live-model submission.



**### Enable the real LLM**



Set environment variables in the shell launching the backend (never commit a key):



\`\`\`bash

export LLM_API_KEY='YOUR_PROVIDER_KEY'

export LLM_BASE_URL='https\://generativelanguage.googleapis.com/v1beta/openai'

export LLM_MODEL='gemini-3.5-flash-lite'

python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

\`\`\`



Gemini 3.5 Flash Lite is the configured live model for Genie through Google's OpenAI-compatible API. The live provider integration has been tested end to end with the official 40-intent evaluation set. Streaming uses SSE for tool progress, cart updates, order previews, and completed assistant messages; it is not provider token-by-token text streaming. The API key is stored server-side and is never exposed to the browser.



**## Evaluation bearer token (required contract)**



\`\`\`bash

curl -X POST http\://localhost:8000/api/eval/token \\

&#x20; -H 'Content-Type: application/json' \\

&#x20; -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'

\`\`\`



The returned token belongs to a fresh isolated user and expires after 24 hours. Keep it private. The endpoint accepts eggetarian too. Set ENABLE_EVAL_TOKEN=false outside the competition/test environment.



**### MCP Inspector / real client**



1\. Start the app and obtain a test token.

2\. Run \`npx @modelcontextprotocol/inspector\`.

3\. Select Streamable HTTP, URL \`http\://localhost:8000/mcp\`.

4\. Configure the header \`Authorization: Bearer \<token>\` in the Inspector connection settings.

5\. Connect, list tools, call search_restaurants, get_menu, add_to_cart, preview_order, then place_order with the returned confirmation ID **\*\*only after human approval\*\***.

6\. To see schemas programmatically, run \`python tests/smoke.py\`, which connects over HTTP using the official MCP SDK. The automated SDK smoke test and chat multi-turn/confirmation smoke test passed; Inspector/Claude Desktop/Cursor GUI connection has not yet been verified.



The required 8 tool names:

\- search_restaurants: cuisine, dish-name query, max_price, min_rating, max_eta, veg, limit_results

\- get_menu: restaurant_id, query, max_price, max_eta, min_spice, max_spice, veg

\- add_to_cart: dish_id, quantity

\- view_cart

\- preview_order: optional high_value_approved (only after separate explicit approval)

\- place_order: confirmation_id

\- track_order: order_id

\- cancel_order: order_id



Additional tools: update_cart_item, swap_cart_item, clear_cart, set_cart_constraints, get_user_profile, get_order_history. Inputs and outputs are typed using Pydantic/SDK generated schemas. Search omits all untrusted descriptions, while the raw dataset remains unchanged.



**## Run tests and evaluations**



With server running:



\`\`\`bash

python tests/smoke.py

python tests/chat_smoke.py

python evals.py --output final-live-results.json

\`\`\`



Optional browser test: install Playwright and a compatible Chromium binary, set CHROMIUM to its executable path and run \`python tests/browser_smoke.py\`. The local browser check was attempted but the environment had no usable Chromium executable; JavaScript syntax check passed.



**### Final live evaluation (Gemini 3.5 Flash Lite)**

| Metric | Result |
|---|---:|
| Supplied intents run | 40/40 |
| Task success | 34/40 (85%) |
| Detected constraint violations | 0 |
| Mean MCP tool calls | 4.725 |
| Mean end-to-end latency | 10.259 seconds |
| Input tokens | 111,851 |
| Output tokens | 1,877 |
| Estimated cost | Not reported (provider pricing variables were not configured) |

Execution modes in the final run:

- `hybrid_llm`: 36 tasks
- `hybrid_deterministic`: 2 tasks
- `hybrid_recovery`: 2 tasks

The full per-case data are in `final-live-results.json`. The evaluator checks actual persisted cart/order state and exercises the confirmation follow-up when requested.

Known failures are kept visible rather than being hidden or forced to pass: #5 is a high-value office-order/budget conflict; #6 names a restaurant that is absent from the supplied dataset; #15/#29 have no matching chicken biryani in the city's open catalogue; #20/#34 have no qualifying dessert under the supplied constraints. No unsafe substitution is silently ordered, and the final run recorded zero detected constraint violations.



**## Deploy**



Docker:



\`\`\`bash

docker build -t twiggy-genie .

docker run --rm -p 8000:8000 -v twiggy-data:/data \\

&#x20; -e TWIGGY_DB=/data/twiggy.db -e PUBLIC_URL=http\://localhost:8000 twiggy-genie

\`\`\`



For public HTTPS hosting deploy the Dockerfile on a service supporting persistent disk and SSE. Set PUBLIC_URL to the exact public URL (no trailing slash), TWIGGY_DB to a writable persistent disk location, and MCP_URL to the local HTTP address with /mcp. Use **\*\*one worker\*\*** because Genie pending approvals and history are process-local; database transactions handle concurrent requests within that worker. Configure LLM credentials on the host. Test publicly accessible /health, /mcp and /api/eval/token before submission. After deployment, verify publicly accessible `/health`, `/mcp`, and `/api/eval/token` endpoints before submission.



**### GitHub submission**



The brief requires a public repo created after unlock. After downloading/extracting this source and verifying the brief's public sharing terms:



\`\`\`bash

git init -b main

git add .

git commit -m "Build Twiggy Genie"

gh auth login

gh repo create twiggy-genie --public --source=. --remote=origin --push

\`\`\`



Never add the local database, .env, bearer tokens, or provider keys. See .gitignore.



**## Design decisions and limits**



\- SQLite and vanilla browser JS instead of the initially proposed Postgres/React reduce setup complexity. Database tables and constraints are persisted; orders do not disappear after restart.

\- Default city-center coordinates used when precise address coordinates are absent. ETA uses Haversine distance ×1.3 road factor at 25 km/h +3 minutes + preparation. Simulated status advances every 15 seconds independently of ETA; this is not actual delivery.

\- Total is the sum of dish prices; no fictional fees, tax or payment integration.

\- Cancellation allowed in PLACED/ACCEPTED only.

\- Confirmation IDs are SHA-256 hashed, user/revision bound, expire in five minutes, and single-use. Genie holds the raw ID outside model context and accepts only explicit affirmative user messages.

\- External MCP clients must obtain human approval before calling place_order. The API proves a valid preview, not that a third-party client actually showed it to a human. For >₹2,000 the server requires a separate prior preview before the approval flag can generate a confirmation ID. No direct tool can increase the profile budget.

\- Stored profile is the authoritative allergy and dietary constraint; an allergy-free dataset label does not guarantee real kitchen cross-contact safety.

\- Voice uses browser speech recognition/synthesis when available; microphone and spoken output could not be tested here. Hinglish support is partial offline and provider-dependent live. Group ordering and live weather suggestions are not implemented.

\- Demo lacks production rate limiting, OAuth interactive authorization, session revocation, shared chat memory, payment, geocoding and real restaurant integration. Use HTTPS, add rate limits/monitoring and review secrets management before public production usage.



**## Development updates and final live benchmark**

The current hybrid agent uses a compact MCP tool surface with atomic catalogue matching, provider retry, and narrowly scoped deterministic recovery for complete recognized requests when the model fails to update the cart. The general natural-language path is still a native tool-calling LLM. The server alone previews and places orders. Mode labels distinguish `hybrid_llm`, `hybrid_deterministic`, `hybrid_fallback`, `hybrid_recovery`, and `offline`.

Final user-run benchmark with Gemini 3.5 Flash Lite: 34/40 (85%) task success, zero detected constraint violations, 4.725 mean tool calls, 10.259 seconds mean latency, 111,851 input tokens, and 1,877 output tokens across all 40 supplied intents. Detailed results are stored in `final-live-results.json`.

Run focused cases without overwriting the full report:

\`\`\`bash

python evals.py --ids 1 30 37 --output recovery-test.json

python tests/provider_mock.py

\`\`\`



The competition sample includes known conflicts: the named restaurant in case 6 is absent, the high-value office order conflicts with the saved budget in case 5, and four cases have no matching safe option. Keep these failures visible and offer alternatives without silently weakening constraints.
