"""Exercise the eight tools with MCP Inspector's CLI against a local demo server."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import httpx


def verify(base):
    if urlsplit(base).hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Run this simulated checkout against a local demo server.")
    with TemporaryDirectory() as directory, httpx.Client(
        base_url=base, timeout=45
    ) as client:
        config = Path(directory) / "mcp.json"
        (Path(directory) / ".mcp-inspector" / "storage").mkdir(parents=True)

        def account():
            return (
                client.post(
                    "/api/eval/token",
                    json=dict(
                        city="Bengaluru",
                        diet="veg",
                        allergens=["peanut"],
                        address="Demo Road",
                        budget=5000,
                    ),
                )
                .raise_for_status()
                .json()["token"]
            )

        def connect(token):
            config.write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "twiggy": {
                                "type": "http",
                                "url": base + "/mcp",
                                "headers": {"Authorization": "Bearer " + token},
                            }
                        }
                    }
                )
            )

        def invoke(*args):
            proc = subprocess.run(
                [
                    os.getenv("MCP_INSPECTOR", "mcp-inspector"),
                    "--cli",
                    "--config",
                    str(config),
                    "--server",
                    "twiggy",
                    "--method",
                    *args,
                ],
                capture_output=True,
                text=True,
                timeout=60,
                env={**os.environ, "HOME": directory},
            )
            if proc.returncode and not proc.stdout:
                raise RuntimeError(
                    f"Inspector exited with {proc.returncode} during {args[0]}. Check the server URL and Inspector version."
                )
            return json.loads(proc.stdout)

        def call(name, **args):
            options = ["tools/call", "--tool-name", name]
            for key, value in args.items():
                options.extend(
                    [
                        "--tool-arg",
                        f"{key}={json.dumps(value) if not isinstance(value,str) else value}",
                    ]
                )
            result = invoke(*options)
            if result.get("isError"):
                raise RuntimeError(f"Inspector reported a tool error for {name}")
            return result["structuredContent"]

        owner = account()
        connect(owner)
        listing = invoke("tools/list")["tools"]
        assert len(listing) == 8 and all(
            t["inputSchema"] and t["outputSchema"] for t in listing
        )
        print("Inspector found eight tools with both schemas.")
        matches = call(
            "search_restaurants", query="Mysore Masala Dosa", veg=True, min_rating=4
        )
        row = next(r for r in matches["restaurants"] if r["id"] == "R001")
        dish = next(
            d
            for d in call("get_menu", restaurant_id=row["id"])["dishes"]
            if d["id"] == "D0001"
        )
        assert (
            call("add_to_cart", dish_id=dish["id"], quantity=7)["total"]
            == dish["price"] * 7
        )
        connect(account())
        assert not call("view_cart")["items"]
        connect(owner)
        cart = call("view_cart")
        preview = call("preview_order")
        assert (
            preview["checkout"] == "demo" and preview["total"] == cart["total"] > 2000
        )
        cid = preview["confirmation_id"]
        challenge = call("place_order", confirmation_id=cid)
        assert challenge["requires_extra_confirmation"] and not challenge["order_id"]
        order = call("place_order", confirmation_id=cid, extra_confirmed=True)
        assert order["order_id"] and order["status"] == "PLACED"
        assert (
            call("track_order", order_id=order["order_id"])["order_id"]
            == order["order_id"]
        )
        assert call("cancel_order", order_id=order["order_id"])["status"] == "CANCELLED"
        print(
            "Inspector passed search, menu, isolated carts, preview, two approvals, tracking and cancellation."
        )


if __name__ == "__main__":
    verify(sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8081")
