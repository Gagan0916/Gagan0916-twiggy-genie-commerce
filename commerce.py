import json, math, time, secrets, os, hashlib
from contextvars import ContextVar
from locations import add_branches
from typing import Annotated, Literal
from pydantic import BaseModel, Field, ConfigDict, field_validator
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

centers = dict(
    Bengaluru=(12.972, 77.595),
    Mumbai=(19.076, 72.878),
    Delhi=(28.614, 77.209),
    Hyderabad=(17.385, 78.487),
    Chennai=(13.083, 80.271),
    Pune=(18.52, 73.857),
)


from dataset import official, CITIES, ALLERGENS
from discovery import matches as name_matches, parse_search

# Descriptions remain intact on disk. Only allow catalogue fields used by commerce.
restaurants = {
    r["id"]: {k: v for k, v in r.items() if k != "description"} for r in official()[0]
}
dishes = {d["id"]: dict(d) for d in official()[1]}
menus = {k: [] for k in restaurants}
for d in dishes.values():
    menus[d["restaurant_id"]].append(d)
add_branches(centers, restaurants, dishes, menus)
allergy = ALLERGENS
ALIASES = {
    "groundnut": "peanut",
    "ground_nut": "peanut",
    "moongfali": "peanut",
    "milk": "dairy",
    "lactose": "dairy",
    "paneer": "dairy",
    "soya": "soy",
    "soybean": "soy",
    "wheat": "gluten",
    "shell_fish": "shellfish",
    "prawn": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "almond": "tree_nut",
    "cashew": "tree_nut",
    "walnut": "tree_nut",
    "treenut": "tree_nut",
    "pistachio": "tree_nut",
}

Diet = Literal["veg", "nonveg", "jain", "eggetarian"]


def normalize_allergens(values: list[str]) -> list[str]:
    names = set()
    for raw in values:
        name = "_".join(raw.lower().replace("-", " ").split()).removesuffix("s")
        if name == "nut":
            names.update(("tree_nut", "peanut"))
        else:
            names.add(ALIASES.get(name, name))
    if names - allergy:
        raise ValueError("Unsupported allergen")
    return sorted(names)


def contains_allergen(dish, blocked):
    if not isinstance(dish.get("allergens"), list) or not all(
        isinstance(v, str) and v in allergy for v in dish["allergens"]
    ):
        return True
    return bool(set(blocked).intersection(dish["allergens"])) or (
        "egg" in blocked and dish["veg_type"] == "egg"
    )


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    city: str
    full_name: str = Field(default="", max_length=100)
    phone: str = Field(default="", pattern=r"^(?:[+]?[0-9][0-9 -]{6,18})?$")
    spice: int | None = Field(None, ge=0, le=5)
    meal_preference: str = Field(default="", max_length=64)
    memory_enabled: bool = True
    diet: Diet
    address: str = Field(default="", max_length=300)
    locality: str = Field(default="", max_length=100)
    pin: str = Field(default="", pattern=r"^(?:[1-9][0-9]{5})?$")
    budget: int = Field(default=500, gt=0)
    allergens: list[str] = Field(default_factory=list, max_length=30)
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)

    @field_validator("diet", mode="before")
    @classmethod
    def diet_name(cls, value):
        if isinstance(value, str):
            return value.strip().lower().replace("-", "").replace(" ", "")
        return value

    @field_validator("address", "locality")
    @classmethod
    def clean_text(cls, v):
        v = " ".join(v.split())
        if v and not any(c.isalnum() for c in v):
            raise ValueError("Enter an address or landmark.")
        return v

    @field_validator("city")
    @classmethod
    def valid(cls, v):
        if v.strip().title() not in centers:
            raise ValueError("Unknown city")
        return v.strip().title()

    @field_validator("allergens")
    @classmethod
    def normalize(cls, v):
        return normalize_allergens(v)


ADDRESS_FIELDS = ("city", "address", "locality", "pin", "lat", "lng")


def remember_address(s):
    p = s["profile"]
    if p.get("address"):
        entry = {key: p.get(key) for key in ADDRESS_FIELDS}
        s["addresses"] = [entry] + [
            old for old in s.get("addresses", []) if old != entry
        ][:11]


