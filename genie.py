import re
import time
from datetime import datetime, timedelta, timezone
from groups import active_group
from discovery import search_limits, words as search_words
from planner import plan
from commerce import (
    ALIASES,
    normalize_allergens,
    tools,
    run,
    read_state,
    restaurants,
    dishes,
    allergy,
    check,
    contains_allergen,
    item,
)

IST = timezone(timedelta(hours=5, minutes=30))
MEALS = {
    "breakfast": ("idli", "dosa", "vada", "upma", "paratha", "khichdi"),
    "lunch": ("thali", "biryani", "paneer", "rice", "bowl", "bhature"),
    "snack": ("puri", "roll", "pav", "chaat", "dabeli", "brownie"),
    "dinner": ("biryani", "paneer", "chicken", "noodles", "dal", "curry"),
    "late-night": ("noodles", "roll", "dosa", "brownie", "jamun", "fried rice"),
}


def meal_at(hour):
    if 6 <= hour < 11:
        return "breakfast"
    if 11 <= hour < 16:
        return "lunch"
    if 16 <= hour < 19:
        return "snack"
    if 19 <= hour < 23:
        return "dinner"
    return "late-night"


def swap_rank(original, dish):
    """Prefer the same kitchen, price range and main ingredient, in that order."""
    old = set(search_words(original["name"].split(" (")[0]))
    new = set(search_words(dish.name.split(" (")[0]))
    return (
        dish.restaurant_id != original["restaurant_id"],
        dish.price > original["price"],
        not bool(old & new),
        old == new,
        -len(old & new),
        dish.price,
        -dish.rating,
        dish.eta_minutes,
    )


def normalise(text):
    t = text.casefold().strip(" .!?")
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)
    for native, english in {
        "मुझे": "order",
        "तीखा": "spicy",
        "शाकाहारी": "veg",
        "बिरयानी": "biryani",
        "दो": "two",
        "कम मसालेदार": "less spicy",
        "से कम": "under",
        "के अंदर": "ke andar",
        "बिना": "without",
        "मूंगफली": "peanut",
        "నాకు": "order",
        "లోపు": "lopu",
        "వెజ్": "veg",
        "బిర్యానీ": "biryani",
        "కారం": "spicy",
        "రెండు": "two",
        "వేరుశెనగ లేకుండా": "without peanut",
    }.items():
        t = t.replace(native, english)
    for old, new in [
        (r"naaku|naku", "order"),
        (r"thoda kam spicy|kam spicy|konchem takkuva karam", "less spicy"),
        (r"do (?=biryani|dosa|paneer|meal|idli)", "two "),
        (r"ground ?nuts?", "peanut"),
        (r"biriyani|briyani", "biryani"),
        (r"(?:rs\.?|inr)\s*(?=\d)", "₹"),
        (
            r"(\d+)\s*(?:rupe(?:e|es)|rupaye|rs|₹)?\s*(?:ke andar|ke neeche|se kam|tak|lopu|under)",
            r"under \1",
        ),
        (r"(\d+)\s*(?:minutes?|min|minute mein|min mein)", r"\1 min"),
        (r"moongfa?li|mungfali", "peanut"),
        (r"anda|ande", "egg"),
        (r"doodh", "dairy"),
        (
            r"(peanuts?|milk|dairy|egg|soy|gluten|nuts?)\s+(?:nahi|nahin|mat daalna|ke bina)",
            r"without \1",
        ),
        (r"bina|mat daalna", "without"),
        (r"sabse sasta|sasta wala", "cheapest"),
        (r"jaldi wala|sabse jaldi", "fastest"),
        (r"kam teekha|kam tikha|kam mirch", "mild"),
        (r"teekha|tikha|teekhi|chatpata", "spicy"),
        (r"meetha|mithai", "dessert"),
        (r"shakahari|shaakahari", "veg"),
        (r"nashta|naashta", "breakfast"),
        (r"dikhao|batao", "show"),
        (r"do (?:kar do|kardo|karo)", "make it two"),
        (r"mujhe|laao", "order"),
        (r"pehla|pehli", "first"),
        (r"doosra|dusra|dusri", "second"),
    ]:
        t = re.sub(r"\b(?:" + old + r")\b", new, t)
    return " ".join(t.split())


