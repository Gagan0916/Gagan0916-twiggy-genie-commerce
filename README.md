# Twiggy Genie

[Open Genie](https://twiggy-genie-commerce.onrender.com) · [API documentation](https://twiggy-genie-commerce.onrender.com/docs) · [Architecture](ARCHITECTURE.md) · [Evaluation](#evaluation)

Choose dinner in English or Hinglish, compare three dishes and invite friends into one cart. Only the host can approve checkout. The web assistant and external MCP clients use the same eight commerce tools.

![Twiggy Genie in Bengaluru with a scooter-riding tiffin courier, meal suggestions and nearby restaurants](docs/storefront.png)

The hosted MCP endpoint is `https://twiggy-genie-commerce.onrender.com/mcp`. The free service may need a minute to wake up. Use a sample address because checkout is simulated and accounts can reset on redeploy.

The supplied catalogue covers 120 restaurants and 3,000 dishes in six Indian cities. SQLite stores accounts, carts and orders. Delivery is simulated. No payment is collected or restaurant contacted.

## Try the main flows

1. **Compare a meal.** Select Bengaluru and ask “Show me dinner picks”. Tap a card or say “the fastest one”, “doosra” or “sasta wala”. The price, dish rating and ETA are shown before you choose. Time-based picks use Indian Standard Time.
2. **Change your mind.** With an empty cart try “Kuch teekha 300 ke andar, moongfali ke bina, veg, 30 min”. Try “something less spicy” and “do kar do”. Inspect the updated total and tool trace. Nothing is placed until you review and approve.
3. **Order together.** Choose Group order and select a restaurant. Open its invite in a second browser session and add a dish. The host sees it within a few seconds. A new addition invalidates any earlier checkout preview. Close the link to keep the cart and stop further additions.
4. **Check a guardrail.** In Mumbai, try “order 10 paneer biryanis”. Enter a sample delivery area if prompted. A total over ₹2,000 needs two approvals. Follow progress in My orders or ask Genie to cancel during the first two minutes.

<p>
  <img src="docs/genie.png" width="310" alt="Genie offers three dinner cards and comparison actions" />
  <img src="docs/group.png" width="310" alt="An invitee chooses dishes from the shared restaurant" />
</p>

## Ordering from the storefront

- Choose a city in the header, then search for a dish or restaurant. Filter by budget, cuisine, rating, vegetarian dishes and delivery time. Restaurant cards show the lowest available price and fastest eligible ETA, which can refer to different dishes. Open a menu to see the estimate for each dish.
- Use Filters → Diet and allergens for persistent preferences. The Veg only switch is a temporary search filter. Saved preferences are also enforced when the API adds or reorders a dish.
- Tap a heart to save a restaurant. Browse without an account or sign up from the account menu to keep your guest cart, favourites and order history in the same database. Signing in to an existing account switches to its separate history.
- Choose a dish or ask Genie to find one. Enter a sample delivery area and review the total before approving. Open My orders to track, cancel or reorder. Any reorder goes back to the cart for review.

The locally hosted mascot and food imagery are AI-generated. Check the catalogue labels for allergens. The browser uses Plus Jakarta Sans, Bricolage Grotesque, Fraunces and Lucide icons. License notices are in static/.

## Run

Use Python 3.12 from this directory.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn main:app --host 0.0.0.0 --port 8081
```

Open http://localhost:8081. Choose Bengaluru and vegetarian, then try “Something spicy under ₹300 in 30 minutes, no peanuts”. Try “make it two”, “yes”, “track order” and “cancel my order”. Microphone input requires a supporting browser on HTTPS or localhost. The mic fills the input for review. Audio reads replies aloud.

Alternatively run with Docker and a durable named volume.

```sh
docker build -t twiggy .
docker run --rm -p 8081:8081 -v twiggy-data:/data twiggy
```

## Connect MCP Inspector

Create an isolated account. For a local server, replace the origin below with `http://localhost:8081`.

```sh
curl -sS https://twiggy-genie-commerce.onrender.com/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Use Streamable HTTP at the hosted MCP endpoint above or `http://localhost:8081/mcp` with header `Authorization: Bearer <token>`. The endpoint accepts the standard MCP initialize, tools/list and tools/call flow. The same bearer token works for POST /api/tools/{name} with tool arguments as JSON. Use /docs for account routes.

| Tool | Arguments |
| --- | --- |
| search_restaurants | Optional query, cuisine, veg, diet, max_price, min_rating, max_eta, min_spice, max_spice, exclude_allergens |
| get_menu | restaurant_id, e.g. R001 |
| add_to_cart | dish_id, quantity and mode (add, set or replace). Set zero to remove |
| view_cart | Empty object |
| preview_order | Empty object. Show all returned items, address, ETA and total |
| place_order | confirmation_id after approval. If the first call returns requires_extra_confirmation without an order_id, ask again and retry with extra_confirmed true |
| track_order | Optional order_id, latest by default |
| cancel_order | order_id within the first two minutes |

## Deployment

Connect the repository to Render with render.yaml or select a Docker web service on the free plan with /health as the health check. Run one instance. Free hosting may sleep and erase local state on restart or deployment. For durable use, mount a persistent volume at /data or set DATABASE to a writable persistent SQLite path. The default outside Docker is ./twiggy.db.

No model key is needed for local intent parsing. Set OPENAI_API_KEY as a server secret to enable optional search tool calling with MODEL (default gpt-4.1-mini) and MODEL_URL (default OpenAI chat completions). This sends search messages to the configured provider and may incur charges. Keep keys out of Git. The optional model path has not been verified with a live key.

## Evaluation

Run these from the project root. The unit tests use temporary databases. The other commands need a running server and create disposable evaluation accounts. The MCP check places and cancels one simulated order.

```sh
python -m unittest discover -s tests -v
python scripts/mcp_check.py http://localhost:8081
python evaluate.py http://localhost:8081
```

The 11 regression tests cover identity isolation, concurrent approvals, expiry, replay, price thresholds, profile changes, lifecycle, menu filters, group permissions, meal periods and multi-turn edits. The official Python MCP client checks the input and output schemas and calls all eight tools.

The intent evaluation creates a fresh account for each of the 40 supplied rows, including repeated prompts across different profiles. It measures the full first response, including streamed words, and checks the persisted cart, suggestion cards and tool trace. Results below are from a local Python 3.12 run without a model key.

| Local parser | Result |
| --- | ---: |
| Task success | 34/40 (85%) |
| Detected constraints violated | 0 |
| Mean tool calls | 1.65 |
| Mean full chat response | 357 ms |
| Model fees | ₹0 |

Six requests missed the first-turn rubric. No restaurant named Spice House 7 exists in the supplied data. Open restaurants lacked paneer biryani in Pune and chicken biryani in Delhi and Pune. Mumbai and Hyderabad had no eligible dessert under ₹150 for the supplied profiles. In each case Genie asked the user to choose a different option or adjust a limit. These remain misses.

One earlier failure came from interpreting “veg” as a required word in the dish name. That excluded vegetarian dishes such as masala dosa. Genie now applies veg as a dietary filter. The regression suite checks it alongside a spoken peanut exclusion and a subsequent milder swap.

These figures cover first-turn outcomes and selected constraints, including profile diet, labelled allergens, expected total caps and premature checkout. They do not establish free-form language accuracy or allergy safety.

See [architecture](ARCHITECTURE.md) for the trust boundaries and limitations.
