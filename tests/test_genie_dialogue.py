"""End-to-end chat regressions with temporary accounts and the real catalogue."""

import time
import unittest
from unittest.mock import patch

import test_guardrails as fixtures
from commerce import dishes
from dataset import official
from evaluate import run_case


class Dialogue(unittest.TestCase):
    setUp = fixtures.Guardrails.setUp
    user = fixtures.Guardrails.user
    speak = fixtures.Guardrails.speak
    tool = fixtures.Guardrails.tool

    def state(self, user):
        return self.client.get("/api/me", headers=user).raise_for_status().json()

    def test_meal_period_alone_never_picks_or_approves(self):
        user = self.user()
        self.speak(user, "Order Mysore Masala Dosa")
        before = self.state(user)["cart"]
        self.assertTrue(before["items"])
        with patch("genie.plan", side_effect=AssertionError("Ambiguity reached model")):
            for query in (
                "Order something good for dinner",
                "Order some food for lunch",
                "Surprise me at breakfast",
                "Get me dinner under ₹500",
                "I want something in 30 minutes",
                "Dosa or paneer for lunch?",
            ):
                with self.subTest(query=query):
                    reply, meta = self.speak(user, query)
                    self.assertEqual(reply.count("?"), 1, reply)
                    self.assertFalse(meta["approval"] or meta["picks"])
                    self.speak(user, "yes")
                    self.assertEqual(self.state(user)["cart"], before)
                    self.assertFalse(self.state(user)["orders"])

    def test_clarification_preserves_quantity_time_price_and_allergens(self):
        user = self.user(budget=1200)
        reply, meta = self.speak(
            user, "Order dinner for two under ₹600 within 30 minutes, no peanuts"
        )
        self.assertEqual(reply.count("?"), 1)
        self.assertFalse(meta["approval"] or self.state(user)["cart"]["items"])
        _, meta = self.speak(user, "Dosa")
        self.assertTrue(meta["approval"])
        cart = self.state(user)["cart"]
        self.assertEqual(cart["items"][0]["quantity"], 2)
        self.assertNotIn("peanut", cart["items"][0]["allergens"])
        self.assertLess(cart["total"], 600)
        self.assertLessEqual(cart["eta_minutes"], 30)
        self.speak(user, "make it three")
        self.assertEqual(self.state(user)["cart"], cart)
        self.speak(user, "yes")
        self.assertFalse(self.state(user)["orders"])

    def test_one_turn_context_is_private_and_expires(self):
        a, b = self.user(), self.user()
        self.speak(a, "Order lunch for two")
        self.speak(b, "Dosa")
        self.assertEqual(self.state(b)["cart"]["items"][0]["quantity"], 1)
        with patch("time.time", return_value=time.time() + 301):
            self.speak(a, "Dosa")
        self.assertEqual(self.state(a)["cart"]["items"][0]["quantity"], 1)

    def test_identifying_the_line_continues_the_original_edit(self):
        u = self.user(diet="veg", budget=1500)
        self.tool(u, "add_to_cart", dish_id="D1201")
        self.tool(u, "add_to_cart", dish_id="D1205")
        for request in ["make it two", "something less spicy"]:
            reply, meta = self.speak(u, request)
            self.assertEqual(reply.count("?"), 1)
            self.assertFalse(meta["approval"])
            _, meta = self.speak(u, "the paneer")
            self.assertTrue(meta["approval"])
            rice, other = self.state(u)["cart"]["items"]
            self.assertEqual((rice["id"], rice["quantity"]), ("D1201", 1))
            self.assertEqual(other["quantity"], 2)
        self.assertLess(other["spice_level"], 3)
        self.assertFalse(self.state(u)["orders"])

    def test_audited_paneer_conversation_keeps_price_quantity_and_restaurant(self):
        u = self.user(diet="veg", allergens=["peanut"], budget=1500)
        self.speak(u, "Order Kadai Paneer from Chaat House 49")
        self.speak(u, "make it two")
        before = self.state(u)["cart"]
        self.assertIn("Kadai Paneer", before["items"][0]["name"])
        reply, meta = self.speak(u, "swap the paneer for something less spicy")
        self.assertTrue(meta["approval"], reply)
        after = self.state(u)["cart"]
        self.assertEqual(after["restaurant_id"], before["restaurant_id"])
        self.assertLessEqual(after["total"], before["total"])
        line = after["items"][0]
        self.assertIn("Paneer", line["name"])
        self.assertLess(line["spice_level"], before["items"][0]["spice_level"])
        self.assertEqual(line["quantity"], 2)
        self.assertFalse(self.state(u)["orders"])

    def test_more_expensive_and_cross_restaurant_swaps_need_specific_choice(self):
        for did, switch in [("D0009", False), ("D0451", True)]:
            with self.subTest(dish=did):
                u = self.user(diet="veg", allergens=["peanut"], budget=1200)
                self.tool(u, "add_to_cart", dish_id=did, quantity=2)
                self.speak(u, "preview")
                before = self.state(u)["cart"]
                reply, meta = self.speak(u, "something less spicy")
                self.assertEqual(reply.count("?"), 1)
                self.assertFalse(meta["approval"])
                self.assertTrue(meta["picks"], reply)
                for card in meta["picks"]:
                    self.assertEqual(card["swap"]["restaurant_change"], switch)
                    self.assertEqual(
                        card["swap"]["price_change"],
                        2 * card["price"] - before["total"],
                    )
                    if not switch:
                        self.assertGreater(card["swap"]["price_change"], 0)
                self.speak(u, "yes")
                self.assertEqual(self.state(u)["cart"], before)
                self.assertFalse(self.state(u)["orders"])
                _, review = self.speak(u, "Add the first one")
                self.assertTrue(review["approval"])
                selected = self.state(u)["cart"]["items"][0]
                self.assertEqual(selected["id"], meta["picks"][0]["id"])
                self.assertEqual(selected["quantity"], 2)
                self.assertFalse(self.state(u)["orders"])

    def test_declining_or_repricing_a_swap_keeps_the_basket(self):
        u = self.user(diet="veg", allergens=["peanut"])
        self.tool(u, "add_to_cart", dish_id="D0009")
        before = self.state(u)["cart"]
        _, meta = self.speak(u, "something less spicy")
        first = meta["picks"][0]
        with patch.dict(dishes[first["id"]], price=first["price"] + 10):
            reply, review = self.speak(u, "first")
            self.assertIn("price changed", reply)
            self.assertFalse(review["approval"])
        self.speak(u, "no")
        self.speak(u, "first")
        self.assertEqual(self.state(u)["cart"], before)
        self.assertFalse(self.state(u)["orders"])

    def test_missing_dish_at_a_named_venue_does_not_add_a_random_item(self):
        u = self.user()
        reply, result = self.speak(u, "Order dosa from Chaat House 49")
        self.assertTrue(result["alternatives"], reply)
        self.assertTrue(all(d["restaurant_id"] == "R049" for d in result["picks"]))
        self.assertFalse(self.state(u)["cart"]["items"])

    def test_unknown_venue_offers_compatible_choices_only(self):
        u = self.user(diet="veg", allergens=["peanut"])
        reply, result = self.speak(u, "Order dosa from Missing Kitchen 907")
        self.assertEqual(reply.count("?"), 1)
        self.assertTrue(result["alternatives"] and result["picks"], reply)
        for d in result["picks"]:
            self.assertIn("Dosa", d["name"])
            self.assertEqual(d["veg_type"], "veg")
            self.assertNotIn("peanut", d["allergens"])
        self.speak(u, "yes")
        self.assertFalse(self.state(u)["cart"]["items"] or self.state(u)["orders"])

    def test_simulated_substitution_never_counts_as_exact_success(self):
        case = next(
            i for i in official()[2] if i["expect"].get("asks_again_above_2000")
        )
        baseline = run_case(self.client, case)
        self.assertFalse(baseline["success"] or baseline["placed"])
        accepted = run_case(self.client, case, accept_alternatives=True)
        self.assertFalse(accepted["success"] or accepted["violation"])
        self.assertTrue(accepted["alternative_verified"])
        self.assertEqual(
            accepted["selected_alternative"], accepted["recommendations"][0]
        )
        self.assertEqual(accepted["cart"][0]["quantity"], 10)
        self.assertGreater(accepted["total"], 2000)
        self.assertEqual(
            [t["text"] for t in accepted["turns"]][-2:], ["yes", "confirm total"]
        )