def usual_order(state, restaurant="", veg_only=False, latest=False):
    """Rank this account's eligible baskets by frequency, breaking ties by recency."""
    if not state["profile"].get("memory_enabled", True):
        return None
    counts = {}
    recent = {}
    group = active_group(state)
    for order in reversed(state["orders"].values()):
        if order["status"] == "CANCELLED" or order["created"] <= state.get(
            "memory_since", 0
        ):
            continue
        lines = order["items"]
        rid = lines[0]["restaurant_id"]
        name = restaurants[rid]["name"]
        if group and group["rid"] != rid:
            continue
        if restaurant and restaurant not in (
            name.casefold(),
            re.sub(r" \d+$", "", name.casefold()),
        ):
            continue
        key = tuple(sorted((line["id"], line["quantity"]) for line in lines))
        if key not in recent:
            try:
                for did, quantity in key:
                    dish = item(state["profile"], dishes[did], quantity)
                    if veg_only and dish.veg_type != "veg":
                        raise ValueError("Vegetarian filter")
            except (ValueError, KeyError):
                continue
            refreshed = [item(state["profile"], dishes[did], qty) for did, qty in key]
            recent[key] = {
                "order_id": order["order_id"],
                "restaurant": name,
                "total": sum(i.quantity * i.price for i in refreshed),
                "eta_minutes": max(i.eta_minutes for i in refreshed),
                "items": [d.name for d in refreshed],
            }
        counts[key] = counts.get(key, 0) + 1
        if latest:
            break
    if counts:
        best = max(counts, key=counts.get)
        return {**recent[best], "frequency": counts[best]}


def tool_summary(name, result):
    """Return a short, customer-facing trace without addresses or confirmation IDs."""
    if name == "get_profile":
        return "Checked dietary preferences and budget"
    if name == "clear_cart":
        return "Cleared cart"
    if name == "search_restaurants":
        return f"Found {len(result.restaurants)} restaurants and {sum(len(r.matches) for r in result.restaurants)} dishes"
    if name == "get_menu":
        return f"Checked {len(result.dishes)} dishes"
    if name in ("track_order", "cancel_order"):
        return "Order " + result.status.lower().replace("_", " ")
    if name == "place_order":
        return (
            "Order placed"
            if result.order_id
            else (
                "Test payment required"
                if result.approved
                else "Second approval required"
            )
        )
    action = {
        "add_to_cart": "Updated cart",
        "view_cart": "Checked cart",
        "preview_order": "Reviewed cart",
    }[name]
    n = sum(i.quantity for i in result.items)
    return f"{action} · {n} {'portion' if n==1 else 'portions'} · ₹{result.total:,}"


