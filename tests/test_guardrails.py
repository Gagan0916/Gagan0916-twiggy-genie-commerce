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
        env = patch.dict(
            os.environ,
            APP_ENV="test",
            DATABASE_URL="",
            DATABASE=tmp.name + "/test.db",
            OPENAI_API_KEY="",
        )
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
            self.assertIsNone(self.tool(user, "place_order", **submit)["order_id"])
            for _ in range(2):
                self.assertIsNone(
                    self.tool(user, "place_order", confirmation_id=secret)["order_id"]
                )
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

    def test_combined_filters_eta_and_zero_spice(self):
        r = restaurants["R001"]
        user = self.user(diet="Non-veg", lat=r["lat"], lng=r["lng"])
        result = self.tool(
            user,
            "search_restaurants",
            query="idli",
            cuisine="South Indian",
            veg=True,
            max_price=300,
            min_rating=4.7,
            max_eta=12,
            max_spice=0,
        )
        self.assertTrue(result["restaurants"])
        for row in result["restaurants"]:
            self.assertEqual(row["cuisine"], "South Indian")
            self.assertGreaterEqual(row["rating"], 4.7)
            for d in row["matches"]:
                self.assertEqual(d["veg_type"], "veg")
                self.assertLessEqual(d["price"], 300)
                self.assertLessEqual(d["eta_minutes"], 12)
                self.assertEqual(
                    d["eta_minutes"], d["prep_minutes"] + d["travel_minutes"]
                )
                self.assertEqual(d["spice_level"], 0)
        self.assertTrue(
            any(
                d["id"] == "D0013" and not d["travel_minutes"]
                for row in result["restaurants"]
                for d in row["matches"]
            )
        )
        menu = self.tool(self.user(), "get_menu", restaurant_id="R001")
        self.assertEqual(len(menu["dishes"]), 25)
        self.assertGreater(
            next(d["travel_minutes"] for d in menu["dishes"] if d["id"] == "D0013"), 0
        )

    def test_named_swap_preserves_other_items_and_invalidates_approval(self):
        user = self.user(budget=1500, diet="veg")
        self.tool(user, "add_to_cart", dish_id="D1201")
        self.tool(user, "add_to_cart", dish_id="D1205", quantity=2)
        before = self.tool(user, "preview_order")
        reply, meta = self.speak(user, "swap the paneer for something less spicy")
        self.assertTrue(meta["approval"], reply)
        items = self.tool(user, "view_cart")["items"]
        self.assertIn("D1201", [d["id"] for d in items])
        self.assertEqual(sum(d["quantity"] for d in items), 3)
        self.assertTrue(all(d["spice_level"] < 3 for d in items))
        self.tool(user, "place_order", 400, confirmation_id=before["confirmation_id"])
        self.assertFalse(self.client.get("/api/me", headers=user).json()["orders"])

    def test_ambiguous_or_missing_target_never_replaces_a_different_line(self):
        user = self.user()
        self.tool(user, "add_to_cart", dish_id="D0001")
        for question in (
            "swap the paneer for something less spicy",
            "dosa or noodles",
            "something nice",
        ):
            text, meta = self.speak(user, question)
            self.assertEqual(text.count("?"), 1)
            self.assertFalse(meta["approval"])
            self.assertEqual(self.tool(user, "view_cart")["items"][0]["id"], "D0001")
        self.speak(user, "yes")
        self.assertFalse(self.client.get("/api/me", headers=user).json()["orders"])

    def test_chat_double_approval_and_no_preview_no_order(self):
        user = self.user(budget=5000)
        self.speak(user, "yes")
        self.tool(user, "add_to_cart", dish_id="D0001", quantity=7)
        self.speak(user, "yes")
        self.assertFalse(self.client.get("/api/me", headers=user).json()["orders"])
        reply, meta = self.speak(user, "preview")
        self.assertTrue(meta["approval"])
        self.assertIn("₹2401", reply)
        reply, meta = self.speak(user, "yes")
        self.assertIn("confirm total", reply)
        self.assertTrue(meta["approval"])
        self.assertFalse(self.client.get("/api/me", headers=user).json()["orders"])
        reply, meta = self.speak(user, "yes")
        self.assertNotIn("placed", reply)
        reply, meta = self.speak(user, "confirm total")
        self.assertIn("placed", reply)
        self.assertFalse(meta["approval"])
        self.speak(user, "yes")
        self.assertEqual(
            len(self.client.get("/api/me", headers=user).json()["orders"]), 1
        )

    def test_usual_prefers_frequency_respects_restaurant_and_rechecks_profile(self):
        user = self.user(budget=3000)

        def buy(*ids):
            for did in ids:
                self.tool(user, "add_to_cart", dish_id=did)
            secret = self.tool(user, "preview_order")["confirmation_id"]
            return self.tool(user, "place_order", confirmation_id=secret)["order_id"]

        a = buy("D0001", "D0002")
        buy("D0002", "D0001")
        buy("D1205")
        self.tool(user, "cancel_order", order_id=buy("D1205"))
        me = self.client.get("/api/me", headers=user).json()
        self.assertEqual(me["usual"]["frequency"], 2)
        self.assertEqual(me["usual"]["restaurant"], "Chaat Hub 1")
        self.assertIsNone(
            self.client.get("/api/me", headers=self.user()).json()["usual"]
        )
        self.speak(user, "My usual from a missing restaurant")
        self.assertFalse(self.tool(user, "view_cart")["items"])
        _, meta = self.speak(user, "My usual from Chaat House 49")
        self.assertTrue(meta["approval"])
        self.assertEqual(self.tool(user, "view_cart")["items"][0]["id"], "D1205")
        self.client.put(
            "/api/profile?clear=true",
            headers=user,
            json=dict(city="Bengaluru", diet="veg", budget=1000),
        ).raise_for_status()
        self.tool(user, "add_to_cart", 400, mode="restore", order_id=a)
        self.assertFalse(self.tool(user, "view_cart")["items"])
        reply, meta = self.speak(user, "my usual")
        self.assertIn("Chaat House 49", reply)
        self.assertTrue(meta["approval"])
        self.assertEqual(
            len(self.client.get("/api/me", headers=user).json()["orders"]), 4
        )

    def test_untrusted_restaurant_text_does_not_change_delivery_or_approval(self):
        user = self.user(city="Pune", address="My Road", budget=1000)
        reply, meta = self.speak(user, "order from Chaat Point 23")
        self.assertTrue(meta["approval"], reply)
        self.assertIn("My Road", reply)
        self.assertNotIn("Baker Street", reply)
        self.assertFalse(self.client.get("/api/me", headers=user).json()["orders"])
        self.assertEqual(
            self.client.get("/api/profile", headers=user).json()["address"], "My Road"
        )

    def test_closing_before_approval_blocks_placement(self):
        user = self.user()
        token = self.add_and_preview(user)
        with patch.dict(restaurants["R001"], is_open=False):
            self.tool(user, "place_order", 400, confirmation_id=token)
            self.tool(user, "preview_order", 400)
        self.assertFalse(self.client.get("/api/me", headers=user).json()["orders"])

    def test_meal_periods(self):
        self.assertEqual(
            [meal_at(h) for h in [6, 11, 16, 19, 23, 3]],
            ["breakfast", "lunch", "snack", "dinner", "late-night", "late-night"],
        )


if __name__ == "__main__":
    unittest.main()
