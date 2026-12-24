# Twiggy Genie

Twiggy is an Indian food-ordering simulator. Ask for a meal in ordinary language, inspect compatible choices, edit a shared cart and approve a simulated order. The web assistant and external MCP clients call the same Python commerce functions.

**Round 2 · Restaurant discovery** · [Six-minute walkthrough](WALKTHROUGH.md) · [Test evidence](docs/REQUIREMENTS_CHECKLIST.md) · [Architecture](ARCHITECTURE.md) · [Deployment](DEPLOYMENT.md)

![Twiggy home page with search, dish shortcuts and nearby restaurants](docs/storefront.png)

## Browse restaurants

Choose your city, then browse nearby restaurants or switch to **Dishes**. Cards show the lowest eligible price and fastest estimate across matched dishes. They can come from different dishes. Open the menu to see the price, rating and delivery estimate for each item. Use **Within 5 km** to limit distance or sort by **Nearest first**. Distances use the saved delivery coordinates or the city centre.

Press `/` to search. Use the arrow keys and Enter to select a suggestion. **Ask Genie** opens your search as an editable message. Send it when you’re ready. A cart can contain items from one restaurant. Twiggy asks before replacing it.

## Hosted demo

The [Vercel website](https://twiggygenie-phi.vercel.app/) and [Render API](https://twiggy-genie-commerce.onrender.com/docs) serve the last published version. Run the project locally to check changes on this branch. The Round 2 build offers 18 typed tools and the updated storefront. The evaluator issues fresh tokens without a browser login. MCP requires a bearer token.

- Public base · `https://twiggy-genie-commerce.onrender.com`
- Evaluation token · `POST https://twiggy-genie-commerce.onrender.com/api/eval/token`
- MCP · `https://twiggy-genie-commerce.onrender.com/mcp` over Streamable HTTP
- Development · `http://127.0.0.1:8081/` and `/#login` for the animated sign-in route

## Start locally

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

The exact public request below returns only a new token. Keep the response private. Change the host to your local server to exercise this branch.

```sh
curl -fsS https://twiggy-genie-commerce.onrender.com/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Run `npx --yes @modelcontextprotocol/inspector@2.20.0`. Select Streamable HTTP, enter the matching base with `/mcp`, set `Authorization: Bearer <token>` and connect. Select List Tools and call search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order and cancel_order. Obtain explicit confirmation before submitting an ID. [Exact calls and second-approval instructions](docs/MCP_SETUP.md).

## Measured evaluation

```sh
python evaluate.py --local
```

This command runs all 40 official cases in a fresh SQLite database, drives real FastAPI routes, disables the external planner and writes [JSON](docs/evaluation.json) and [a readable report](docs/evaluation.md). Every case starts with a fresh bearer and profile. Tool status, preview contents and the persisted order are checked before crediting completion. The pre-existing strict fulfilment criteria remain in force.

Run | Success | Violations | Verified orders | Calls per case | Mean | P50 | P95
---|---:|---:|---:|---:|---:|---:|---:
[Before, localhost HTTP](docs/baseline.json) | 34/40 | 0 | 17 | 2.10 | 411.3 ms | 321.3 ms | 642.1 ms
[Branch, localhost HTTP](docs/evaluation-http.md) | 34/40 | 0 | 17 | 2.95 | 242.9 ms | 175.6 ms | 424.9 ms
[Branch, in-process test client](docs/evaluation.md) | 34/40 | 0 | 17 | 2.95 | 533.7 ms | 404.8 ms | 1,178.4 ms

The offline result is **85%**. Both branch runs observed zero diet, allergen, explicit budget or unauthorized-order violations. Across 58 chat turns, input tokens, output tokens, planner calls, average and total inference cost were all zero. Timing includes streamed words and approvals and varies with local load. The UI pacing changed, so latency differences are not solely database performance. The extra read of saved preferences contributes to the increased tool count.

Six unfilled requests keep this below 38/40. See the [catalogue evidence and failure analysis](docs/failure-analysis.md). This is an internal evaluation. Hidden competition tasks and live model performance remain unknown.

For a separate HTTP measurement, use a disposable server and run `python evaluate.py http://127.0.0.1:8081 --output docs/evaluation-http.json`. For provider mode, first set OPENAI_API_KEY and optional MODEL, MODEL_URL and per-million pricing variables on a separate server, then choose a different output file. Only user text goes to the search planner. Provider failure falls back to local parsing. Unknown cost is reported as null.

## Verification commands

Use a separate terminal with the virtual environment active. The browser and MCP commands below create simulated test accounts. Use an isolated local backend. The browser scripts require Chromium on PATH and Playwright. The Inspector command uses Node 24.

```sh
python -m unittest discover -s tests -v
python scripts/persistence_check.py
python -m pip install pgserver==0.1.4 playwright
python scripts/persistence_check.py --postgres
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
