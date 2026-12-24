"""Disposable accounts only. Never deliver a message during testing."""

from concurrent.futures import ThreadPoolExecutor
import os
import time
import unittest
import httpx
from unittest.mock import patch
from storage import db
from commerce import digest
import test_storefront as fixtures


class Recovery(unittest.TestCase):
    setUp = fixtures.Storefront.setUp
    new_guest = fixtures.Storefront.new_guest
    tool = fixtures.Storefront.tool
    preview = fixtures.Storefront.preview
    state = fixtures.Storefront.state

    def register(self):
        result = (
            self.c.post("/api/register", headers=self.guest, json=fixtures.LOGIN)
            .raise_for_status()
            .json()
        )
        self.guest = {"Authorization": "Bearer " + result["token"]}

    def backup(self):
        return (
            self.c.post(
                "/api/recovery/backup",
                headers=self.guest,
                json={"password": fixtures.LOGIN["password"]},
            )
            .raise_for_status()
            .json()["code"]
        )

    def reset(self, code):
        return self.c.post(
            "/api/recovery/reset",
            json={"token": code, "password": "different-account-secret"},
        )

    @patch.dict(
        os.environ, RESEND_API_KEY="fixture", RECOVERY_FROM="reset@example.test"
    )
    @patch("recovery.httpx.post")
    def test_mail_transport_and_failed_delivery(self, post):
        self.register()
        address = {"email": fixtures.LOGIN["email"]}
        post.side_effect = httpx.ConnectTimeout("fixture")
        first = self.c.post("/api/recovery/request", json=address)
        self.assertEqual(first.status_code, 202)
        with db() as c:
            self.assertFalse(c.execute("SELECT 1 FROM recovery_credentials").fetchone())
        post.side_effect = None
        post.return_value = httpx.Response(
            200, request=httpx.Request("POST", "https://api.resend.com/emails")
        )
        response = self.c.post(
            "/api/recovery/request",
            json=address,
            headers={"Host": "other.example.test"},
        )
        self.assertEqual(first.json(), response.json())
        self.assertEqual(post.call_args.args[0], "https://api.resend.com/emails")
        message = post.call_args.kwargs["json"]
        self.assertEqual(message["to"], [address["email"]])
        self.assertIn("https://example.test/#reset=", message["text"])
        self.assertNotIn("other.example.test", message["text"])
        self.assertNotIn("#reset=", response.text)

    @patch.dict(
        os.environ,
        RESEND_API_KEY="fixture",
        RECOVERY_FROM="Twiggy <reset@example.test>",
    )
    @patch("recovery.deliver")
    def test_neutral_response_expiry_revocation(self, deliver):
        self.register()
        second = self.c.post("/api/login", json=fixtures.LOGIN).json()["token"]
        self.tool("place_order", **self.preview())
        old = self.preview()
        backup = self.backup()

        def request(email):
            return self.c.post("/api/recovery/request", json={"email": email})

        unknown = request("unknown@example.test")
        deliver.assert_not_called()
        response = request(fixtures.LOGIN["email"])
        self.assertEqual(unknown.json(), response.json())
        self.assertEqual(response.status_code, 202)
        request(fixtures.LOGIN["email"])
        deliver.assert_called_once()
        address, raw = deliver.call_args.args
        self.assertEqual(address, fixtures.LOGIN["email"])
        self.assertNotIn(raw, response.text)
        with db() as c:
            self.assertEqual(
                c.execute(
                    "SELECT token_hash FROM recovery_credentials WHERE kind='email'"
                ).fetchone()[0],
                digest(raw),
            )
        with patch("recovery.time.time", return_value=time.time() + 901):
            self.assertEqual(self.reset(raw).status_code, 400)
        self.reset(raw).raise_for_status()
        self.assertEqual(self.reset(raw).status_code, 400)
        self.assertEqual(self.reset(backup).status_code, 400)
        for headers in [self.guest, {"Authorization": "Bearer " + second}]:
            self.assertEqual(self.c.get("/api/me", headers=headers).status_code, 401)
        self.assertEqual(
            self.c.post("/api/login", json=fixtures.LOGIN).status_code, 401
        )
        self.guest = {
            "Authorization": "Bearer "
            + self.c.post(
                "/api/login",
                json={**fixtures.LOGIN, "password": "different-account-secret"},
            )
            .raise_for_status()
            .json()["token"]
        }
        self.tool("place_order", status=400, **old)
        self.assertEqual(len(self.state()["orders"]), 1)
        self.assertTrue(self.state()["cart"]["items"])

    @patch.dict(os.environ, RESEND_API_KEY="")
    def test_backup_rotation_and_single_use(self):
        self.assertEqual(
            self.c.post(
                "/api/recovery/request", json={"email": fixtures.LOGIN["email"]}
            ).status_code,
            503,
        )

        def denied():
            response = self.c.post(
                "/api/recovery/backup",
                headers=self.guest,
                json={"password": "different-account-secret"},
            )
            self.assertEqual(response.status_code, 403)

        denied()
        self.register()
        denied()
        old, self_code = self.backup(), self.backup()
        self.assertEqual(self.reset(old).status_code, 400)
        with ThreadPoolExecutor(2) as workers:
            statuses = sorted(
                workers.map(lambda _: self.reset(self_code).status_code, range(2))
            )
        self.assertEqual(statuses, [200, 400])
