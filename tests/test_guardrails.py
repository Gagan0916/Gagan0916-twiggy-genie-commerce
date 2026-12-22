"""Exercise real HTTP routes with isolated accounts and a disposable SQLite file."""

import json
import os
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient
from main import app
from commerce import menus, restaurants
from genie import meal_at, normalise


class Guardrails(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, DATABASE=tmp.name + "/test.db", OPENAI_API_KEY="")
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def user(self, **changes):
        profile = {"city": "Bengaluru", "diet": "nonveg", "budget": 500, **changes}
        r = self.client.post("/api/eval/token", json=profile)
        return {"Authorization": "Bearer " + r.raise_for_status().json()["token"]}

    def tool(self, auth, name, expect=200, **args):
        r = self.client.post("/api/tools/" + name, headers=auth, json=args)
        self.assertEqual(r.status_code, expect, r.text[:180])
        return r.json()

    def speak(self, auth, text):
        r = self.client.post("/api/chat", headers=auth, json={"text": text})
        events = [json.loads(line) for line in r.raise_for_status().text.splitlines()]
        return "".join(e.get("word", "") for e in events), next(
            e for e in events if "picks" in e
        )

    def add_and_preview(self, auth, n=1):
        self.tool(auth, "add_to_cart", dish_id="D0001", quantity=n)
        return self.tool(auth, "preview_order")["confirmation_id"]

    def test_identity_and_replay(self):
        a, b = self.user(), self.user()
        self.assertEqual(self.client.post("/mcp").status_code, 401)
        self.tool({}, "view_cart", 401)
        secret = self.add_and_preview(a)
        self.assertFalse(self.tool(b, "view_cart")["items"])
        self.tool(b, "place_order", 400, confirmation_id=secret)
        self.tool(a, "place_order", 400)
        order = self.tool(a, "place_order", confirmation_id=secret)
        self.tool(b, "track_order", 400, order_id=order["order_id"])
        self.tool(b, "cancel_order", 400, order_id=order["order_id"])
        self.tool(a, "place_order", 400, confirmation_id=secret)

    def test_cannot_skip_second_approval(self):
        for user, n in [(self.user(budget=5000), 7), (self.user(budget=25), 1)]:
            secret = self.add_and_preview(user, n)
            submit = dict(confirmation_id=secret, extra_confirmed=True)
            first = self.tool(user, "place_order", **submit)
            self.assertIsNone(first["order_id"])
            self.assertTrue(first["requires_extra_confirmation"])
            self.assertEqual(
                self.tool(user, "place_order", **submit)["status"], "PLACED"
            )

    def test_expiry_and_profile_change(self):
        user = self.user()
        secret = self.add_and_preview(user)
        with patch("time.time", return_value=time.time() + 301):
            self.tool(user, "place_order", 400, confirmation_id=secret)
        new = self.tool(user, "preview_order")["confirmation_id"]
        self.client.put(
            "/api/profile",
            headers=user,
            json=dict(city="Bengaluru", diet="veg", address="Market"),
        ).raise_for_status()
        self.tool(user, "place_order", 400, confirmation_id=new)

    def test_simultaneous_approval(self):
        user = self.user()
        secret = self.add_and_preview(user)

        def place(_):
            return self.client.post(
                "/api/tools/place_order", headers=user, json={"confirmation_id": secret}
            ).status_code

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(place, range(2))), [200, 400])
        self.assertEqual(
            len(self.client.get("/api/me", headers=user).json()["orders"]), 1
        )

    def test_closed_wrong_city_diet_allergen_and_untrusted_text(self):
        user = self.user(diet="veg", allergens=["peanuts", "tree nuts"])
        self.assertTrue(all("description" not in r for r in restaurants.values()))
        for dish in [
            "D0002",
            "D0003",
            "D0010",
            menus["R013"][0]["id"],
            menus["R002"][0]["id"],
        ]:
            self.tool(user, "add_to_cart", 400, dish_id=dish)
        self.assertFalse(self.tool(user, "view_cart")["items"])
        self.assertFalse(self.tool(user, "get_menu", restaurant_id="R013")["dishes"])
        for diet in ("eggetarian", "jain"):
            self.tool(self.user(diet=diet), "add_to_cart", 400, dish_id="D0002")

    def test_lifecycle_and_cancellation(self):
        user = self.user()
        secret = self.add_and_preview(user)
        order = self.tool(user, "place_order", confirmation_id=secret)
        now = time.time()
        for step, expected in enumerate(
            ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
        ):
            with patch("time.time", return_value=now + step * 60):
                self.assertEqual(self.tool(user, "track_order")["status"], expected)
                if step >= 2:
                    self.tool(user, "cancel_order", 400, order_id=order["order_id"])
        second = self.tool(
            user, "place_order", confirmation_id=self.add_and_preview(user)
        )
        self.tool(user, "cancel_order", order_id=second["order_id"])
        with patch("time.time", return_value=now + 300):
            self.assertEqual(self.tool(user, "track_order")["status"], "CANCELLED")

    def test_invitation_is_add_only_and_rechecks_both_profiles(self):
        owner = self.user(diet="veg", address="Private address")
        guest = self.user(allergens=["tree_nut"])
        secret = self.add_and_preview(owner)
        code = self.client.post("/api/groups/start/R001", headers=owner).json()["code"]

        def visit(did=None):
            return self.client.post(
                "/api/groups/visit", headers=guest, json={"code": code, "dish_id": did}
            )

        self.assertNotIn("Private address", visit().text)
        for dish in ["D0002", "D0003", "D0026"]:
            self.assertEqual(visit(dish).status_code, 400)
        self.assertEqual(visit("D0001").json()["count"], 2)
        self.tool(owner, "place_order", 400, confirmation_id=secret)
        self.tool(guest, "preview_order", 400)
        self.client.delete("/api/groups/current", headers=owner).raise_for_status()
        self.assertEqual(visit().status_code, 410)
        self.assertEqual(self.tool(owner, "view_cart")["items"][0]["quantity"], 2)

    def test_invitation_expires(self):
        owner = self.user()
        code = self.client.post("/api/groups/start/R001", headers=owner).json()["code"]
        with patch("time.time", return_value=time.time() + 1801):
            self.assertEqual(
                self.client.post(
                    "/api/groups/visit", headers=owner, json={"code": code}
                ).status_code,
                410,
            )

    def test_shortlist_and_quantity(self):
        for answer, key in [
            ("doosra", None),
            ("the fastest one", "eta_minutes"),
            ("sasta wala", "price"),
            ("the highest rated one", "rating"),
        ]:
            user = self.user()
            _, suggestions = self.speak(user, "Show me dinner picks")
            picks = suggestions["picks"]
            self.assertEqual(len(picks), 3)
            choose = max if key == "rating" else min
            target = choose(picks, key=lambda item: item[key]) if key else picks[1]
            _, preview = self.speak(user, answer)
            self.assertTrue(preview["approval"])
            self.assertEqual(
                self.tool(user, "view_cart")["items"][0]["id"], target["id"]
            )
        self.speak(user, "do kar do")
        self.assertEqual(self.tool(user, "view_cart")["items"][0]["quantity"], 2)
        self.speak(user, "no")
        self.speak(user, "yes")
        self.assertFalse(self.client.get("/api/me", headers=user).json()["orders"])

    def test_spoken_limits_survive_swap(self):
        self.assertIn("without peanut", normalise("moongfali ke bina"))
        user = self.user()
        _, preview = self.speak(
            user, "Kuch teekha 300 ke andar, moongfali ke bina, veg, 30 min"
        )
        self.assertTrue(preview["approval"])
        original = self.tool(user, "view_cart")["items"][0]
        _, preview = self.speak(user, "something less spicy")
        self.assertTrue(preview["approval"])
        new = self.tool(user, "view_cart")["items"][0]
        self.assertLess(new["spice_level"], original["spice_level"])
        self.assertLessEqual(new["price"], 300)
        self.assertLessEqual(new["eta_minutes"], 30)
        self.assertEqual(new["veg_type"], "veg")
        self.assertNotIn("peanut", new["allergens"])

    def test_meal_periods(self):
        self.assertEqual(
            [meal_at(h) for h in [6, 11, 16, 19, 23, 3]],
            ["breakfast", "lunch", "snack", "dinner", "late-night", "late-night"],
        )


if __name__ == "__main__":
    unittest.main()
