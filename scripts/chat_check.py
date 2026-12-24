"""Verify streamed replies, an explicit approval, live SSE and memory on a local demo server."""

import shutil
import sys
from urllib.parse import urlsplit

import httpx
from playwright.sync_api import sync_playwright, expect


def check(base):
    if urlsplit(base).hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Use a disposable local demo server.")
    with httpx.Client(base_url=base, timeout=30) as client, sync_playwright() as pw:
        token = (
            client.post(
                "/api/eval/token",
                json={
                    "city": "Bengaluru",
                    "diet": "veg",
                    "allergens": ["peanut"],
                    "address": "Demo Road",
                    "budget": 5000,
                },
            )
            .raise_for_status()
            .json()["token"]
        )
        client.headers["Authorization"] = "Bearer " + token

        def state():
            return client.get("/api/me").raise_for_status().json()

        def orders():
            return state()["orders"]

        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        p = browser.new_page(viewport={"width": 390, "height": 844})
        p.set_default_timeout(20000)
        expect.set_options(timeout=20000)
        errors = []
        p.on("pageerror", lambda e: errors.append(e))
        p.add_init_script("sessionStorage.setItem('twiggy-session', '" + token + "')")
        p.goto(base)
        p.wait_for_selector(".restaurant")
        p.click(".hero [data-act=chat]")

        def send(text):
            expect(p.locator("#chatForm .send")).to_be_enabled()
            p.fill("#chatText", text)
            p.press("#chatText", "Enter")

        yes = p.locator("#messages [data-id=yes]")
        send("Order something good for dinner")
        expect(p.locator("#messages .bubble").last).to_contain_text("dish or cuisine")
        expect(yes).to_be_hidden()
        assert not state()["cart"]["items"] and not orders()
        send("Order Mysore Masala Dosa")
        expect(yes).to_be_visible()
        p.click("#messages summary")
        expect(p.locator("#messages details")).to_contain_text("preview_order")
        expect(p.locator("#messages details")).to_contain_text("Reviewed cart")
        assert not orders()
        p.get_by_text("Make it two", exact=True).click()
        expect(p.locator("#messages .bubble").last).to_contain_text("2 ×")
        expect(yes).to_be_visible()
        assert not orders()
        with p.expect_response(lambda r: r.url.endswith("/api/events")) as response:
            yes.click()
        assert response.value.headers["content-type"].startswith("text/event-stream")
        usual = p.locator('#messages [data-id="My usual"]')
        expect(usual).to_be_visible()
        assert len(orders()) == 1
        print(
            "Tool trace, quantity edit, preview, explicit approval and SSE connected."
        )
        expect(p.locator("#messages .trackingUpdate").first).to_contain_text(
            "Order accepted", timeout=82000
        )
        usual.click()
        expect(yes).to_be_visible()
        expect(p.locator("#messages .bubble").last).to_contain_text("2 ×")
        assert len(orders()) == 1
        p.click("#messages [data-id=no]")
        expect(yes).to_be_hidden()
        assert not errors, errors
        print(
            "Order acceptance appeared in chat. My usual restored the previous basket for review."
        )
        send("Clear cart")
        expect(p.locator("#messages .bubble").last).to_contain_text("Cart cleared")
        expect(p.locator("#chatForm .send")).to_be_enabled()
        client.post(
            "/api/tools/add_to_cart", json={"dish_id": "D0009", "quantity": 2}
        ).raise_for_status()
        original = state()["cart"]
        send("Something less spicy")
        first = p.locator("#messages .pickOption:enabled").first
        expect(first.locator(".swapDetails")).to_contain_text("more")
        expect(yes).to_be_hidden()
        assert state()["cart"] == original
        assert p.locator("#messages").evaluate(
            "el => el.scrollWidth <= el.clientWidth + 1"
        )
        first.click()
        expect(yes).to_be_visible()
        assert state()["cart"]["total"] > original["total"]
        assert len(orders()) == 1 and not errors, errors
        print("Ambiguous dinner and higher-priced swap both waited for a choice.")
        browser.close()


if __name__ == "__main__":
    check(sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8081")
