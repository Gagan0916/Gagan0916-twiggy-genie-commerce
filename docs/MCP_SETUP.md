# Connect a judge or MCP client

Use the direct HTTPS backend `https://twiggy-genie-commerce.onrender.com` for the existing public release. Use `http://127.0.0.1:8081` for this development build. The Vercel proxy is optional. A bearer issued by a previously deployed backend cannot authenticate against a fresh local database.

```sh
BASE=http://127.0.0.1:8081
curl -fsS "$BASE/api/eval/token" \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

The only returned property is `token`. Keep its value private. Each request creates a different user. No cookie, email, extra evaluator secret or address is required. Supported diets are veg, nonveg, jain and eggetarian. Without coordinates the [simulation centres](../ARCHITECTURE.md) apply. Regular and guest checkout require an address.

## Inspector

Run `npx --yes @modelcontextprotocol/inspector@2.20.0`. Select Streamable HTTP and enter the base URL plus `/mcp` without a trailing slash. Add `Authorization` with the value `Bearer <token>` in Headers. Click Connect and then List Tools. Keep the terminal, configuration and token private. Use a separate account to verify isolation.

Step | Tool | Arguments
---|---|---
1 | search_restaurants | `{"query":"Mysore Masala Dosa","veg":true}`
2 | get_menu | `{"restaurant_id":"R001"}`
3 | add_to_cart | `{"dish_id":"D0001","quantity":1}`
4 | view_cart | `{}`
5 | preview_order | `{}`
6 | place_order | `{"confirmation_id":"<from step 5>"}` after showing the preview and obtaining approval
7 | track_order | `{"order_id":"<returned order_id>"}`
8 | cancel_order | Same ID within the first 120 seconds

A single D0001 costs ₹343. To demonstrate the extra confirmation, use seven portions and an account budget of ₹5,000. Show the first preview, ask, and call place_order without extra_confirmed. With no order_id and an extra confirmation request, show the warning and ask again. Only after that second response call with the same ID and `"extra_confirmed":true`. In chat, use “yes” then “confirm total”. Never invent an ID or echo it to the user.

The development branch also advertises search_dishes, get_dish, get_restaurant, get_profile, get_favourites, get_order_history, update_cart, remove_from_cart, clear_cart and reorder. Profile writes stay on authenticated REST so the planner cannot relax protections. The tools use typed arguments and structured Pydantic results. Restaurant filters include city, cuisine, dish_name, restaurant_name, veg, veg_type, diet, exclude_allergens, min_price, max_price, min_rating, min_spice, max_spice, max_eta, max_distance_km and within_budget. The city must match the delivery profile. Prices are per portion. Search excludes closed venues. A restaurant name alone never puts unrelated meals in its dish matches.

## Reproduce locally

From a second terminal with the Python environment active and a fresh local server in demo mode, run the following commands.

```sh
python scripts/mcp_check.py http://127.0.0.1:8081
npm exec --yes --package=@modelcontextprotocol/inspector@2.20.0 -- python scripts/inspector_check.py http://127.0.0.1:8081
```

If installed separately, set MCP_INSPECTOR to the full path of mcp-inspector. The branch scripts check all 18 schemas. The older public release lists eight and requires a separate compatibility check. Both verification clients initialize the official protocol. Inspector checks isolated accounts and a ₹2,401 order. The SDK script checks bearer rejection, missing, superseded, invalid and consumed IDs, repeated pre-approvals, tracking and cancellation. Neither script is a REST substitute for MCP. Claude Desktop and Cursor were not run.
