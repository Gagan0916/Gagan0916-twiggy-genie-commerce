import json, math, time, secrets, os, sqlite3, hashlib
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


def catalog(name):
    return {i["id"]: i for i in json.load(open("twiggy_genie_v1/" + name + ".json"))}


restaurants = catalog("restaurants")
for r in restaurants.values():
    r.pop("description")
dishes = catalog("dishes")
menus = {k: [] for k in restaurants}
for d in dishes.values():
    menus[d["restaurant_id"]].append(d)
add_branches(centers, restaurants, dishes, menus)
allergy = {"peanut", "tree_nut", "gluten", "soy", "dairy", "shellfish", "egg"}
Diet = Literal["veg", "nonveg", "jain", "eggetarian"]


def normalize_allergens(values: list[str]) -> list[str]:
    names = set()
    for raw in values:
        name = "_".join(raw.lower().replace("-", " ").split()).removesuffix("s")
        if name == "nut":
            names.update(("tree_nut", "peanut"))
        else:
            names.add("dairy" if name == "milk" else name)
    if names - allergy:
        raise ValueError("Unsupported allergen")
    return sorted(names)


def contains_allergen(dish, blocked):
    return bool(set(blocked).intersection(dish["allergens"])) or (
        "egg" in blocked and dish["veg_type"] == "egg"
    )


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    city: str
    diet: Diet
    address: str = Field(default="", max_length=300)
    locality: str = Field(default="", max_length=100)
    pin: str = Field(default="", pattern=r"^(?:[1-9][0-9]{5})?$")
    budget: int = Field(default=500, gt=0)
    allergens: list[str] = []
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


class Dish(BaseModel):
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


class Result(BaseModel):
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


def db():
    conn = sqlite3.connect(os.getenv("DATABASE", "twiggy.db"), timeout=10)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE,password TEXT,state TEXT)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user TEXT,expires REAL)"
    )
    return conn


identity = ContextVar("identity")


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


def run(fn, **kwargs):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        uid = identity.get()
        s = json.loads(
            c.execute("SELECT state FROM users WHERE id=?", (uid,)).fetchone()[0]
        )
        result = fn(s, **kwargs)
        c.execute("UPDATE users SET state=? WHERE id=?", (json.dumps(s), uid))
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
    km = 111 * math.hypot(a - r["lat"], (b - r["lng"]) * math.cos(math.radians(a)))
    travel = math.ceil(km * 3)
    return Dish(
        **d,
        quantity=quantity,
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
) -> Result:
    """Search open nearby restaurants and safe dishes. Prices in INR per portion, ETA in minutes. Pass dish or restaurant name as query."""

    return browse(
        read_state()["profile"],
        query,
        cuisine,
        veg,
        max_price,
        min_rating,
        max_eta,
        diet,
        exclude_allergens,
        min_spice,
        max_spice,
    )


def browse(
    profile: dict,
    query: str = "",
    cuisine: str = "",
    veg: bool = False,
    max_price: int | None = None,
    min_rating: float = 0,
    max_eta: int | None = None,
    diet: Diet | None = None,
    exclude_allergens: list[str] = [],
    min_spice: int = 0,
    max_spice: int = 5,
) -> Result:
    """Search open nearby restaurants and safe dishes. Prices in INR per portion, ETA in minutes. Pass dish or restaurant name as query."""

    excluded = normalize_allergens(exclude_allergens)

    found = []
    for rid, r in restaurants.items():
        if (
            r["city"] != profile["city"]
            or not r["is_open"]
            or r["rating"] < min_rating
            or cuisine.lower() not in r["cuisine"].lower()
        ):
            continue
        matches = []
        for d in menus[rid]:
            if (
                query.lower()
                not in (r["name"] + " " + r["cuisine"] + " " + d["name"]).lower()
            ):
                continue
            if (
                veg
                and d["veg_type"] != "veg"
                or diet
                and not allowed(d, diet)
                or contains_allergen(d, excluded)
                or not min_spice <= d["spice_level"] <= max_spice
            ):
                continue
            try:
                x = item(profile, d)
            except ValueError:
                continue
            if (max_price is None or x.price <= max_price) and (
                max_eta is None or x.eta_minutes <= max_eta
            ):
                matches.append(x)
        if matches:
            found.append(
                Restaurant(**r, matches=sorted(matches, key=lambda i: -i.rating))
            )
    return Result(restaurants=sorted(found, key=lambda r: -r.rating))


@mcp.tool()
def get_menu(restaurant_id: str) -> Result:
    """List eligible menu items by restaurant ID."""
    profile = read_state()["profile"]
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


def cart(s):
    items = [item(s["profile"], dishes[k], q) for k, q in s["cart"].items()]
    return Result(
        items=items,
        total=sum(i.price * i.quantity for i in items),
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
        check(bool(replace_dish_id) == (mode == "swap"), "Specify one dish to swap.")
        check(
            bool(order_id) == (mode == "restore"), "Order ID required only for restore."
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


def checkout_mode():
    return os.getenv("CHECKOUT_MODE", "demo")


@mcp.tool()
def preview_order() -> Result:
    """Show full summary. Ask for explicit yes before placing. Above budget or ₹2000 ask twice."""

    def preview(s):
        r = cart(s)
        check(r.items, "Cart empty.")
        r.confirmation_limit = min(
            2000, s["profile"]["budget"], s.get("limits", {}).get("budget", 2000)
        )
        r.requires_extra_confirmation = r.total > r.confirmation_limit
        r.confirmation_id = secrets.token_urlsafe(32)
        r.checkout = checkout_mode()
        check(r.checkout in ("demo", "stripe_test"), "Checkout unavailable.")
        r.expires_at = time.time() + 300
        s["preview"] = r.model_dump()
        s.pop("pending", None)
        return r

    return run(preview)


def cart_for_confirmation(s, confirmation_id):
    p = s.get("preview")
    check(
        p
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
    check(
        r.model_dump()["items"] == p["items"]
        and r.total == p["total"]
        and r.address == p["address"],
        "Cart changed.",
    )
    return p, r


def commit_order(s, r):
    r.order_id = secrets.token_hex(10)
    r.status = "PLACED"
    s["orders"][r.order_id] = dict(r.model_dump(), created=time.time())
    s["cart"] = {}
    for key in ("group", "limits", "options", "preview", "pending"):
        s.pop(key, None)
    return r


@mcp.tool()
def place_order(confirmation_id: str, extra_confirmed: bool = False) -> Result:
    """Only after explicit approval. For expensive orders ask twice. Test checkout requires payment verification on the site."""

    def place(s):
        p, r = cart_for_confirmation(s, confirmation_id)
        if p["requires_extra_confirmation"] and not (
            p.get("asked") and extra_confirmed
        ):
            p["asked"] = True
            return Result(**p)
        if p["checkout"] == "stripe_test":
            p["approved"] = True
            return Result(**p)
        check(p["checkout"] == "demo", "Checkout unavailable.")
        r.payment_status = "demo"
        return commit_order(s, r)

    return run(place)


def status(s, oid, cancel=False):
    orders = s["orders"]
    o = orders.get(oid or next(reversed(orders), None))
    check(o, "No matching order.")
    if o["status"] != "CANCELLED":
        o["status"] = [
            "PLACED",
            "ACCEPTED",
            "PREPARING",
            "OUT_FOR_DELIVERY",
            "DELIVERED",
        ][max(0, min(4, int((time.time() - o["created"]) / 60)))]
    if cancel:
        check(o["status"] in ("PLACED", "ACCEPTED"), "Cancellation window closed.")
        o["status"] = "CANCELLED"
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
