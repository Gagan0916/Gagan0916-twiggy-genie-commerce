# Twiggy Genie

Twiggy is an Indian food-ordering simulator. Ask for a meal in ordinary language, inspect compatible choices, edit a shared cart and approve a simulated order. The web assistant and external MCP clients call the same Python commerce functions.

**India AI Open · Round 2** · [Live demo](https://twiggygenie-phi.vercel.app/) · [Test logins](#test-logins) · [MCP setup](#connect-an-mcp-client) · [AI usage log](#ai-usage-log) · [Evaluation](#measured-evaluation)

[Six-minute walkthrough](WALKTHROUGH.md) · [Test evidence](docs/REQUIREMENTS_CHECKLIST.md) · [Architecture](ARCHITECTURE.md) · [Deployment](DEPLOYMENT.md) · [Environment template](.env.example)

## Test logins

- **Guest** — Open the [storefront](https://twiggygenie-phi.vercel.app/) in a private window. Choose Bengaluru and search for `dosa within 30 minutes under ₹300`. Browsing requires no account.
- **Account** — Open [Sign in](https://twiggygenie-phi.vercel.app/#login), choose **Sign up** and use a unique fictional email such as `judge-<unique-id>@example.test` and a new password of at least 10 characters. Replace `<unique-id>` with your own suffix. Save a sample address, diet, allergies and budget. Sign out, then log back in with the same credentials to check your profile. Each tester creates a separate account. There is no shared password.
- **MCP** — Use the [test-token request](#connect-an-mcp-client) to create an isolated user without a browser session. Each request returns a new bearer token. Keep the same token throughout a multi-turn test.

The free backend may take a moment to wake up. If the first request times out, check [API health](https://twiggy-genie-commerce.onrender.com/health) and retry. Use fictional data because accounts, orders and sessions can disappear when the server sleeps or redeploys.

## Feature status

| Area | What judges can try |
|---|---|
| Commerce and MCP | Search, menus, account-specific carts, order previews and simulated tracking. The [public API](https://twiggy-genie-commerce.onrender.com/docs) exposes 18 typed MCP tools, including the eight required operations. |
| Genie | Try “Order something good for dinner”, then name a dish. Inspect the tool trace, edit quantities and review the cart. A total above ₹2,000 or the profile budget needs a second approval. |
| Conversation and group features | Streamed replies, order updates in chat, “My usual”, shareable group orders, selected Hinglish phrases and time-of-day recommendations. Voice input and readback depend on browser support and permissions. |
| Hosting and checkout | The live demo uses temporary SQLite, backup-code recovery and simulated checkout and delivery. PostgreSQL was tested locally. Email recovery and real payments are disabled on the hosted demo. |

![Twiggy home page with search, dish shortcuts and nearby restaurants](docs/storefront.png)

## Browse restaurants

Choose your city, then browse nearby restaurants or switch to **Dishes**. Cards show the lowest eligible price and fastest estimate across matched dishes. They can come from different dishes. Open a menu to see the prep and travel times for each item. The simulator adds three minutes per straight-line kilometre, rounded up. Tap **From city centre** to set a GPS location. A manually entered address alone does not change the distance calculation.

Press `/` to search. Try **dosa within 30 minutes under ₹300** in Bengaluru. Reversing the price and time clauses gives the same results. “Under” and “below” exclude the stated value. “Within” and “up to” include it. The storefront and MCP search filter the per-dish price. Genie accounts for portions and the existing cart when you set a total budget.

Use the arrow keys and Enter to select a suggestion. Dish suggestions and empty-search alternatives retain price, time and diet limits. Restaurant names appear separately below dish results. **Clear filters** keeps the typed query. To erase the current tab’s recent searches, focus the empty search box and choose **Clear recent searches**.

Compare the [₹300 results](docs/search.png) with the [₹200 alternatives](docs/alternatives.png). The second screen keeps alternatives separate and leaves the cart unchanged.

**Ask Genie** opens your search as an editable message. Send it when you’re ready. A cart can contain items from one restaurant. Twiggy asks before replacing it.

## Chat with Genie

- Ask “Order something good for dinner”. Genie asks which dish or cuisine you want and leaves the basket alone. “Dinner for two under ₹600 within 30 minutes, no peanuts” carries those limits into the next answer, such as “Dosa”.
- Try “Order Kadai Paneer from Chaat House 49” in Bengaluru, then “make it two” and “swap the paneer for something less spicy”. Genie looks for a milder dish at the same restaurant and at the same or a lower price. If the price must increase or the restaurant must change, pick a replacement first. The cards show the price difference for all portions.
- If Genie asks which cart line to edit, answer with the dish name. Clarification context expires after five minutes or when the cart or profile changes.
- An unavailable dish or restaurant can produce alternatives. Select one by name on its card or say “Add the first one”. Review the new cart, then approve. A selection alone never places an order.

## Hosted demo

The [Vercel storefront](https://twiggygenie-phi.vercel.app/) forwards API and MCP requests to the [Render backend](https://twiggy-genie-commerce.onrender.com/docs). External MCP clients can use the backend directly.

- Public base · `https://twiggy-genie-commerce.onrender.com`
- Evaluation token · `POST https://twiggy-genie-commerce.onrender.com/api/eval/token`
- MCP · `https://twiggy-genie-commerce.onrender.com/mcp` over Streamable HTTP
- Development · `http://127.0.0.1:8081/` and `/#login` for the animated sign-in route

## Storage, recovery and payments

For persistent local PostgreSQL on a supported Unix machine, create a Python 3.12 virtual environment, then run these commands from the project directory as a non-root user.

```sh
python -m pip install -r requirements-local.txt
python launch.py --postgres --no-browser
```

The database uses a private Unix socket. Repeating this command reopens the same `.twiggy-postgres/data` directory. The workspace preview runs separately in `.twiggy-postgres/preview/data`. Each directory allows one launcher at a time. Keep both directories private and outside version control. A hosted deployment needs its own managed PostgreSQL URL and backups. The [deployment guide](DEPLOYMENT.md) covers the read-only SQLite import, validation and rollback.

In **Account → Account recovery**, confirm your password to create a single-use backup code. Save the code in a password manager. Use **Forgot password?** on the [login screen](http://127.0.0.1:8081/#login) to redeem it or request an email link when email delivery is configured. Resetting your password ends existing sessions and invalidates pending approvals. [Recovery screen](docs/recovery.png)

Checkout defaults to `demo`. Stripe Checkout uses verified server responses and signed webhooks. The browser redirect and webhook share a database receipt so retries cannot create duplicate orders. A verified payment with an expired or changed preview appears in **My orders** for manual review. Do not pay again. Keep the simulator in demo or test mode. Real dispatch and automated refunds are outside this release.

## Start locally with SQLite

Use Python 3.12 in the extracted project directory. Static files alone cannot run the application. Choose a new SQLite filename for a disposable demo.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
export DATABASE=round2-demo.db
export APP_ENV=development
export CHECKOUT_MODE=demo
python dataset.py
python seed.py
python launch.py --no-browser
```

Open [the local storefront](http://127.0.0.1:8081). Port 8081 is the local default. Set PORT to an available port and change the test URLs if necessary. Development uses SQLite unless DATABASE_URL is set. Leave it unset for a local SQLite demo. Production requires a managed PostgreSQL URI over TLS. See [.env.example](.env.example) and the [environment and recovery guide](DEPLOYMENT.md). Keep secrets out of Git and frontend assets.

The [official ZIP](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip) is already extracted under twiggy_genie_v1. If the folder is missing, extract the ZIP at repository root. The six original files match [the recorded hashes](docs/official.sha256). The validator checks R001–R120, D0001–D3000, 25 dishes per restaurant, 40 intents, coordinates, relationships, allergens and categories. Spice zero occurs in the original data. The 30 prefixed demo cities are kept out of official evaluation.

## Try it

1. Browse without logging in. Pick Bengaluru, save a sample address and set veg, peanut allergy and a ₹500 default. Use Account to sign up or convert a guest.
2. Ask “Find spicy vegetarian food under ₹300 within 30 minutes. No peanuts.” Then “Add the second one.” Inspect the preview. “Make it two” is declined if it would break the requested total.
3. Try “Swap the paneer for something less spicy” with a paneer line in your basket. Use “Clear cart” to start a different request.
4. Say “Place my order”, verify the preview and reply “yes”. Above ₹2,000 or your default budget, use the separate “confirm total” response after the warning. Delivery and taxes are zero in this simulation. No real payment or dispatch occurs.
5. Follow the minute-by-minute timeline in Orders and chat. Cancel within two minutes. Ask “Order my usual” to review a revalidated previous basket. Account → Genie memory lets you inspect and forget preferences.
6. Start a 30-minute group invite. Guests use display names and edit their own portions. Only the host can approve the combined bill.

<p>
<img src="docs/mobile.png" width="210" alt="Mobile home and bottom navigation"/>
<img src="docs/restaurant-menu.png" width="210" alt="Restaurant menu with dish filters, quantity control and cart total"/>
<img src="docs/cart.png" width="210" alt="Mobile guest cart and tax breakdown"/>
<img src="docs/group.png" width="210" alt="Participant controls and shared group total"/>
</p>

![Genie with an expanded tool trace, eligible alternatives and a cart panel](docs/genie.png)

[Review the cart and confirmation screenshot](docs/review.png)

## Components

```mermaid
flowchart LR
  Web[Storefront] --> API[FastAPI]
  API --> Genie[Genie + optional search planner]
  External[MCP client] --> SDK[Official FastMCP]
  SDK --> Tools[Authenticated Python tools]
  API --> Tools
  Genie --> Tools
  Tools --> Guardrails[Policy and atomic checkout]
  Guardrails --> DB[(PostgreSQL or local SQLite)]
  DB --> Stream[Order events]
  Stream --> Web
```

Python, FastAPI, Pydantic, the official MCP SDK, psycopg pooling and versioned SQL power the backend. The browser uses HTML, CSS, JavaScript modules, local food image sheets, Jakarta fonts and Lucide icons. Browser speech input produces editable text. Readback, mute and stop depend on browser speech support. Text and localized phrases work without audio. Try “Mujhe ₹250 ke andar spicy veg food chahiye”, “Do biryani add karo” in Hyderabad or “Naaku 300 lopu veg biryani kavali”. Meal context uses Indian Standard Time. No weather data is invented.

## Connect an MCP client

The request below returns only `{"token":"…"}`. Supported diet values are `veg`, `nonveg`, `jain` and `eggetarian`. Keep the response private. For local testing, replace the host with your local server.

```sh
curl -fsS https://twiggy-genie-commerce.onrender.com/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Run `npx --yes @modelcontextprotocol/inspector@2.20.0`. Select Streamable HTTP, enter the matching base with `/mcp`, set `Authorization: Bearer <token>` and connect. Select List Tools and call search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order and cancel_order. Obtain explicit confirmation before submitting an ID. [Exact calls and second-approval instructions](docs/MCP_SETUP.md).

## AI usage log

### Development assistance

OpenAI Codex wrote and revised application code, tests and documentation. It also ran checks and helped publish the GitHub, Vercel and Render release. This log groups the work by task and links to the evidence used to check it.

| Task | Codex contribution | Verification |
|---|---|---|
| Storefront and accounts | Implemented and revised search, menus, guest access, sign-up, profile editing and account recovery. | [Browser checks](scripts/store_check.py) exercised sign-up and login. [Recovery tests](tests/test_recovery.py) checked single-use reset credentials and session revocation. |
| Commerce and MCP | Implemented shared tools, per-user cart and order checks, dietary filters, preview expiry and two-stage approval. | [MCP Inspector](scripts/inspector_check.py) and the [Python SDK](scripts/mcp_check.py) exercised the eight required operations. [Guardrail tests](tests/test_guardrails.py) checked ownership, replay and untrusted menu text. |
| Conversation debugging | Reproduced a vague dinner request that added a dish too early and a milder swap that changed restaurants and raised the total. Updated clarification and substitution logic. | [Dialogue tests](tests/test_genie_dialogue.py) check that the cart waits for a choice. The Bengaluru paneer example kept both portions at ₹368 and reduced spice from 4 to 2. |
| Evaluation | Built and ran the 40-intent evaluation, investigated six misses and added a separate simulation where a customer explicitly selects an alternative. | The [strict run](docs/evaluation.md) passed 34/40. The [follow-up run](docs/evaluation-alternatives.md) verified four substitute orders. They remain misses in the strict results. |
| Release and documentation | Prepared setup steps, the architecture notes and the walkthrough. Compared deployed assets with GitHub and checked the public evaluation endpoint. | The [verification record](docs/verification.md) covers 88 passing tests and the [release checklist](docs/REQUIREMENTS_CHECKLIST.md) records the public checks and limitations. |

### AI at runtime

The hosted demo uses the [local parser](genie.py). With `OPENAI_API_KEY` configured, the optional [search planner](planner.py) sends the user's request and a search schema to an OpenAI-compatible provider. It can propose filters. The [commerce backend](commerce.py) enforces eligibility and validates the user, cart and expiring confirmation ID before placing an order. Restaurant descriptions stay out of the planner input.

The published offline evaluations made **zero model calls** and incurred **$0 in inference charges**. They measure the local parser. Live provider performance and hidden competition tasks remain unverified.

## Measured evaluation

```sh
python evaluate.py --local
```

This runs all 40 supplied intents through FastAPI with fresh identities and temporary SQLite. It saves the [strict results](docs/evaluation.md) and [per-turn traces](docs/evaluation.json). The strict run passed **34/40 (85%)**, with 17 verified demo orders. The other successes include appropriate clarifications and refusals. The six misses are three unavailable biryani requests, one missing venue and two desserts without an eligible match under ₹150.

A second, optional simulation explicitly selects the first alternative when Genie offers one after a miss. The simulated customer checks the selection against the card and preview before confirming. Run it separately with the following command.

```sh
python evaluate.py --local --accept-alternatives
```

Run | Original requests passed | Verified substitute orders | Total verified orders | Violations | Calls per case | Mean | P50 | P95
---|---:|---:|---:|---:|---:|---:|---:|---:
[Strict](docs/evaluation.md) | 34/40 | 0 | 17 | 0 | 2.83 | 251.7 ms | 225.6 ms | 411.4 ms
[Explicit alternatives](docs/evaluation-alternatives.md) | 34/40 | 4 | 21 | 0 | 3.17 | 345.9 ms | 353.1 ms | 773.3 ms

The separate simulation resolved **38/40 conversations including four substitutions**. Those substitutions remain misses under the original rubric. The 38/40 strict target is still unmet. See the [six cases](docs/failure-analysis.md) and [alternative order traces](docs/evaluation-alternatives.json).

Both runs recorded zero diet, allergen, stated-budget and unauthorized-order violations. The strict and follow-up runs used 58 and 68 chat turns respectively. Both used the offline parser with zero model calls, zero input and output tokens, and $0 average and total inference cost. Latency includes streamed text and approvals and varies with local load. The [earlier HTTP baseline](docs/baseline.json) also passed 34/40. Competition results and live model performance remain unknown.

For a separate HTTP measurement, use a disposable server and run `python evaluate.py http://127.0.0.1:8081 --output docs/evaluation-http.json`. For provider mode, first set OPENAI_API_KEY and optional MODEL, MODEL_URL and per-million pricing variables on a separate server, then choose a different output file. Only user text goes to the search planner. Provider failure falls back to local parsing. Unknown cost is reported as null.

## Verification commands

Use a separate terminal with the virtual environment active. The browser and MCP commands below create simulated test accounts. Use an isolated local backend. The browser scripts require Chromium on PATH and Playwright. The Inspector command uses Node 24.

```sh
python -m unittest discover -s tests -v
python scripts/persistence_check.py
python -m pip install pgserver==0.1.4 playwright
python scripts/persistence_check.py --postgres
python scripts/launcher_check.py
python scripts/transfer_check.py
python scripts/recovery_check.py
export STORE_URL=http://127.0.0.1:8081
python scripts/mcp_check.py "$STORE_URL"
npm exec --yes --package=@modelcontextprotocol/inspector@2.20.0 -- python scripts/inspector_check.py "$STORE_URL"
python scripts/store_check.py
python scripts/round2_check.py
python scripts/discovery_check.py
python scripts/chat_check.py "$STORE_URL"
python scripts/voice_check.py
python scripts/checkout_check.py
```

The PostgreSQL script uses a disposable local server on supported systems. The checkout script starts its own isolated backend and mocks Stripe. The browser suite writes screenshots into docs unless SCREENSHOTS is set. The live chat check waits through a real simulator transition. See [verification evidence](docs/verification.md).

## Limits

- Menu availability, prices and allergens come from the supplied snapshot. They cannot establish kitchen cross-contact safety or GPS serviceability. Unsupplied coordinates use documented city centres.
- The deterministic parser supports selected English, Hindi, Hinglish and Telugu phrases. It cannot understand arbitrary language or certify every allergy. Browser microphone permissions and platform speech services vary.
- The free hosted demo uses temporary storage. A service restart or redeployment can reset accounts, saved addresses, carts and orders. Use fictional data. Managed storage, live provider inference and physical microphone quality remain unverified.
- Memory uses the current owner's history. Throttling and chat coordination are process-local. Production-scale deployment would require shared coordination, monitoring and load testing.