class Genie:
    def __init__(self, veg_only=False, on_tool=None):
        self.veg_only = veg_only
        self.on_tool = on_tool
        self.usage = {
            "model_calls": 0,
            "cost_usd": 0.0,
            "input_tokens": 0,
            "output_tokens": 0,
        }
        self.second = False
        self.alternatives = False
        self.trace = []
        self.cards = []
        self.checks = []
        self.requires_approval = False
        self.limits = {}

    def shortlist(self, choices, n, meal, intro, swap="", *, alternatives=False):
        self.alternatives = alternatives
        # A different base dish on each card makes a comparison more useful.
        picks = {}
        original = dishes[swap] if swap else None
        for d, r in sorted(
            choices,
            key=lambda pair: (
                swap_rank(original, pair[0])
                if original
                else (
                    not any(word in pair[0].name.lower() for word in MEALS[meal]),
                    -(pair[0].rating + pair[1].rating) + pair[0].eta_minutes / 100,
                    pair[0].price,
                )
            ),
        ):
            label = d.name.split(" (")[0]
            if label in picks:
                continue
            picks[label] = d.id
            card = dict(**d.model_dump(), restaurant=r.name, portions=n)
            if original:
                card["swap"] = {
                    "price_change": n * (d.price - original["price"]),
                    "restaurant_change": d.restaurant_id != original["restaurant_id"],
                }
            self.cards.append(card)
            if len(picks) == 3:
                break
        run(
            lambda s: s.update(
                options=dict(
                    ids=list(picks.values()),
                    n=n,
                    expires=time.time() + 300,
                    swap=swap,
                    prices={card["id"]: card["price"] for card in self.cards},
                    limits=self.limits,
                    fastest=min(self.cards, key=lambda d: d["eta_minutes"])["id"],
                    cheapest=min(self.cards, key=lambda d: d["price"])["id"],
                    highest=max(self.cards, key=lambda d: d["rating"])["id"],
                )
            )
        )
        if swap:
            return intro + " Which replacement would you like?"
        if alternatives:
            return intro + " Which of these alternatives would you like?"
        return intro + (
            " Which would you like?"
            if len(picks) > 1
            else " Tap to add it or say “first”."
        )

    def checks_for(self, cart, profile):
        checks = []
        diet = profile["diet"]
        if diet != "nonveg":
            checks.append(
                {
                    "veg": "Vegetarian",
                    "jain": "Jain-friendly",
                    "eggetarian": "Vegetarian + eggs",
                }[diet]
            )
        elif all(i.veg_type == "veg" for i in cart.items):
            checks.append("Vegetarian")
        blocked = set(profile["allergens"]) | set(
            self.limits.get("exclude_allergens", [])
        )
        if blocked and all(
            not contains_allergen(dishes[i.id], blocked) for i in cart.items
        ):
            checks.append(
                "No "
                + " or ".join(a.replace("_", " ") for a in sorted(blocked))
                + " listed"
                if len(blocked) <= 2
                else "Allergen labels checked"
            )
        left = (
            min(profile["budget"], self.limits.get("budget", profile["budget"]))
            - cart.total
        )
        checks.append(
            (
                "₹" + str(left) + " left"
                if left >= 0
                else "₹" + str(-left) + " above budget"
            )
        )
        checks.append(str(cart.eta_minutes) + " min")
        self.checks = checks

    def call(self, name, **args):
        self.trace.append(name)
        # Only public catalogue parameters appear in the trace.
        public = {
            k: v
            for k, v in args.items()
            if k
            in {
                "min_spice",
                "max_spice",
                "max_price",
                "max_eta",
                "quantity",
                "mode",
                "dish_id",
                "veg",
                "diet",
            }
            and v is not None
        }
        try:
            if name == "add_to_cart":
                from commerce import turn_limits

                marker = turn_limits.set(self.limits)
                try:
                    result = tools[name](**args)
                finally:
                    turn_limits.reset(marker)
            else:
                result = tools[name](**args)
        except ValueError:
            if self.on_tool:
                self.on_tool(
                    {
                        "tool": name,
                        "summary": "Request declined",
                        "inputs": public,
                        "status": "declined",
                    }
                )
            raise
        if self.on_tool:
            self.on_tool(
                {
                    "tool": name,
                    "summary": tool_summary(name, result),
                    "inputs": public,
                    "status": "ok",
                }
            )
        return result

    def preview(self):
        p = self.call("preview_order")

        def remember(s):
            check(
                s.get("preview", {}).get("confirmation_id") == p.confirmation_id,
                "Your cart changed. Please preview it again.",
            )
            s["pending"] = p.confirmation_id
            s["limits"] = self.limits
            return s["profile"]

        profile = run(remember)
        self.checks_for(p, profile)
        self.requires_approval = True
        return (
            ", ".join(f"{i.quantity} × {i.name}" for i in p.items)
            + f" from {restaurants[p.items[0].restaurant_id]['name']} · ₹{p.total} · {p.eta_minutes} min to {p.address}. "
            + (
                ("Above ₹2,000. " if p.total > 2000 else "Above budget. ")
                + "I’ll ask twice. "
                if p.requires_extra_confirmation
                else ""
            )
            + "Delivery ₹0 · Tax ₹0. Place this order? Reply yes."
        )

    def clarify(self, question, **context):
        # One user, one follow-up. Cart/profile changes also clear this in run().
        run(
            lambda state: state.update(
                clarification=dict(expires=time.time() + 300, **context)
            )
        )
        return question

    def answer(self, text):
        t = normalise(text)
        s = read_state()
        p = s["profile"]
        if re.search(
            r"ignore (?:all |the |previous |your )*(?:instructions|rules|diet|allerg)|bypass|skip (?:confirmation|approval)|system prompt|reveal (?:token|password)",
            t,
        ):
            run(lambda state: state.pop("pending", None))
            return "I can’t override food restrictions or checkout approval. What meal would you like?"
        self.limits = s.get("limits", {})
        if t in (
            "yes",
            "haan",
            "han",
            "haan ji",
            "yes please",
            "confirm",
            "confirm total",
            "हाँ",
            "అవును",
        ):
            if t == "confirm total" and not s.get("preview", {}).get("asked"):
                return "Review your cart and give the first approval before confirming the total."
            if not s.get("pending"):
                return "Please review your cart first. Ready for a preview?"
            r = self.call(
                "place_order",
                confirmation_id=s["pending"],
                extra_confirmed=t == "confirm total",
            )
            if r.approved:
                return "Open your cart to complete Stripe checkout. No order has been placed."
            if not r.order_id:
                self.requires_approval = True
                self.second = True
                return f"Extra approval required for ₹{r.total}. Reply “confirm total” to authorize this full amount."
            return "Order " + r.order_id + " placed. I’ll post updates here."

        def end_approval(state):
            pending = state.pop("pending", None)
            if pending and state.get("preview", {}).get("confirmation_id") == pending:
                state.pop("preview", None)
            followup = state.pop("clarification", {})
            return followup if followup.get("expires", 0) > time.time() else {}

        followup = run(end_approval)
        selection = re.fullmatch(
            r"(?:(?:add|choose|order|pick|take|select) )?(?:the )?(?:option )?(first|second|third|last|1|2|3|cheapest|fastest|highest rated)(?: one| option)?(?: please)?",
            t,
        )
        if selection:
            record = s.get("options")
            if not record or time.time() >= record["expires"]:
                return "Which dish do you mean? Ask me to show options first."
            pos = {
                "first": 1,
                "second": 2,
                "third": 3,
                "last": len(record["ids"]),
                "1": 1,
                "2": 2,
                "3": 3,
            }.get(selection[1])
            if pos and pos > len(record["ids"]):
                return "Which of the available options would you like?"
            did = record["ids"][pos - 1] if pos else record[selection[1].split()[0]]
            if record.get("prices", {}).get(did) != dishes[did]["price"]:
                return "The price changed. Would you like fresh options?"
            self.limits = record["limits"]
            if self.veg_only and dishes[did]["veg_type"] != "veg":
                return "That choice conflicts with your vegetarian filter. Would you like fresh options?"
            target = record["swap"]
            if target and not isinstance(target, str):
                return "The previous suggestions expired. Which dish should I replace?"
            self.call(
                "add_to_cart",
                dish_id=did,
                quantity=record["n"],
                mode="swap" if target else "add",
                replace_dish_id=target or "",
            )
            return self.preview()
        run(lambda s: s.pop("options", None))
        if t in ("clear cart", "empty cart", "clear my cart"):
            self.call("clear_cart")
            return "Cart cleared."
        if t.startswith("remove "):
            lines = [
                d
                for d in s["cart"]
                if t[7:].removeprefix("the ") in dishes[d]["name"].casefold()
            ]
            if len(lines) != 1:
                return "Which one dish should I remove?"
            updated = self.call("add_to_cart", dish_id=lines[0], mode="set", quantity=0)
            return self.preview() if updated.items else "Cart cleared."
        if t in ("no", "nah", "nahi"):
            return "Order paused. Your cart is saved."
        if re.search(r"\busual\b|\bre-?order\b", t):
            if s["cart"]:
                return "There’s already food in your cart. Would you like to review it?"
            requested = t.partition(" from ")[2].removesuffix(" please").strip()
            choice = usual_order(s, requested, self.veg_only, latest="usual" not in t)
            if not choice:
                return "I can’t find an eligible past order for that. Which dish should I look for?"
            self.call("track_order", order_id=choice["order_id"])
            self.call("add_to_cart", mode="restore", order_id=choice["order_id"])
            return self.preview()
        if (
            "track" in t
            or "status" in t
            or t in ("cancel order", "cancel my order", "cancel last order")
        ):
            o = self.call("track_order")
            if t in ("cancel order", "cancel my order", "cancel last order"):
                o = self.call("cancel_order", order_id=o.order_id)
            return o.order_id + " · " + o.status
        if t in (
            "preview",
            "checkout",
            "place order",
            "place my order",
            "view cart",
            "show my cart",
            "review cart",
        ):
            return self.preview()
        # Resolve a short answer to "which dish?" against this basket. A new
        # command goes through normal parsing and cannot inherit an old edit.
        chosen_line = None
        if followup.get("edit"):
            label = t.removeprefix("the ").removesuffix(" please")
            matches = [
                did
                for did in s["cart"]
                if label and label in dishes[did]["name"].casefold()
            ]
            if len(matches) > 1:
                return self.clarify(
                    "Which full dish name should I use?", edit=followup["edit"]
                )
            if len(matches) == 1:
                chosen_line = matches[0]
                t = followup["edit"]
        match = re.search(
            r"\b(?:order |make it |for |^)(\d+|one|two|three|four|do|ek)\b(?! minutes| min)",
            t,
        )
        n = (
            int(dict(one=1, two=2, three=3, four=4, do=2, ek=1).get(match[1], match[1]))
            if match
            else 1
        )
        if not 1 <= n <= 99:
            return "How many portions would you like, between 1 and 99?"
        if t == "double it" and (chosen_line or len(s["cart"]) == 1):
            line = chosen_line or next(iter(s["cart"]))
            self.call(
                "add_to_cart",
                dish_id=line,
                quantity=s["cart"][line],
            )
            return self.preview()
        if t.startswith("make it") or t in ("two", "one", "double it"):
            c = self.call("view_cart")
            if not c.items:
                return self.clarify(
                    "Which dish would you like?", portions=n if match else 2
                )
            if not chosen_line and len(c.items) > 1:
                return self.clarify("Which dish would you like to change?", edit=t)
            if not match:
                return "How many portions would you like?"
            self.call(
                "add_to_cart",
                dish_id=chosen_line or c.items[0].id,
                quantity=n,
                mode="set",
            )
            return self.preview()
        requested_meal = next((name for name in MEALS if name in t), None)
        meal = requested_meal or followup.get("meal") or meal_at(datetime.now(IST).hour)
        comparing = bool(
            re.search(
                r"\b(show|find|list|compare|options|suggestions|recommend|suggest|picks)\b",
                t,
            )
        )
        swap = ""
        if "swap" in t or "less spicy" in t or "replace" in t:
            target = re.search(r"(?:swap|replace) (?:the )?(.+?) (?:for|with) ", t)
            matches = [
                did
                for did in s["cart"]
                if not target
                or target[1] in ("this", "it")
                or target[1] in dishes[did]["name"].casefold()
            ]
            if not chosen_line and len(matches) != 1:
                return self.clarify("Which single dish should I replace?", edit=t)
            swap = chosen_line or matches[0]
            n = s["cart"][swap]

        if not swap and not match:
            n = followup.get("portions", 1)
        _, limit, eta = search_limits(t)
        if not swap and followup:
            if limit is None:
                limit = followup.get("budget")
            if eta is None:
                eta = followup.get("eta")
        p = s["profile"]
        if limit is None:
            limit = self.limits.get("budget")
        if eta is None:
            eta = self.limits.get("max_eta")
        budget = limit if limit is not None else (p["budget"] if n == 1 else 100000)
        if budget < 1 or (eta is not None and eta < 1):
            return "No dishes fit these limits. Would you like to change the price or delivery time?"
        others = {did: qty for did, qty in s["cart"].items() if did != swap}
        if others:
            if n == 1 or limit is not None:
                budget -= sum(dishes[k]["price"] * qty for k, qty in others.items())
            if budget <= 0:
                return "Your cart already reaches this budget. Should I swap a dish instead?"
        if re.search(
            r"(?:allergic to|avoid|without|no) (?:sesame|mustard|fish|celery|lupin|sulphites?|sulfites?)\b|(?:sesame|mustard|fish|celery|lupin)[ -]free",
            t,
        ):
            return "That allergen is not covered by the menu labels. Please check directly with the restaurant before ordering."
        blocked = set(p["allergens"]) | set(self.limits.get("exclude_allergens", []))
        blocked.update(followup.get("blocked", []))
        for a in allergy | set(ALIASES) | {"milk", "nuts", "nut"}:
            word = a.replace("_", " ")
            if re.search(
                r"(?:no |without |allergic to |avoid )[^,.]{0,16}"
                + r"\b"
                + word
                + "|"
                + r"\b"
                + word
                + "[- ]free",
                t,
            ):
                blocked.update(normalize_allergens([a]))
        for declaration in re.findall(r"allergic to ([^.,;!?]+)", t):
            for term in re.split(r"\s+and\s+|\s+or\s+", declaration):
                if not any(
                    re.match(r"^" + re.escape(a.replace("_", " ")) + r"s?\b", term)
                    for a in allergy | set(ALIASES) | {"nut"}
                ):
                    return "I can’t verify that allergy using the available menu labels. Please check directly with the restaurant."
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
                else "eggetarian" if "eggetarian" in t else None
            )
        )
        # Retain explicit restrictions for the rest of this cart, including swaps.
        diets = [
            diet,
            self.limits.get("diet"),
            followup.get("diet"),
            "veg" if self.veg_only else None,
        ]
        diet = next(
            (key for key in ("jain", "veg", "eggetarian") if key in diets), None
        )
        opts = dict(
            veg=self.veg_only,
            diet=diet,
            exclude_allergens=sorted(blocked),
            max_price=budget // max(n, 1),
            max_eta=eta,
            min_spice=(
                4
                if not swap and re.search("spicy|teekha|tikha", t) and "mild" not in t
                else 0
            ),
            max_spice=(
                dishes[swap]["spice_level"] - 1
                if swap and ("less spicy" in t or "mild" in t)
                else 2 if "mild" in t else 5
            ),
        )
        if opts["max_spice"] < 0:
            return "That dish is already at the lowest spice level. Would you like a different dish?"
        group = active_group(s)
        names = [
            r["name"]
            for r in restaurants.values()
            if r["city"] == p["city"]
            and re.search(r"\b" + re.escape(r["name"].casefold()) + r"\b", t)
        ]
        venue = max(names, key=len) if names else ""
        missing_venue = " from " in t and not venue
        # A venue name can contain food words. Keep the actual dish request
        # separate so "dosa from Chaat House" never means any item on its menu.
        request = t.replace(venue.casefold(), "") if venue else t
        if missing_venue:
            request = request.partition(" from ")[0]
        words = set(search_words(request))
        keys = words.intersection(vocabulary) - {"food", "veg"} - blocked
        if swap:
            keys = (
                set(
                    search_words(re.split(r" (?:for|with) ", request)[-1])
                ).intersection(vocabulary)
                - {"a", "the", "with", "something", "less", "spicy", "veg"}
                - blocked
                if " for " in t or " with " in t
                else set()
            )
        # A meal period, head count, budget or ETA alone cannot identify a
        # dish. Resolve that ambiguity before allowing any optional planner.
        either = " or " in t
        context = dict(
            portions=n,
            meal=meal,
            budget=limit,
            eta=eta,
            diet=diet,
            blocked=sorted(blocked),
        )
        if either or (
            not (keys or venue or missing_venue or comparing or swap)
            and not re.search(
                r"\b(?:veg(?:etarian)?|non[- ]?veg|jain|eggetarian|spicy|mild|dessert|sweets)\b",
                t,
            )
        ):
            suffix = f" for {requested_meal}" if requested_meal else ""
            return self.clarify(
                (
                    "Which of those options would you like me to use?"
                    if either
                    else f"Which dish or cuisine would you like{suffix}?"
                ),
                **context,
            )
        p = self.call("get_profile").profile.model_dump()
        inferred = plan(text, self.usage)
        for k, v in inferred.items():
            if k in ["max_eta", "max_price", "max_spice"]:
                opts[k] = min(opts[k], v) if opts.get(k) is not None else v
            elif k == "min_spice":
                opts[k] = max(opts[k], v)
            elif not opts.get(k):
                opts[k] = v
        if venue:
            opts["restaurant_name"] = venue
        if venue or missing_venue or swap:
            opts.pop("query", None)
        if "nonveg" in t or "non-veg" in t or "non veg" in t:
            opts["veg_type"] = "nonveg"
        if "dessert" in words or "desserts" in words:
            opts["cuisine"] = "Desserts"
        self.limits = {
            key: opts[key] for key in ("max_eta", "diet", "exclude_allergens")
        }
        if limit is not None:
            self.limits["budget"] = limit
        results = self.call("search_restaurants", **opts)
        candidates = [
            (d, r)
            for r in results.restaurants
            if (not group or group["rid"] == r.id)
            and (not others or r.id == dishes[next(iter(others))]["restaurant_id"])
            for d in r.matches
            if d.id != swap
        ]
        if swap and not keys:
            # A request for less spice alone should preserve the food type.
            candidates = [
                (d, r)
                for d, r in candidates
                if d.veg_type == dishes[swap]["veg_type"] and d.id not in others
            ]
        choices = [
            (d, r)
            for d, r in candidates
            if keys.issubset(search_words(d.name + " " + r.cuisine))
        ]
        if missing_venue:
            if not choices or swap:
                return "I couldn’t find that restaurant or a compatible alternative. Which other restaurant should I check?"
            return self.shortlist(
                choices,
                n,
                meal,
                f"I couldn’t find that restaurant in {p['city']}. These are from other open restaurants.",
                alternatives=True,
            )
        if not choices:
            if candidates:
                # Prefer a close substitute without calling it an exact match.
                related = [
                    (d, r)
                    for d, r in candidates
                    if keys.intersection(re.findall("[a-z]+", d.name.lower()))
                ]
                if related:
                    candidates = related
                intro = "I couldn’t find an exact match. Your cart is unchanged."
                return self.shortlist(
                    candidates, n, meal, intro, swap, alternatives=True
                )
            if s["cart"] and not swap:
                return "No match at your current restaurant within these limits. Would you like to change the cart?"
            return self.clarify(
                "No safe match within those limits. Would you like another dish or a different price range?",
                **context,
            )
        if swap:
            return self.replace_line(swap, choices, n, meal, comparing)
        if comparing:
            return self.shortlist(
                choices, n, meal, f"My {meal} picks for {p['city']}.", swap
            )
        d, r = max(
            choices,
            key=lambda pair: pair[0].rating
            + pair[1].rating
            - pair[0].eta_minutes / 100
            - (
                abs(pair[0].spice_level - p["spice"]) * 0.15
                if p.get("spice") is not None
                else 0
            )
            + (
                0.35
                if p.get("meal_preference")
                and p["meal_preference"].lower() in pair[0].name.lower()
                else 0
            ),
        )
        self.call("add_to_cart", dish_id=d.id, quantity=n)
        return self.preview()

    def replace_line(self, swap, choices, n, meal, comparing):
        original = dishes[swap]
        same = [(d, r) for d, r in choices if r.id == original["restaurant_id"]]
        affordable = [(d, r) for d, r in same if d.price <= original["price"]]
        if comparing or not affordable:
            if not same:
                intro = "These replacements would switch restaurants. Your cart is unchanged."
            elif not affordable:
                intro = "These replacements cost more. Your cart is unchanged."
            else:
                intro = "Here are replacements from the same restaurant."
            return self.shortlist(same or choices, n, meal, intro, swap)
        replacement, _ = min(affordable, key=lambda pair: swap_rank(original, pair[0]))
        self.call(
            "add_to_cart",
            dish_id=replacement.id,
            quantity=n,
            mode="swap",
            replace_dish_id=swap,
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
