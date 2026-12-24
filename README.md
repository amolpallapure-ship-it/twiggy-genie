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


## Developer Contributions

The project was developed through an iterative, AI-assisted engineering workflow. My contributions focused on requirement analysis, integration, testing, debugging, evaluation, deployment, and continuous improvement.

### My Contributions

- **Requirement Analysis:** Analysed the competition problem statement, mandatory requirements, evaluation criteria, dataset structure and expected MCP tool contracts.
- **Development Planning:** Guided the development process based on competition priorities, functional requirements and observed failures.
- **Environment Configuration:** Configured the Python development environment, Conda, project dependencies and local backend execution.
- **LLM Integration:** Configured Gemini 3.5 Flash Lite using Google's OpenAI-compatible API and resolved model compatibility and connectivity issues.
- **Functional Testing:** Tested authentication, food recommendations, multi-turn conversations, cart modifications, order confirmation and live order tracking.
- **Safety Validation:** Tested allergen restrictions, dietary preferences, budget enforcement and attempts to bypass safety constraints.
- **Debugging and Troubleshooting:** Identified contextual confirmation failures, misleading budget responses, inefficient catalogue searches and dish replacement issues.
- **Network Troubleshooting:** Diagnosed and resolved proxy-related network failures affecting Gemini API connectivity.
- **Evaluation-Driven Improvement:** Executed the official 40-intent evaluation suite, examined unsuccessful responses and provided feedback for successive implementation improvements.
- **Regression Testing:** Integrated and tested three successive project updates to improve agent reliability, catalogue retrieval and provider-error recovery.
- **Repository Management:** Organized the final source code, configured Git, excluded sensitive files and published the public GitHub repository.
- **Cloud Deployment:** Configured environment variables and deployed the Docker-based application on Render.
- **MCP Interoperability:** Resolved Node.js compatibility issues, configured MCP Inspector and successfully connected to the publicly deployed authenticated MCP server.
- **Documentation:** Reviewed and updated project documentation, evaluation results, implementation decisions and known limitations.

## AI Usage Log

AI tools were used throughout development to accelerate implementation, assist technical decision-making and support debugging. AI-generated implementations were integrated and evaluated through manual testing and automated benchmarks.

| AI Tool | Usage |
|---|---|
| ChatGPT | Requirement analysis, architecture design, source-code generation, debugging, guardrail implementation, evaluation scripts and documentation. |
| Gemini 3.5 Flash Lite | Runtime language understanding, contextual conversations, tool selection and natural-language food ordering. |

### AI-Assisted Development Process

| Stage | AI Assistance | My Contribution |
|---|---|---|
| Planning | Architecture and implementation suggestions | Requirement interpretation and prioritization |
| Implementation | Backend, frontend, MCP and agent code generation | Local setup, integration and execution |
| Testing | Test-case generation and debugging suggestions | Manual testing and failure identification |
| Optimization | Hybrid agent, catalogue search and recovery implementation | Benchmark execution, failure analysis and regression validation |
| Deployment | Configuration and troubleshooting guidance | GitHub publication, Render deployment and MCP client configuration |
| Documentation | README and architecture documentation assistance | Verification of results and project information |

## Evaluation-Driven Improvements

The initial live LLM implementation achieved 28 successful tasks out of 40. Through iterative testing, AI-assisted implementation improvements and a hybrid execution approach, the final system achieved 34 successful tasks.

| Metric | Initial Live Benchmark | Final Hybrid Benchmark | Improvement |
|---|---:|---:|---:|
| Task success rate | 70% | 85% | +15 percentage points |
| Successful tasks | 28/40 | 34/40 | +6 tasks |
| Detected constraint violations | 0 | 0 | Maintained |
| Average latency | 39.51 s | 10.26 s | 74.0% reduction |
| Average MCP tool calls | 6.75 | 4.725 | 30.0% reduction |
| Input token consumption | 624,926 | 111,851 | 82.1% reduction |

The final benchmark used Gemini alongside deterministic execution and catalogue recovery. Detailed per-task results, including unsuccessful cases, are available in `final-live-results.json`.

## Live Deployment

- GitHub Repository: https://github.com/amolpallapure-ship-it/twiggy-genie
- Live Application: https://twiggy-genie-w2iw.onrender.com
- MCP Endpoint: https://twiggy-genie-w2iw.onrender.com/mcp
- Evaluation Token Endpoint: POST /api/eval/token

The public evaluation-token endpoint and authenticated MCP Inspector connection have been successfully tested.

## Future Improvements

- Improve catalogue retrieval for complex and multi-constraint requests.
- Migrate to persistent cloud database infrastructure.
- Introduce production-grade rate limiting and monitoring.
- Improve multilingual and voice-based ordering.
- Implement collaborative group ordering.
- Expand adversarial testing beyond the supplied evaluation dataset.

## AI Assistance Disclosure

This project was built using substantial AI assistance for architecture, source-code generation, debugging and documentation. My direct contributions included requirement analysis, environment configuration, integration, functional testing, evaluation, troubleshooting, repository management and cloud deployment.

The reported evaluation results are based on actual executed benchmarks. Failed evaluation cases and known implementation limitations have been retained for transparency.
