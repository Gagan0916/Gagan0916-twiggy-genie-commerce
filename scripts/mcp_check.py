"""Check discovery and ordering against a demo server with the official MCP client."""

import asyncio
import sys
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


async def verify(session):
    await session.initialize()
    listed = (await session.list_tools()).tools
    assert {t.name for t in listed} == TOOLS | {
        "get_profile",
        "get_dish",
        "get_restaurant",
        "search_dishes",
        "clear_cart",
        "update_cart",
        "remove_from_cart",
        "get_order_history",
        "reorder",
        "get_favourites",
    }
    assert all(t.inputSchema and t.outputSchema for t in listed)
    print("Discovered 18 tools with input and output schemas.")

    async def call(name, **args):
        result = await session.call_tool(name, args)
        if result.isError:
            raise RuntimeError(f"{name} rejected the request")
        return result.structuredContent

    timed = await call("search_dishes", query="dosa within 30 minutes under ₹300")
    priced = await call("search_dishes", query="dosa under ₹300 within 30 mins")
    assert timed["dishes"] and timed["dishes"] == priced["dishes"]
    assert all(d["price"] < 300 and d["eta_minutes"] <= 30 for d in timed["dishes"])
    assert not (await call("search_dishes", query="dosa within 30 min under ₹200"))[
        "dishes"
    ]
    print("Combined price and delivery limits passed in both search orders.")

    results = await call("search_restaurants", query="Mysore Masala Dosa", veg=True)
    restaurant = results["restaurants"][0]
    menu = await call("get_menu", restaurant_id=restaurant["id"])
    dish = restaurant["matches"][0]
    assert dish["id"] in {d["id"] for d in menu["dishes"]}
    await call("add_to_cart", dish_id=dish["id"])
    assert (await call("view_cart"))["total"] == dish["price"]
    assert (await session.call_tool("place_order", {})).isError
    assert (
        await session.call_tool("place_order", {"confirmation_id": "not-a-preview"})
    ).isError
    previous = (await call("preview_order"))["confirmation_id"]
    token = (await call("preview_order"))["confirmation_id"]
    assert (
        await session.call_tool("place_order", {"confirmation_id": previous})
    ).isError
    submit = dict(confirmation_id=token, extra_confirmed=True)
    challenge = await call("place_order", **submit)
    assert challenge["requires_extra_confirmation"] and not challenge["order_id"]
    assert not (await call("place_order", **submit))["order_id"]
    assert not (await call("place_order", confirmation_id=token))["order_id"]
    placed = await call("place_order", **submit)
    assert placed["status"] == "PLACED"
    assert (await session.call_tool("place_order", submit)).isError
    assert (await call("track_order"))["order_id"] == placed["order_id"]
    cancelled = await call("cancel_order", order_id=placed["order_id"])
    assert cancelled["status"] == "CANCELLED"
    print(
        "Passed search, menu, cart, double approval, replay rejection, tracking and cancellation."
    )


async def main(base):
    async with httpx.AsyncClient(timeout=90, base_url=base) as client:
        assert (await client.post("/mcp")).status_code == 401
        profile = dict(city="Bengaluru", diet="veg", allergens=["peanut"], budget=1)
        response = await client.post("/api/eval/token", json=profile)
        client.headers["Authorization"] = (
            "Bearer " + response.raise_for_status().json()["token"]
        )
        async with streamable_http_client(base + "/mcp", http_client=client) as (
            read,
            write,
            _,
        ):
            async with ClientSession(read, write) as session:
                await verify(session)


if __name__ == "__main__":
    asyncio.run(
        main(sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8081")
    )
