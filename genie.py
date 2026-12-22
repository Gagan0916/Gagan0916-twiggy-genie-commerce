import re
from planner import plan
from commerce import tools, run, restaurants, dishes, allergy, check


class Genie:
    def __init__(self, veg_only=False):
        self.veg_only = veg_only
        self.trace = []

    def call(self, name, **args):
        self.trace.append(name)
        return tools[name](**args)

    def preview(self):
        p = self.call("preview_order")
        run(lambda s: s.update(pending=p.confirmation_id))
        return (
            ", ".join(f"{i.quantity} × {i.name}" for i in p.items)
            + f" from {restaurants[p.items[0].restaurant_id]['name']} · ₹{p.total} · {p.eta_minutes} min to {p.address}. "
            + ("Above your budget or ₹2,000. " if p.requires_extra_confirmation else "")
            + "Place this order? Reply yes."
        )

    def answer(self, text):
        t = text.lower().strip(" .!?")
        s = run(lambda s: s)
        p = s["profile"]
        if t in ("yes", "haan", "yes please", "confirm"):
            if not s.get("pending"):
                return "Please review your cart first. Ready for a preview?"
            r = self.call(
                "place_order",
                confirmation_id=s["pending"],
                extra_confirmed=s.get("preview", {}).get("asked", False),
            )
            if not r.order_id:
                return f"₹{r.total} exceeds your budget or ₹2,000. Please say yes again to approve the full amount."
            return "Order " + r.order_id + " placed. I’ll post updates here."
        run(lambda s: s.pop("pending", None))
        if t in ("no", "nah", "nahi"):
            return "Order paused. Your cart is saved."
        if (
            "track" in t
            or "status" in t
            or t in ("cancel order", "cancel my order", "cancel last order")
            or "usual" in t
            or "reorder" in t
        ):
            o = self.call("track_order")
            if t in ("cancel order", "cancel my order", "cancel last order"):
                o = self.call("cancel_order", order_id=o.order_id)
            if "usual" in t or "reorder" in t:
                check(not s["cart"], "Clear the cart before reordering.")
                for i in o.items:
                    self.call("add_to_cart", dish_id=i.id, quantity=i.quantity)
                return self.preview()
            return o.order_id + " · " + o.status
        if t in ("preview", "checkout", "place order", "review cart"):
            return self.preview()
        match = re.search(
            r"\b(?:order |make it |for |^)(\d+|one|two|three|four|do|ek)\b(?! minutes| min)",
            t,
        )
        n = (
            int(dict(one=1, two=2, three=3, four=4, do=2, ek=1).get(match[1], match[1]))
            if match
            else 1
        )
        if t == "double it" and len(s["cart"]) == 1:
            self.call(
                "add_to_cart",
                dish_id=next(iter(s["cart"])),
                quantity=next(iter(s["cart"].values())),
            )
            return self.preview()
        if t.startswith("make it") or t in ("two", "one", "double it"):
            c = self.call("view_cart")
            if len(c.items) != 1 or not match:
                return "Which dish would you like to change?"
            self.call("add_to_cart", dish_id=c.items[0].id, quantity=n, mode="set")
            return self.preview()
        if t in ("", "hello", "hi", "something nice", "food", "order", "something"):
            return "Which dish or cuisine sounds good?"
        swap = "swap" in t or "less spicy" in t or "replace" in t
        if swap and len(s["cart"]) != 1:
            return "Which single dish should I replace?"
        if swap:
            n = next(iter(s["cart"].values()))

        def number(pattern, default):
            m = re.search(pattern, t)
            return int(m[1]) if m else default

        budget = number(
            r"(?:under|below|within|budget|up to|₹)\s*₹?\s*(\d+)\b(?!\s*min)",
            p["budget"] if n == 1 else 100000,
        )
        eta = number(r"(\d+)\s*min", None)
        if s["cart"] and not swap:
            if n == 1 or re.search(
                r"(?:under|below|within|budget|up to|₹)\s*₹?\s*\d+\b(?!\s*min)", t
            ):
                budget -= sum(dishes[k]["price"] * qty for k, qty in s["cart"].items())
            if budget <= 0:
                return "Your cart already reaches this budget. Should I swap a dish instead?"
        blocked = set(p["allergens"])
        for a in allergy | {"milk", "nuts"}:
            word = a.replace("_", " ")
            if re.search(
                r"(?:no |without |allergic to |avoid )[^,.]{0,16}"
                + word
                + "|"
                + word
                + "[- ]free",
                t,
            ):
                blocked.update(
                    {"milk": ["dairy"], "nuts": ["tree_nut", "peanut"]}.get(a, [a])
                )
        if any(
            a in blocked and re.search(r"\b(" + w + r")\b", t)
            for a, w in [
                ("shellfish", "prawn|shrimp|crab"),
                ("egg", "egg fried|omelette"),
                ("dairy", "paneer|cheese"),
            ]
        ):
            return "That conflicts with your allergies. Would you like a safer alternative?"
        diet = (
            "jain"
            if "jain" in t
            else (
                "veg"
                if re.search(r"\bveg(etarian)?\b", t)
                and not re.search("non[- ]?veg", t)
                else None
            )
        )
        opts = dict(
            veg=self.veg_only,
            diet=diet,
            exclude_allergens=list(blocked),
            max_price=budget // max(n, 1),
            max_eta=eta,
            min_spice=4 if not swap and re.search("spicy|teekha|tikha", t) else 1,
            max_spice=(
                dishes[next(iter(s["cart"]))]["spice_level"] - 1
                if swap
                else 2 if "mild" in t else 5
            ),
        )
        names = [r["name"] for r in restaurants.values() if r["name"].lower() in t]
        words = set(re.findall("[a-z]+", t.replace("biryanis", "biryani")))
        keys = words.intersection(vocabulary) - set(
            "a the and with for in of riceplate light food".split()
        )
        if swap:
            keys = (
                set(re.findall("[a-z]+", t.split(" for ")[-1])).intersection(vocabulary)
                - {"a", "the", "with", "something", "less", "spicy"}
                if " for " in t
                else set()
            )
        if names:
            keys = set()
        if "order from " in t and not names:
            return "I could not find that restaurant. Which other restaurant should I check?"
        inferred = plan(text)
        for k, v in inferred.items():
            if k in ["max_eta", "max_price", "max_spice"]:
                opts[k] = min(opts.get(k) or v, v)
            elif k == "min_spice":
                opts[k] = max(opts[k], v)
            elif not opts.get(k):
                opts[k] = v
        if (
            not inferred
            and eta is None
            and not keys
            and not names
            and not swap
            and not re.search(
                "veg|jain|spicy|teekha|tikha|lunch|dinner|breakfast|under|mild", t
            )
        ):
            return "What dish or cuisine should I search for?"
        if names:
            opts["query"] = max(names, key=len)
        if "dessert" in words:
            opts["cuisine"] = "Desserts"
        results = self.call("search_restaurants", **opts)
        choices = [
            (d, r)
            for r in results.restaurants
            if swap
            or not s["cart"]
            or r.id == dishes[next(iter(s["cart"]))]["restaurant_id"]
            for d in r.matches
            if keys.issubset(
                set(re.findall("[a-z]+", (d.name + " " + r.cuisine).lower()))
            )
        ]
        if not choices:
            if s["cart"] and not swap:
                return "No match at your current restaurant within these limits. Would you like to change the cart?"
            return "No safe match within those limits. Would you like another dish or a different price range?"
        if re.search(r"\b(show|list|compare|options|suggestions)\b", t):
            alternatives = {}
            for dish, restaurant in choices:
                label = dish.name.split(" (")[0]
                if label not in alternatives or dish.price < alternatives[label].price:
                    alternatives[label] = dish
            picks = sorted(alternatives.values(), key=lambda d: d.price)[:3]
            return (
                " · ".join(
                    f"{d.name} for ₹{d.price} ({d.eta_minutes} min)" for d in picks
                )
                + ". Which dish would you like?"
            )
        d, r = max(
            choices,
            key=lambda pair: pair[0].rating
            + pair[1].rating
            - pair[0].eta_minutes / 100,
        )
        self.call(
            "add_to_cart", dish_id=d.id, quantity=n, mode="replace" if swap else "add"
        )
        return self.preview()


vocabulary = set(
    re.findall(
        "[a-z]+",
        " ".join(x["name"] for x in dishes.values()).lower()
        + " "
        + " ".join(r["cuisine"] for r in restaurants.values()).lower(),
    )
)
