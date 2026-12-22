# Twiggy Genie

[Open Genie](https://twiggy-genie-commerce.onrender.com) · [API documentation](https://twiggy-genie-commerce.onrender.com/docs)

The hosted MCP endpoint is `https://twiggy-genie-commerce.onrender.com/mcp`. The free service may need a minute to wake up. Use a sample address because checkout is simulated and accounts can reset on redeploy.

Find a meal, adjust portions and review a cart by chat or from a remote MCP client. The supplied catalogue covers 120 restaurants and 3,000 dishes in six Indian cities. Accounts, carts and orders are stored in SQLite. Delivery is simulated. No payment is collected or restaurant contacted.

## Ordering from the storefront

- Choose a city in the header, then search for a dish or restaurant. Filter by budget, cuisine, rating, vegetarian dishes and delivery time. Restaurant cards show the lowest available price and fastest eligible ETA, which can refer to different dishes. Open a menu to see the estimate for each dish.
- Use Filters → Diet and allergens for persistent preferences. The Veg only switch is a temporary search filter. Saved preferences are also enforced when the API adds or reorders a dish.
- Tap a heart to save a restaurant. Browse without an account or sign up from the account menu to keep your guest cart, favourites and order history in the same database. Signing in to an existing account switches to its separate history.
- Choose a dish or ask Genie to find one. Enter a sample delivery area and review the total before approving. Open My orders to track, cancel or reorder. Any reorder goes back to the cart for review.

The catalog uses local, AI-generated food illustrations and photographs. Images do not constitute ingredient information. The browser bundles Plus Jakarta Sans, Lora and Lucide icons. License notices are in static/.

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

Run `python evaluate.py http://localhost:8081` against a disposable instance. Each input creates a fresh account and streams the first chat turn, then the script checks the persisted cart and trace. The 40 rows include repeated prompts across different profiles.

| Local parser | Result |
| --- | ---: |
| Task success | 34/40 (85%) |
| Detected constraints violated | 0 |
| Mean tool calls | 1.65 |
| Mean full chat response | 455 ms |
| Model fees | ₹0 |

Six requests failed the success rubric. Pune lacks paneer biryani, Spice House 7 is absent, and two chicken biryani and two dessert requests found no eligible match. Genie asked for alternatives. Initial runs treated “food” as a required dish keyword in Jain requests. Removing that generic keyword let profile filters select eligible dishes. A separate correction allowed a read-only cart lookup before a clarification.

These figures cover first-turn outcomes and selected constraints, including profile diet, labelled allergens, expected total caps and premature checkout. They do not establish free-form language accuracy or allergy safety. The official Python MCP client was also used locally for tool discovery, extra approval, placement, replay rejection, tracking and cancellation.

See [architecture](ARCHITECTURE.md) for the trust boundaries and limitations.