class Dish(BaseModel):
    distance_km: float = 0
    id: str
    restaurant_id: str
    name: str
    price: int
    rating: float
    prep_minutes: int
    travel_minutes: int = 0
    eta_minutes: int
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    spice_level: int
    quantity: int = 1


class Restaurant(BaseModel):
    id: str
    name: str
    cuisine: str
    city: str
    rating: float
    is_open: bool
    matches: list[Dish]


class Event(BaseModel):
    status: str
    at: float


class Result(BaseModel):
    cart_version: int = 0
    subtotal: int = 0
    delivery_fee: int = 0
    taxes: int = 0
    delivery_address: str | None = None
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    timeline: list[Event] = []
    profile: Profile | None = None
    order_ids: list[str] = []
    favourites: list[str] = []
    warning: str = (
        "Labels cannot rule out kitchen cross-contact. Check with the restaurant for severe allergies."
    )
    restaurants: list[Restaurant] = []
    dishes: list[Dish] = []
    items: list[Dish] = []
    total: int = 0
    eta_minutes: int = 0
    confirmation_id: str | None = None
    expires_at: float | None = None
    requires_extra_confirmation: bool = False
    confirmation_limit: int | None = None
    order_id: str | None = None
    status: str | None = None
    address: str | None = None
    checkout: str | None = None
    payment_status: str | None = None
    approved: bool = False


from storage import db, save_state
from copy import deepcopy

identity = ContextVar("identity")
turn_limits = ContextVar("turn_limits", default=None)


def digest(v):
    return hashlib.sha256(v.encode()).hexdigest()


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def read_state():
    with db() as c:
        row = c.execute(
            "SELECT state FROM users WHERE id=?", (identity.get(),)
        ).fetchone()
    return json.loads(row[0])


def run(fn, *, check_participants=False, after_save=None, **kwargs):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        uid = identity.get()
        s = c.lock_state(uid)
        old = deepcopy(s)
        if check_participants:
            for member, lines in s.get("group", {}).get("members", {}).items():
                participant = json.loads(
                    c.execute(
                        "SELECT state FROM users WHERE id=?", (member,)
                    ).fetchone()[0]
                )["profile"]
                for did in lines["items"]:
                    d = dishes[did]
                    check(
                        allowed(d, participant["diet"])
                        and not contains_allergen(d, participant["allergens"]),
                        "Participant preferences changed. Review the shared basket.",
                    )
        version = s.get("cart_version", 0)
        before = (dict(s["cart"]), dict(s["profile"]))
        result = fn(s, **kwargs)
        if before != (s["cart"], s["profile"]):
            s.pop("clarification", None)
            s["cart_version"] = version + 1
            if isinstance(result, Result) and not result.order_id:
                result.cart_version = version + 1
        save_state(c, uid, s, old)
        if after_save is not None:
            after_save(c, result)
        return result


def allowed(d, diet):
    return (
        diet == "nonveg"
        or d["veg_type"] == "veg"
        and (diet != "jain" or d["jain_friendly"])
        or diet == "eggetarian"
        and d["veg_type"] == "egg"
    )


def item(p, d, quantity=1):
    r = restaurants[d["restaurant_id"]]
    check(
        r["city"] == p["city"] and r["is_open"],
        "Restaurant closed or outside your city.",
    )
    check(
        allowed(d, p["diet"]) and not contains_allergen(d, p["allergens"]),
        "Blocked by diet or allergy settings.",
    )
    a, b = centers[p["city"]]
    if p.get("lat") != None and p.get("lng") != None:
        a, b = p["lat"], p["lng"]
    a, b, x, y = map(math.radians, (a, b, r["lat"], r["lng"]))
    h = (
        math.sin((a - x) / 2) ** 2
        + math.cos(a) * math.cos(x) * math.sin((b - y) / 2) ** 2
    )
    km = 12742 * math.asin(math.sqrt(min(1, max(0, h))))
    travel = math.ceil(km * 3)
    return Dish(
        **d,
        quantity=quantity,
        distance_km=round(km, 3),
        travel_minutes=travel,
        eta_minutes=d["prep_minutes"] + travel
    )


