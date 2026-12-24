"""Exercise browser redirects on an isolated local server with the network boundary mocked."""

import os
import threading
import uvicorn
import time
from unittest.mock import patch
from playwright.sync_api import sync_playwright
from pathlib import Path
import sys
import shutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from main import app
from tempfile import TemporaryDirectory

BASE = "http://127.0.0.1:3117"
rows = {}


def provider(method, path="", **kwargs):
    if method == "POST":
        data = kwargs["data"]
        sid = "cs_test_" + str(len(rows) + 1)
        rows["/" + sid] = dict(
            id=sid,
            livemode=False,
            client_reference_id=data["client_reference_id"],
            mode="payment",
            currency="inr",
            amount_total=int(data["line_items[0][price_data][unit_amount]"]),
            payment_status="paid",
            status="complete",
            url="https://checkout.stripe.com/c/pay/" + sid,
        )
        return rows["/" + sid]
    return rows[path]


with TemporaryDirectory() as temp, patch.dict(
    os.environ,
    APP_ENV="test",
    DATABASE_URL="",
    DATABASE=temp + "/test.db",
    CHECKOUT_MODE="stripe_test",
    STRIPE_SECRET_KEY="sk_test_dummy",
    PUBLIC_BASE_URL=BASE,
), patch("payments.stripe", side_effect=provider):
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=3117, log_level="warning")
    )
    thr = threading.Thread(target=server.run, daemon=True)
    thr.start()
    for _ in range(200):
        if server.started:
            break
        time.sleep(0.05)
    assert server.started, "Could not launch the temporary test server"
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=shutil.which("chromium"))
        p = b.new_page()
        p.set_default_timeout(12000)
        p.on("pageerror", lambda e: print(e))
        p.route(
            "https://checkout.stripe.com/**",
            lambda r: r.fulfill(
                content_type="text/html",
                body=f'<a href="{BASE}/#checkout-return">Return</a><a href="{BASE}/#checkout-cancel">Cancel</a>',
            ),
        )
        p.goto(BASE + "/#login")
        p.click(".guestContinue")
        p.wait_for_selector(".restaurant")
        p.click("#location")
        p.fill("[name=address]", "Sample landmark")
        p.click("[form=prefForm]")
        p.wait_for_selector("dialog", state="hidden")
        p.click("#compare")
        p.locator("dialog .mealTile").first.click()
        p.locator(".dish .add").first.click()
        p.wait_for_selector(".stepper")
        p.keyboard.press("Escape")
        p.locator("[data-act=cart]:visible").first.click()
        for action in ["Cancel", "Return"]:
            p.click("[data-act=preview]")
            p.click("[data-act=place]")
            p.get_by_text(action, exact=True).click()
            if action == "Cancel":
                p.wait_for_selector(".cart .guestInfo")
        assert p.inner_text(".order .verified") == "Stripe test payment verified"
        assert p.locator(".order").count() == 1
        print("Mock checkout cancellation and return passed")
        b.close()
    server.should_exit = True
    thr.join(3)
