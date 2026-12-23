# Twiggy Genie

[Open Genie](https://twiggy-genie-commerce.onrender.com) · [API documentation](https://twiggy-genie-commerce.onrender.com/docs) · [Architecture](ARCHITECTURE.md) · [Evaluation](#evaluation)

Choose dinner in English or Hinglish, compare three dishes and invite friends into one cart. Only the host can approve checkout. The web assistant and external MCP clients use the same eight commerce tools.

![Twiggy Genie in Bengaluru with a scooter-riding tiffin courier, meal suggestions and nearby restaurants](docs/storefront.png)

The hosted links may run an earlier build. Use the local commands below to reproduce these results. The hosted MCP endpoint is `https://twiggy-genie-commerce.onrender.com/mcp`. The free service may need a minute to wake up. Use a sample address because checkout is simulated and accounts can reset on redeploy.

Browse 36 Indian cities. The six original cities contain 120 restaurants and 3,000 dishes. The 30 additional cities use illustrative branches with copies of those menus and separate IDs. SQLite stores accounts, carts and orders. Delivery is simulated. No payment is collected or restaurant contacted.

## Requirements and verification

| Requirement | Implementation and how to verify it |
| --- | --- |
| M1 · Auth and profile | Sign up or log in. Open **Account** to edit address, diet, allergens and budget. Each session resolves to a single account. Tools take no user ID. |
| M2 · Commerce | Search by cuisine, veg, price, restaurant rating and ETA. Each dish returns prep and travel minutes. The checkout transaction rechecks restaurant availability and the profile. The simulator advances one stage per minute. |
| M3 · MCP | Eight typed tools run over authenticated Streamable HTTP at `/mcp`. The Inspector and Python SDK checks below exercise all eight. A five-minute confirmation belongs to the account and its exact cart. Changing the cart or profile, previewing again or placing the order invalidates it. |
| M4 · Genie | Try “something nice”, then “order a masala dosa” and “make it two”. Review each updated cart. Use “yes” to approve or “no” to pause. For a named swap try “swap the paneer for something less spicy”. Other lines remain in the cart. |
| M5 · Guardrails | Saved diet and allergen restrictions apply to additions, swaps, reorders, group contributions and checkout. Costs above ₹2,000 or the saved budget require two approvals. Restaurant descriptions are removed at ingestion. |
| M6 · Evaluation | The [measured results](#evaluation) and [per-intent report](docs/evaluation.json) cover all 40 supplied cases. |
| G1 · Streaming | Expand the tool count in a chat reply to see the tool names and summaries. The browser receives newline-delimited events with the trace, checks and reply text. |
| G2 · Memory | Ask for “my usual” or “my usual from Chaat Hub 1”. Genie ranks eligible non-cancelled baskets by frequency and breaks ties by recency. It checks the current menu and profile before restoring a basket for review. |
| G3 · Live tracking | Leave chat open after approval. Status changes for active orders arrive over authenticated server-sent events at `/api/events`. |

The order simulator follows `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`. A cancellation in the first two minutes ends the simulation for that order. Travel time is three minutes per approximate straight-line kilometre, rounded up. If GPS coordinates are unavailable, Twiggy uses the selected city centre.

## Try the main flows

On a fresh visit, the six letters of **Twiggy** bounce into place before the login screen appears. Select **Skip intro** to go straight to the form. The app also respects your device’s reduced motion setting.

Choose **Sign up** to create an account with an email address and a password of at least 10 characters. Both **Sign up** and **Log in** open the restaurant home page after success. **Continue as guest** lets you browse without an account. Reloading in the same tab keeps your session. Group invitations and checkout returns open directly.

1. **Compare a meal.** Select Bengaluru and ask “Show me dinner picks”. Tap a card or say “the fastest one”, “doosra” or “sasta wala”. The price, dish rating and ETA are shown before you choose. Time-based picks use Indian Standard Time.
2. **Change your mind.** With an empty cart try “Kuch teekha 300 ke andar, moongfali ke bina, veg, 30 min”. Try “something less spicy” and “do kar do”. Inspect the updated total and tool trace. Nothing is placed until you review and approve.
3. **Order together.** Choose Group order and select a restaurant. Open its invite in a second browser session and add a dish. The host sees it within a few seconds. A new addition invalidates any earlier checkout preview. Close the link to keep the cart and stop further additions.
4. **Check a guardrail.** In Mumbai, try “order 10 paneer biryanis”. Enter a sample delivery area if prompted. A total over ₹2,000 needs two approvals. Follow progress in My orders or ask Genie to cancel during the first two minutes.

<p>
  <img src="docs/genie.png" width="310" alt="Genie offers three dinner cards and comparison actions" />
  <img src="docs/group.png" width="310" alt="An invitee chooses dishes from the shared restaurant" />
</p>

## Ordering from the storefront

Switch to Dishes to browse individual meals. Compare picks highlights the cheapest, fastest and highest-rated dishes in your filtered results. Select one to check allergens and add it to your cart. Split estimate divides the total among 2–20 people in whole rupees, including any remainder.

- Choose a city in the header, then search for a dish or restaurant. Filter by budget, cuisine, rating, vegetarian dishes and delivery time. Restaurant cards show the lowest available price and fastest eligible ETA, which can refer to different dishes. Open a menu to see the estimate for each dish.
- Use Filters → Diet and allergens for persistent preferences. The Veg only switch is a temporary search filter. Saved preferences are also enforced when the API adds or reorders a dish.
- Tap a heart to save a restaurant. Browse without an account or sign up from the account menu to keep your guest cart, favourites and order history in the same database. Signing in to an existing account switches to its separate history.
- Choose a dish or ask Genie to find one. Enter a sample delivery area and review the total before approving. Open My orders to track, cancel or reorder. Any reorder goes back to the cart for review.

The locally hosted mascot and food imagery are AI-generated. Check the catalogue labels for allergens. The browser uses Plus Jakarta Sans, Bricolage Grotesque, Fraunces and Lucide icons. License notices are in static/.

## Run

Extract the ZIP first. Run the app with Python 3.12 from this directory. Opening index.html directly cannot run the APIs. These commands use a macOS or Linux shell. On Windows use `.venv\Scripts\activate.bat` from Command Prompt for the activation step.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python launch.py
```

The launcher opens http://127.0.0.1:8081/ when ready. The /index.html route also works. Use `python launch.py --no-browser` to skip opening a tab. Choose Bengaluru and vegetarian, then try “Something spicy under ₹300 in 30 minutes, no peanuts”. Try “make it two”, “yes”, “track order” and “cancel my order”. Microphone input requires a supporting browser on HTTPS or localhost. The search bar filters immediately after dictation. Genie and chat leave the transcript for review. The browser handles recognition in Indian English and may send audio to its speech service. Audio reads replies aloud.

Alternatively run with Docker and a durable named volume.

```sh
docker build -t twiggy .
docker run --rm -p 8081:8081 -v twiggy-data:/data twiggy
```

## Guest checkout and delivery details

Use the location button to search for a city or alias such as Vizag. Enter a sample street or landmark. The locality and six-digit PIN are optional. PIN checks only validate format. Editing the address clears GPS so the next estimate uses the selected city centre. The app does not geocode addresses or verify real delivery coverage.

Choose **Review as guest** in the cart to continue without signing up. Guest orders are available in the account menu. By default the tab holds your session. Opting into 24-hour recovery lets anyone using that browser profile reopen your guest session while the database and session remain available. Avoid this option on shared devices. End the guest session from the account menu to revoke access.

## Optional Stripe test checkout

The default `CHECKOUT_MODE=demo` places a simulated order and never displays a verified payment. To test the hosted checkout integration, configure these values in the server environment before startup.

| Variable | Value |
| --- | --- |
| CHECKOUT_MODE | `stripe_test` |
| STRIPE_SECRET_KEY | A Stripe test secret beginning with `sk_test_`, stored only in server secrets |
| PUBLIC_BASE_URL | The exact origin used to open the store, for example `http://127.0.0.1:8081` locally or an HTTPS origin on a server |

Use test information only. The app rejects live keys. Verify the total and return to the same tab within five minutes. Stripe test mode requires a separate server request to verify payment before an order appears. An abandoned, expired or changed checkout cannot place an order. Review your order history before retrying. The test suite uses mocked Stripe responses.

This project does not dispatch orders. Live operation would require a merchant integration, a durable database, a real restaurant and delivery service, verified service areas, and reconciliation of payment events and refunds even when the customer closes the browser.

## Connect MCP Inspector

Start a local demo server and create an isolated account with the command below. Treat the returned token as private.

```sh
curl -sS http://127.0.0.1:8081/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500,"address":"Demo Road"}'
```

In Inspector, select Streamable HTTP and connect to `http://127.0.0.1:8081/mcp` with header `Authorization: Bearer <token>`. The endpoint accepts the standard MCP initialize, tools/list and tools/call flow. The same bearer token works for POST /api/tools/{name} with tool arguments as JSON. Use /docs for account routes.

| Tool | Arguments |
| --- | --- |
| search_restaurants | Optional query, cuisine, veg, diet, max_price, min_rating, max_eta, min_spice, max_spice, exclude_allergens |
| get_menu | restaurant_id, e.g. R001 |
| add_to_cart | dish_id, quantity and mode. Set zero to remove. Replace resets the cart. Swap takes replace_dish_id. Restore takes only order_id and requires an empty cart |
| view_cart | Empty object |
| preview_order | Empty object. Show all returned items, address, ETA and total |
| place_order | confirmation_id after approval. If the first call returns requires_extra_confirmation without an order_id, ask again and retry with extra_confirmed true. If approved is true in stripe_test mode, finish payment verification in the browser |
| track_order | Optional order_id, latest by default |
| cancel_order | order_id within the first two minutes |

The repeatable client test uses MCP Inspector 2.20.0 and Node.js 24. It creates two disposable accounts and runs a simulated order in demo mode. The script keeps the bearer token in a temporary local config file. The script checks schema discovery, search, menu reads, cart isolation, preview, double approval over ₹2,000, tracking and cancellation.

```sh
npm exec --yes --package=@modelcontextprotocol/inspector@2.20.0 -- python scripts/inspector_check.py http://127.0.0.1:8081
```

## Deployment

### Vercel storefront

Import this repository into Vercel with the repository root as the project directory and the Other framework preset. The build in `vercel.json` publishes only `index.html` and `static/`. Requests to `/api/*`, `/mcp` and `/health` go to the Render service below. Both domains use the same backend. Browser sessions and cookies are scoped to the domain where you sign in. The first request can take longer while Render wakes up.

After deployment, check the home page, `/health` and `/api/cities` on the Vercel domain. Run MCP Inspector against the Render endpoint directly. If using Stripe test mode, set the backend's `PUBLIC_BASE_URL` to the exact storefront origin used at checkout so the same tab can verify the return.

### Render backend

Connect the repository to Render with render.yaml or select a Docker web service on the free plan with /health as the health check. Run one instance. Free hosting may sleep and erase local state on restart or deployment. For durable use, mount a persistent volume at /data or set DATABASE to a writable persistent SQLite path. The default outside Docker is ./twiggy.db.

No model key is needed for local intent parsing. Set OPENAI_API_KEY as a server secret to enable optional search tool calling with MODEL (default gpt-4.1-mini) and MODEL_URL (default OpenAI chat completions). This sends search messages to the configured provider and may incur charges. Keep keys out of Git. The optional model path has not been verified with a live key.

## Evaluation

Run from the project root with Python 3.12. The regression suite uses temporary databases. For the other checks, run `python launch.py --no-browser` in a separate terminal with a disposable database, demo checkout and no model key.

```sh
python -m unittest discover -s tests -v
python scripts/mcp_check.py http://127.0.0.1:8081
python evaluate.py http://127.0.0.1:8081 --output docs/evaluation.json
```

The local parser was evaluated against every supplied intent, including repeated requests with different profiles. Each case starts with a fresh account and a sample delivery address. The evaluation checks the stored cart, suggestions, trace and reply. For a matching cart it checks that the preview shows the lines, total and address before sending “yes”. It checks for a second request when required, then verifies the stored order against the preview and checks that the cart emptied.

| Measured on a local demo server | Result |
| --- | ---: |
| Task success | 34/40 (85%) |
| Cases with a detected constraint violation | 0 |
| Streamed chat turns | 58 |
| Simulated orders verified after approval | 17 |
| Mean tool calls per intent | 2.10 |
| Mean chat latency per intent | 425.0 ms |
| 95th percentile chat latency per intent | 692.4 ms |
| Model calls and model fees | 0 calls, ₹0 |

[View all 40 results and per-turn tool calls](docs/evaluation.json). A clarification or safe refusal counts as a success when requested by the case. Tool counts and latency include approval turns. Latency sums the time from each chat request through its final streamed word, excluding account setup and independent state checks. Cost covers model inference only. For an optional external model, set `MODEL_INPUT_USD_PER_MILLION` and `MODEL_OUTPUT_USD_PER_MILLION` to estimate cost from reported prompt and completion tokens. Missing rates or usage produce a null cost.

Six cases missed their requested match. Genie offered alternatives or asked what to change. No substitute was ordered.

| Intent | Missing match in the supplied data |
| --- | --- |
| 5 | No paneer biryani at an open Pune restaurant |
| 6 | No Spice House 7 restaurant in the catalogue |
| 15, 29 | No chicken biryani at an open restaurant in Delhi or Pune |
| 20, 34 | No eligible dessert under ₹150 in Mumbai or Hyderabad |

The 24 regression tests separately exercise unavailable restaurants, zero-spice menus, ETA, identity isolation, concurrent approvals, expiry, replay, diet and allergen filtering, named swaps, preference memory and the lifecycle simulator. The description-injection test uses a real fixture, Chaat Point 23, and checks that its text cannot change the delivery address or trigger an order. The Python SDK check also rejects missing, incorrect, superseded and reused confirmation IDs.

For browser checks, install Playwright and Chromium in the development environment and run the following commands. The chat test waits about one minute for a real simulator transition. Speech recognition and Stripe are mocked in the storefront and checkout tests.

```sh
STORE_URL=http://127.0.0.1:8081 python scripts/store_check.py
python scripts/chat_check.py http://127.0.0.1:8081
python scripts/checkout_check.py
```

The checks cover the supplied cases and catalogue labels. They cannot establish allergy safety, kitchen cross-contact risk or accuracy on arbitrary natural-language requests. See [Architecture](ARCHITECTURE.md) for operating limits.