mcp = FastMCP(
    "Twiggy",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


@mcp.tool()
def search_restaurants(
    query: str = "",
    cuisine: str = "",
    veg: bool = False,
    max_price: Annotated[int, Field(ge=0)] | None = None,
    min_rating: Annotated[float, Field(ge=0, le=5)] = 0,
    max_eta: Annotated[int, Field(ge=0)] | None = None,
    diet: Diet | None = None,
    exclude_allergens: list[str] = [],
    min_spice: Annotated[int, Field(ge=0, le=5)] = 0,
    max_spice: Annotated[int, Field(ge=0, le=5)] = 5,
    city: str = "",
    restaurant_name: str = "",
    dish_name: str = "",
    min_price: Annotated[int, Field(ge=0)] = 0,
    max_distance_km: Annotated[float, Field(ge=0)] | None = None,
    veg_type: Literal["veg", "egg", "nonveg"] | None = None,
    within_budget: bool = False,
) -> Result:
    """Search open restaurants in your delivery city. Query matches dish names or separate restaurant hits. Use cuisine or restaurant_name for all eligible dishes there. Prices in INR per portion, distance in km, ETA in minutes. within_budget accounts for current cart."""
    args = locals().copy()
    state = read_state()
    if args.pop("within_budget"):
        available = (
            state.get("limits", {}).get("budget", state["profile"]["budget"])
            - cart(state).total
        )
        args["max_price"] = min(
            available, max_price if max_price is not None else available
        )
    return browse(state["profile"], **args)


def browse(
    profile,
    query="",
    cuisine="",
    veg=False,
    max_price=None,
    min_rating=0,
    max_eta=None,
    diet=None,
    exclude_allergens=(),
    min_spice=0,
    max_spice=5,
    city="",
    restaurant_name="",
    dish_name="",
    min_price=0,
    max_distance_km=None,
    veg_type=None,
):
    excluded = normalize_allergens(exclude_allergens)
    query, q_diet, price, minutes = parse_search(query)
    if minutes is not None:
        max_eta = minutes if max_eta is None else min(max_eta, minutes)
    if query in ("dessert", "desserts", "sweets", "mithai") and not cuisine:
        cuisine, query = "Desserts", ""
    if city and city.casefold() != profile["city"].casefold():
        raise ValueError("Change your delivery city to search that area.")
    found = []
    for rid, r in restaurants.items():
        if (
            restaurant_name
            and restaurant_name[-1].isdigit()
            and restaurant_name.casefold() != r["name"].casefold()
        ):
            continue
        if (
            r["city"] != profile["city"]
            or not r["is_open"]
            or r["rating"] < min_rating
            or cuisine.casefold() not in r["cuisine"].casefold()
            or not name_matches(restaurant_name, r["name"])
        ):
            continue
        hits = []
        compatible = False
        for d in menus[rid]:
            if (
                veg
                and d["veg_type"] != "veg"
                or veg_type
                and d["veg_type"] != veg_type
                or q_diet == "nonveg"
                and d["veg_type"] != "nonveg"
                or any(v and not allowed(d, v) for v in [diet, q_diet])
                or contains_allergen(d, excluded)
                or not min_spice <= d["spice_level"] <= max_spice
                or d["price"] < min_price
                or any(
                    cap is not None and d["price"] > cap for cap in (price, max_price)
                )
                or not name_matches(dish_name, d["name"])
            ):
                continue
            try:
                x = item(profile, d)
            except ValueError:
                continue
            if (
                max_eta is not None
                and x.eta_minutes > max_eta
                or max_distance_km is not None
                and x.distance_km > max_distance_km
            ):
                continue
            compatible = True
            if name_matches(query, d["name"]):
                hits.append(x)
        if (
            hits
            or compatible
            and query
            and (name_matches(query, r["name"]) or name_matches(query, r["cuisine"]))
        ):
            found.append(Restaurant(**r, matches=sorted(hits, key=lambda d: -d.rating)))
    return Result(restaurants=sorted(found, key=lambda r: (not r.matches, -r.rating)))


@mcp.tool()
def search_dishes(
    query: str = "",
    cuisine: str = "",
    veg: bool = False,
    max_price: Annotated[int, Field(ge=0)] | None = None,
    min_rating: Annotated[float, Field(ge=0, le=5)] = 0,
    max_eta: Annotated[int, Field(ge=0)] | None = None,
    diet: Diet | None = None,
    exclude_allergens: list[str] = [],
    min_spice: Annotated[int, Field(ge=0, le=5)] = 0,
    max_spice: Annotated[int, Field(ge=0, le=5)] = 5,
    city: str = "",
    restaurant_name: str = "",
    dish_name: str = "",
    min_price: Annotated[int, Field(ge=0)] = 0,
    max_distance_km: Annotated[float, Field(ge=0)] | None = None,
    veg_type: Literal["veg", "egg", "nonveg"] | None = None,
    within_budget: bool = False,
) -> Result:
    """Find compatible dish-name matches only, in INR. Use veg_type for exact category, diet for compatibility and within_budget for remaining profile budget."""
    rows = search_restaurants(**locals()).restaurants
    return Result(dishes=[d for r in rows for d in r.matches])


@mcp.tool()
def get_dish(dish_id: str) -> Result:
    """Read one open, local, compatible dish with price, distance and ETA."""
    check(dish_id in dishes, "Unknown dish.")
    return Result(dishes=[item(read_state()["profile"], dishes[dish_id])])


@mcp.tool()
def get_restaurant(restaurant_id: str) -> Result:
    """Get restaurant details and its eligible menu in your delivery area."""
    r = restaurants.get(restaurant_id)
    check(
        r and r["city"] == read_state()["profile"]["city"],
        "Unknown restaurant in this city.",
    )
    return Result(restaurants=[Restaurant(**r, matches=get_menu(restaurant_id).dishes)])


@mcp.tool()
def get_menu(restaurant_id: str) -> Result:
    """List eligible menu items by restaurant ID."""
    profile = read_state()["profile"]
    check(restaurant_id in menus, "Unknown restaurant.")
    available = []
    for dish in menus.get(restaurant_id, []):
        try:
            available.append(item(profile, dish))
        except ValueError:
            continue
    return Result(dishes=sorted(available, key=lambda d: -d.rating))


def delivery_address(profile):
    return (
        ", ".join(
            filter(
                None, (profile["address"], profile.get("locality"), profile.get("pin"))
            )
        )
        or profile["city"]
    )


def enforce_limits(result, limits):
    check(
        "budget" not in limits or result.total <= limits["budget"],
        "This exceeds your requested total. Choose fewer portions or clear the cart to reset the limit.",
    )
    check(
        limits.get("max_eta") is None or result.eta_minutes <= limits["max_eta"],
        "That would exceed your requested delivery time.",
    )
    for d in result.items:
        check(
            (not limits.get("diet") or allowed(dishes[d.id], limits["diet"]))
            and not contains_allergen(
                dishes[d.id], limits.get("exclude_allergens", [])
            ),
            "This conflicts with the dietary limits for this cart.",
        )


def cart(s):
    items = [item(s["profile"], dishes[k], q) for k, q in s["cart"].items()]
    subtotal = sum(i.price * i.quantity for i in items)
    rid = items[0].restaurant_id if items else None
    return Result(
        items=items,
        subtotal=subtotal,
        total=subtotal,
        cart_version=s.get("cart_version", 0),
        restaurant_id=rid,
        restaurant_name=restaurants[rid]["name"] if rid else None,
        delivery_address=delivery_address(s["profile"]),
        eta_minutes=max((i.eta_minutes for i in items), default=0),
        address=delivery_address(s["profile"]),
    )


@mcp.tool()
def view_cart() -> Result:
    """Read current cart."""
    return cart(read_state())


@mcp.tool()
def add_to_cart(
    dish_id: str = "",
    quantity: Annotated[int, Field(ge=0, le=99)] = 1,
    mode: Literal["add", "set", "replace", "swap", "restore"] = "add",
    replace_dish_id: str = "",
    order_id: str = "",
) -> Result:
    """Add dish_id, set its quantity (zero removes), or replace the cart. Swap changes only replace_dish_id. Restore uses just order_id with an empty cart and never places an order."""

    def edit(s):
        if turn_limits.get() is not None:
            s["limits"] = turn_limits.get()
        check(bool(replace_dish_id) == (mode == "swap"), "Specify one dish to swap.")
        check(
            bool(order_id) == (mode == "restore"), "Order ID required only for restore."
        )
        check(
            quantity > 0 or mode == "set",
            "Use a positive quantity or set zero to remove a line.",
        )
        if mode == "restore":
            check(not dish_id and quantity == 1, "Use just order_id to restore a cart.")
            check(not s["cart"], "Clear your cart before reordering.")
            check(order_id in s["orders"], "Order not found.")
            s["cart"] = {i["id"]: i["quantity"] for i in s["orders"][order_id]["items"]}
            s.pop("group", None)
        else:
            check(
                dish_id in dishes and 0 <= quantity <= 99, "Invalid dish or quantity."
            )
            if mode == "replace":
                s["cart"] = {}
            c = s["cart"]
            if mode == "swap":
                check(
                    replace_dish_id in c and quantity > 0,
                    "Cart changed. Which dish should I swap?",
                )
                del c[replace_dish_id]
            n = quantity + (c.get(dish_id, 0) if mode in ("add", "swap") else 0)
            check(n <= 99, "Maximum 99 portions.")
            if n:
                c[dish_id] = n
            else:
                c.pop(dish_id, None)
        result = cart(s)
        if mode != "replace":
            enforce_limits(result, s.get("limits", {}))
        if s.get("group") and s["group"]["expires"] <= time.time():
            s.pop("group")
        if s.get("group") and any(
            s["cart"].get(k, 0) < v for k, v in shared_quantities(s).items()
        ):
            raise ValueError(
                "A guest owns those portions. Close the group to edit their items."
            )
        check(
            len({i.restaurant_id for i in result.items}) <= 1,
            "Choose one restaurant per order.",
        )
        if s.get("group") and any(
            i.restaurant_id != s["group"]["rid"] for i in result.items
        ):
            s.pop("group")
        if not s["cart"] or mode in ("replace", "restore"):
            s.pop("limits", None)
        s.pop("options", None)
        s.pop("preview", None)
        s.pop("pending", None)
        return result

    return run(edit)


def shared_quantities(s):
    from collections import Counter

    total = Counter()
    for member in s.get("group", {}).get("members", {}).values():
        total.update(member["items"])
    return total


@mcp.tool()
def clear_cart() -> Result:
    """Clear the current user's entire basket, close invitations and invalidate approval."""

    def clear(s):
        s["cart"] = {}
        for key in ("group", "pending", "preview", "limits", "options", "clarification"):
            s.pop(key, None)
        return cart(s)

    return run(clear)


@mcp.tool()
def update_cart(dish_id: str, quantity: Annotated[int, Field(ge=0, le=99)]) -> Result:
    """Set portion count on a cart line. Zero removes the line."""
    return add_to_cart(dish_id, quantity, mode="set")


@mcp.tool()
def remove_from_cart(dish_id: str) -> Result:
    """Remove a dish from your basket."""
    return update_cart(dish_id, 0)


@mcp.tool()
def get_profile() -> Result:
    """Read your saved delivery, budget, diet, spice and allergen preferences."""
    return Result(profile=Profile(**read_state()["profile"]))


@mcp.tool()
def get_favourites() -> Result:
    """List your saved restaurant IDs."""
    return Result(favourites=read_state().get("saved", []))


@mcp.tool()
def get_order_history() -> Result:
    """List your order IDs newest first. Use track_order for item details."""
    return Result(order_ids=list(reversed(read_state()["orders"])))


@mcp.tool()
def reorder(order_id: str) -> Result:
    """Restore an eligible past order to an empty cart at current prices. Never submits it."""
    return add_to_cart(mode="restore", order_id=order_id)


def checkout_mode():
    return os.getenv("CHECKOUT_MODE", "demo")


@mcp.tool()
def preview_order() -> Result:
    """Show full summary. Ask for explicit yes before placing. Above budget or ₹2000 ask twice."""

    def preview(s):
        r = cart(s)
        check(r.items, "Cart empty.")
        enforce_limits(r, s.get("limits", {}))
        r.confirmation_limit = min(
            2000, s["profile"]["budget"], s.get("limits", {}).get("budget", 2000)
        )
        r.requires_extra_confirmation = r.total > r.confirmation_limit
        r.confirmation_id = secrets.token_urlsafe(32)
        r.checkout = checkout_mode()
        check(
            r.checkout in ("demo", "stripe_test", "stripe_live"),
            "Checkout unavailable.",
        )
        check(
            not s.get("evaluation") or r.checkout != "stripe_live",
            "Live checkout is unavailable for evaluation accounts.",
        )
        r.expires_at = time.time() + 300
        s["preview"] = dict(
            r.model_dump(), owner=identity.get(), profile_snapshot=dict(s["profile"])
        )
        s.pop("pending", None)
        return r

    return run(preview, check_participants=True)


def cart_for_confirmation(s, confirmation_id):
    p = s.get("preview")
    check(
        p
        and p.get("owner") == identity.get()
        and p.get("profile_snapshot") == s["profile"]
        and p["confirmation_id"] == confirmation_id
        and p["expires_at"] > time.time()
        and p.get("checkout") == checkout_mode(),
        "Preview again. Confirmation invalid or expired.",
    )
    check(
        (s.get("evaluation") and checkout_mode() == "demo")
        or s["profile"]["address"].strip(),
        "Add a delivery address before checkout.",
    )
    r = cart(s)
    enforce_limits(r, s.get("limits", {}))
    check(
        r.cart_version == p.get("cart_version")
        and r.model_dump()["items"] == p["items"]
        and r.total == p["total"]
        and r.address == p["address"],
        "Cart changed. Request a new preview.",
    )
    return p, r


def commit_order(s, r):
    r.order_id = secrets.token_hex(10)
    r.status = "PLACED"
    now = time.time()
    r.timeline = [Event(status="PLACED", at=now)]
    s["orders"][r.order_id] = dict(r.model_dump(), created=now)
    s["cart"] = {}
    for key in ("group", "limits", "options", "preview", "pending"):
        s.pop(key, None)
    return r


@mcp.tool()
def place_order(confirmation_id: str, extra_confirmed: bool = False) -> Result:
    """Only after explicit approval. First omit extra_confirmed. If challenged ask again and only then send extra_confirmed=true with the same ID. Stripe checkout requires payment verification on the site."""

    def place(s):
        p, r = cart_for_confirmation(s, confirmation_id)
        if p["requires_extra_confirmation"] and not (
            p.get("asked") and extra_confirmed
        ):
            # Only an ordinary first approval arms the distinct second operation.
            if not extra_confirmed:
                p["asked"] = True
            return Result(**p)
        if p["checkout"] in ("stripe_test", "stripe_live"):
            p["approved"] = True
            return Result(**p)
        check(p["checkout"] == "demo", "Checkout unavailable.")
        r.payment_status = "demo"
        return commit_order(s, r)

    return run(place, check_participants=True)


def status(s, oid, cancel=False):
    orders = s["orders"]
    o = orders.get(oid or next(reversed(orders), None))
    check(o, "No matching order.")
    stages = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    now = time.time()
    end = o.get("cancelled_at", o["created"] if o["status"] == "CANCELLED" else now)
    index = max(0, min(4, int((end - o["created"]) / 60)))
    if o["status"] != "CANCELLED":
        o["status"] = stages[index]
    if cancel:
        check(
            o.get("payment_status") != "paid_verified",
            "Contact the merchant to cancel and refund a paid order.",
        )
        check(o["status"] in ("PLACED", "ACCEPTED"), "Cancellation window closed.")
        o.update(status="CANCELLED", cancelled_at=now)
    o["timeline"] = [
        dict(status=st, at=o["created"] + i * 60)
        for i, st in enumerate(stages[: index + 1])
    ]
    if o["status"] == "CANCELLED":
        o["timeline"].append(dict(status="CANCELLED", at=o.get("cancelled_at", end)))
    return Result(**o)


@mcp.tool()
def track_order(order_id: str = "") -> Result:
    """Look up an order or the latest order."""
    return status(read_state(), order_id)


@mcp.tool()
def cancel_order(order_id: str) -> Result:
    """Cancel a placed or accepted order."""
    check(order_id, "Order ID required.")
    return run(status, oid=order_id, cancel=True)


tools = {
    f.__name__: f
    for f in [
        search_dishes,
        get_restaurant,
        get_dish,
        get_profile,
        get_order_history,
        reorder,
        get_favourites,
        update_cart,
        remove_from_cart,
        clear_cart,
        search_restaurants,
        get_menu,
        add_to_cart,
        view_cart,
        preview_order,
        place_order,
        track_order,
        cancel_order,
    ]
}
