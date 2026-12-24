"""Storefront integration tests with isolated storage and fake Stripe responses."""

import os
import tempfile
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from main import app

PROFILE = {"city": "Bengaluru", "diet": "nonveg", "address": "Market Street"}
LOGIN = {"email": "guest@example.test", "password": "temporary test account"}


class Storefront(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(
            os.environ,
            APP_ENV="test",
            DATABASE_URL="",
            DATABASE=tmp.name + "/test.db",
            CHECKOUT_MODE="demo",
            STRIPE_SECRET_KEY="sk_test_fixture",
            PUBLIC_BASE_URL="https://example.test",
        )
        env.start()
        self.addCleanup(env.stop)
        self.c = TestClient(app, base_url="https://example.test")
        self.addCleanup(self.c.close)
        self.guest = self.new_guest()

    def new_guest(self, **changes):
        token = self.c.post("/api/guest", json={**PROFILE, **changes}).json()["token"]
        return {"Authorization": "Bearer " + token}

    def tool(self, name, status=200, **body):
        out = self.c.post("/api/tools/" + name, headers=self.guest, json=body)
        self.assertEqual(out.status_code, status, out.text[:180])
        return out.json()

    def preview(self, count=1):
        self.tool("add_to_cart", dish_id="D0001", quantity=count)
        return {"confirmation_id": self.tool("preview_order")["confirmation_id"]}

    def state(self):
        return self.c.get("/api/me", headers=self.guest).json()

    def test_entry_points_and_cities(self):
        for route in ("/", "/index.html", "/index.html?share=1"):
            self.assertEqual(self.c.get(route).status_code, 200)
            self.assertEqual(self.c.head(route).status_code, 200)
        self.assertEqual(self.c.get("/api/me").status_code, 401)
        cities = self.c.get("/api/cities").json()
        self.assertEqual(len(cities), 36)
        ids = set()
        for city in cities:
            menus = self.c.get("/api/catalog", params={"city": city}).json()[
                "restaurants"
            ]
            self.assertTrue(menus)
            for r in menus:
                self.assertEqual(r["city"], city)
                self.assertNotIn(r["id"], ids)
                ids.add(r["id"])
                self.assertTrue(r["matches"])
        self.guest = self.new_guest(city="Vijayawada")
        self.tool("add_to_cart", status=400, dish_id="D0001")
        dish = self.tool("search_restaurants")["restaurants"][0]["matches"][0]
        self.tool("add_to_cart", dish_id=dish["id"])

    def test_address_edit_invalidates_approval(self):
        old = self.preview()
        for pin in ["123", "012345", "hello!"]:
            self.assertEqual(
                self.c.put(
                    "/api/profile", json={**PROFILE, "pin": pin}, headers=self.guest
                ).status_code,
                422,
            )
        self.c.put(
            "/api/profile",
            headers=self.guest,
            json={**PROFILE, "locality": "Park", "pin": "560001"},
        ).raise_for_status()
        self.tool("place_order", status=400, **old)
        self.assertEqual(self.state()["cart"]["address"], "Market Street, Park, 560001")
        current = self.tool("preview_order")
        order = self.tool("place_order", confirmation_id=current["confirmation_id"])
        self.assertEqual(order["payment_status"], "demo")
        self.assertEqual(self.state()["orders"][0]["address"], current["address"])

    def test_missing_address_guest_and_registered(self):
        self.guest = self.new_guest(address="   ")
        self.tool("place_order", status=400, **self.preview())
        reg = self.c.post("/api/register", headers=self.guest, json=LOGIN)
        self.guest = {"Authorization": "Bearer " + reg.json()["token"]}
        self.tool("place_order", status=400, **self.preview())

    def test_remember_and_upgrade(self):
        headers = {"X-Twiggy-Resume": "1"}
        path = "/api/guest/resume"
        self.assertIsNone(self.c.post(path, headers=headers).json()["token"])
        self.tool("place_order", **self.preview())
        cookie = self.c.put("/api/guest/remember?enabled=true", headers=self.guest)
        self.assertIn("HttpOnly", cookie.headers["set-cookie"])
        self.assertIn("Secure", cookie.headers["set-cookie"])
        self.assertEqual(self.c.post(path).status_code, 403)
        raw = self.c.post(path, headers=headers).json()["token"]
        self.assertEqual("Bearer " + raw, self.guest["Authorization"])
        self.c.post("/api/register", headers=self.guest, json=LOGIN).raise_for_status()
        self.assertIsNone(self.c.post(path, headers=headers).json()["token"])
        self.assertEqual(self.c.get("/api/me", headers=self.guest).status_code, 401)
        login = self.c.post("/api/login", json=LOGIN).json()
        self.guest = {"Authorization": "Bearer " + login["token"]}
        self.assertEqual(len(self.state()["orders"]), 1)
        self.assertFalse(self.state()["guest"])

    def checkout(self, action, body, expected=200):
        r = self.c.post("/api/checkout/" + action, headers=self.guest, json=body)
        self.assertEqual(r.status_code, expected, r.text[:140])
        return r.json()

    @staticmethod
    def response(**fields):
        return httpx.Response(
            200, json=fields, request=httpx.Request("GET", "https://example.test")
        )

    def begin(self, request):
        os.environ["CHECKOUT_MODE"] = "stripe_test"
        body = self.preview(count=2)
        self.checkout("start", body, 409)
        self.assertFalse(self.tool("place_order", **body)["approved"])
        self.checkout("start", body, 409)
        final = self.tool("place_order", extra_confirmed=True, **body)
        self.assertTrue(final["approved"])
        self.assertFalse(self.state()["orders"])
        request.assert_not_called()
        session = dict(
            id="cs_test_1", livemode=False, url="https://checkout.stripe.com/c/pay/test"
        )
        request.return_value = self.response(**session)
        self.checkout("start", body)
        data = request.call_args.kwargs["data"]
        self.assertEqual(data["line_items[0][price_data][unit_amount]"], "68600")
        session.update(
            mode="payment",
            currency="inr",
            amount_total=68600,
            status="complete",
            client_reference_id=data["client_reference_id"],
            payment_status="paid",
        )
        return body, session

    @patch("payments.httpx.request")
    def test_payment_binding_replay_and_guards(self, request):
        body, session = self.begin(request)
        owner = self.guest
        self.guest = self.new_guest()
        self.checkout("verify", body, 409)
        self.guest = owner
        self.checkout("verify", {**body, "paid": True}, 422)
        for key, value in [
            ("payment_status", "unpaid"),
            ("currency", "usd"),
            ("amount_total", 1),
            ("id", "cs_test_other"),
            ("client_reference_id", "other"),
            ("status", "open"),
            ("livemode", True),
        ]:
            request.return_value = self.response(**{**session, key: value})
            self.checkout("verify", body, 502 if key == "livemode" else 409)
            self.assertFalse(self.state()["orders"])
        request.return_value = self.response(**session)
        order = self.checkout("verify", body)
        self.assertEqual(self.checkout("verify", body), order)
        self.assertEqual(len(self.state()["orders"]), 1)
        self.assertEqual(self.state()["orders"][0]["payment_status"], "test_verified")

    @patch("payments.httpx.request")
    def test_changed_cart_or_wrong_key_blocks_checkout(self, request):
        body, session = self.begin(request)
        request.return_value = self.response(**session)
        with patch.dict(os.environ, STRIPE_SECRET_KEY="sk_live_rejected"):
            self.checkout("verify", body, 503)
        self.tool("add_to_cart", dish_id="D0001")
        self.checkout("verify", body, 409)
        self.assertFalse(self.state()["orders"])

    def notification(self, session, valid=True):
        import hmac, json, time

        os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_fixture"
        content = json.dumps(
            {
                "id": "evt_fixture",
                "object": "event",
                "type": "checkout.session.completed",
                "livemode": False,
                "data": {"object": {**session, "object": "checkout.session"}},
            }
        ).encode()
        ts = str(int(time.time()))
        signature = hmac.digest(
            b"whsec_fixture", ts.encode() + b"." + content, "sha256"
        ).hex()
        return self.c.post(
            "/api/checkout/webhook",
            content=content,
            headers={
                "Stripe-Signature": "t="
                + ts
                + ",v1="
                + (signature if valid else "invalid"),
                "Content-Type": "application/json",
            },
        )

    @patch("payments.httpx.request")
    def test_signed_webhook_and_browser_return_share_one_order(self, request):
        body, session = self.begin(request)
        request.reset_mock()
        self.assertEqual(self.notification(session, False).status_code, 400)
        request.assert_not_called()
        request.return_value = self.response(**{**session, "amount_total": 1})
        self.assertEqual(self.notification(session).status_code, 409)
        self.assertFalse(self.state()["orders"])
        request.return_value = self.response(**session)
        self.notification(session).raise_for_status()
        oid = self.state()["orders"][0]["order_id"]
        request.reset_mock()
        self.notification(session).raise_for_status()
        self.assertEqual(self.checkout("verify", body)["order_id"], oid)
        request.assert_not_called()
        self.assertEqual(len(self.state()["orders"]), 1)

    @patch("payments.httpx.request")
    def test_paid_expired_preview_requires_manual_review(self, request):
        import time

        body, session = self.begin(request)
        request.return_value = self.response(**session)
        with patch("commerce.time.time", return_value=time.time() + 301):
            self.notification(session).raise_for_status()
        self.checkout("verify", body, 409)
        self.assertFalse(self.state()["orders"])
        self.assertEqual(self.state()["payment_reviews"][0]["amount"], 68600)
        self.guest = self.new_guest()
        self.assertFalse(self.state()["payment_reviews"])

    def test_live_settings_require_matching_secrets_and_storage(self):
        import payments
        from fastapi import HTTPException

        with patch.dict(
            os.environ,
            APP_ENV="production",
            CHECKOUT_MODE="stripe_live",
            DATABASE_URL="postgresql://example.test/store",
            STRIPE_WEBHOOK_SECRET="",
        ):
            with self.assertRaises(HTTPException):
                payments.settings()
            os.environ["STRIPE_SECRET_KEY"] = "sk_live_fixture"
            with self.assertRaises(HTTPException):
                payments.settings()
            os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_fixture"
            self.assertEqual(payments.settings()[1], "https://example.test")
            os.environ["PUBLIC_BASE_URL"] = "http://localhost"
            with self.assertRaises(HTTPException):
                payments.settings()
