import asyncio, json, time, secrets, hashlib
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse
from pydantic import BaseModel, Field, validate_call
from commerce import Profile, identity, mcp, db, digest, run, tools, track_order
from genie import Genie
from groups import router, active_group
from commerce import read_state, cart, browse, status, restaurants, centers
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware

from collections import Counter
from functools import lru_cache
from weakref import WeakValueDictionary

requests_by_ip = Counter()
window = 0
remote = mcp.streamable_http_app()
app = FastAPI(lifespan=remote.router.lifespan_context)
app.include_router(router)
app.mount("/static", StaticFiles(directory="static"), name="static")


class ResponseCompression(GZipMiddleware):
    async def __call__(self, scope, receive, send):
        # Avoid buffering streamed chat, tracking events, and MCP packets.
        if scope.get("path") in ("/api/chat", "/api/events", "/mcp"):
            return await self.app(scope, receive, send)
        return await super().__call__(scope, receive, send)


app.add_middleware(ResponseCompression, minimum_size=1500)


@app.middleware("http")
async def auth(req: Request, next_call):
    global window
    minute = int(time.time() / 60)
    if minute != window:
        requests_by_ip.clear()
        window = minute
    if req.url.path in [
        "/api/login",
        "/api/signup",
        "/api/eval/token",
        "/api/guest",
        "/api/register",
        "/api/chat",
        "/api/groups/visit",
    ]:
        key = (req.client.host if req.client else "unknown", req.url.path)
        requests_by_ip[key] += 1
        if requests_by_ip[key] > (
            15 if req.url.path in ["/api/login", "/api/signup"] else 90
        ):
            return JSONResponse(
                {"detail": "Too many requests. Retry in one minute."}, 429
            )
    if not req.url.path.startswith("/static/") and req.url.path not in [
        "/api/catalog",
        "/api/guest",
        "/",
        "/api/signup",
        "/api/login",
        "/api/eval/token",
        "/docs",
        "/openapi.json",
        "/health",
    ]:
        header = req.headers.get("authorization", "")
        with db() as c:
            row = c.execute(
                "SELECT user FROM sessions WHERE token=? AND expires>?",
                (digest(header.removeprefix("Bearer ")), time.time()),
            ).fetchone()
        if not header.startswith("Bearer ") or not row:
            return JSONResponse({"detail": "Sign in again"}, 401)
        identity.set(row[0])
    response = await next_call(req)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Cache-Control"] = (
        "public, max-age=86400"
        if req.url.path.endswith((".woff2", ".webp", ".svg"))
        else "no-cache" if req.url.path.startswith("/static/") else "no-store"
    )
    if req.url.path == "/":
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'"
        )
    return response


@app.get("/")
def home():
    return FileResponse("index.html")


@app.get("/health")
def health():
    return {"ok": True}


class Login(BaseModel):
    email: str = Field(min_length=3, max_length=180)
    password: str = Field(min_length=10, max_length=200)


class Signup(Login):
    profile: Profile


def hashed(uid, pw):
    return hashlib.scrypt(pw.encode(), salt=uid.encode(), n=16384, r=8, p=1).hex()


def issue(c, uid):
    token = secrets.token_urlsafe(40)
    c.execute(
        "INSERT INTO sessions VALUES(?,?,?)",
        (digest(token), uid, time.time() + 86400 * 30),
    )
    return {"token": token}


def create(profile, user=None, guest=False):
    uid = secrets.token_hex(16)
    with db() as c:
        cursor = c.execute(
            "INSERT OR IGNORE INTO users VALUES(?,?,?,?)",
            (
                uid,
                user.email.lower() if user else None,
                hashed(uid, user.password) if user else None,
                json.dumps(
                    dict(
                        profile=profile.model_dump(),
                        cart={},
                        orders={},
                        guest=guest,
                        saved=[],
                    )
                ),
            ),
        )
        if not cursor.rowcount:
            raise HTTPException(409, "Email already registered")
        return issue(c, uid)


@app.get("/api/catalog")
@lru_cache(maxsize=6)
def catalog(city: str = "Bengaluru"):
    if city not in centers:
        raise HTTPException(422, "Choose one of the six available cities.")
    return browse(Profile(city=city, diet="nonveg").model_dump())


@app.post("/api/guest")
def guest(profile: Profile):
    return create(profile, guest=True)


@app.post("/api/register")
def register(user: Login):
    """Upgrade a temporary guest account and rotate its credentials."""
    uid = identity.get()
    password = hashed(uid, user.password)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        state = json.loads(
            c.execute("SELECT state FROM users WHERE id=?", (uid,)).fetchone()[0]
        )
        if not state.get("guest"):
            raise HTTPException(409, "This session cannot be upgraded.")
        state["guest"] = False
        updated = c.execute(
            "UPDATE OR IGNORE users SET state=?, email=?, password=? WHERE id=?",
            (json.dumps(state), user.email.strip().lower(), password, uid),
        )
        if not updated.rowcount:
            raise HTTPException(409, "Email already registered. Try signing in.")
        c.execute("DELETE FROM sessions WHERE user=?", (uid,))
        return issue(c, uid)


@app.get("/api/me")
def me():
    state = read_state()
    recent = []
    for oid in reversed(state["orders"]):
        order = status(state, oid)
        recent.append(
            dict(**order.model_dump(), created=state["orders"][oid]["created"])
        )
    return dict(
        profile=state["profile"],
        group=active_group(state),
        guest=state.get("guest", False),
        saved=state.get("saved", []),
        orders=recent,
        cart=cart(state),
    )


@app.put("/api/saved/{rid}")
def save_restaurant(rid: str, saved: bool):
    if rid not in restaurants:
        raise HTTPException(404, "Unknown restaurant.")

    def change(s):
        ids = set(s.get("saved", []))
        if saved:
            ids.add(rid)
        else:
            ids.discard(rid)
        s["saved"] = sorted(ids)
        return s["saved"]

    return run(change)


@app.post("/api/reorder/{oid}")
def reorder(oid: str):
    def restore(s):
        if s["cart"]:
            raise HTTPException(409, "Clear your cart before reordering.")
        if oid not in s["orders"]:
            raise HTTPException(404, "Order not found.")
        s["cart"] = {i["id"]: i["quantity"] for i in s["orders"][oid]["items"]}
        s.pop("group", None)
        s.pop("limits", None)
        s.pop("options", None)
        s.pop("pending", None)
        s.pop("preview", None)
        return cart(s)

    try:
        return run(restore)
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.post("/api/signup")
def signup(user: Signup):
    return create(user.profile, user)


@app.post("/api/eval/token")
def token(profile: Profile):
    return create(profile)


@app.post("/api/login")
def login(user: Login):
    with db() as c:
        row = c.execute(
            "SELECT id,password FROM users WHERE email=?", (user.email.lower(),)
        ).fetchone()
        if not row or not secrets.compare_digest(row[1], hashed(row[0], user.password)):
            raise HTTPException(401, "Invalid login")
        return issue(c, row[0])


@app.post("/api/logout")
def logout(req: Request):
    with db() as c:
        c.execute(
            "DELETE FROM sessions WHERE token=?",
            (digest(req.headers["authorization"][7:]),),
        )
    return {}


@app.get("/api/profile")
def profile():
    return read_state()["profile"]


@app.put("/api/profile")
def update(p: Profile, clear: bool = False):
    def save(s):
        s["profile"] = p.model_dump()
        if clear:
            s["cart"] = {}
            s.pop("limits", None)
        try:
            cart(s)
        except ValueError:
            raise HTTPException(
                409, "Your new profile conflicts with your cart. Clear it and save?"
            )
        if clear or (
            s.get("group") and restaurants[s["group"]["rid"]]["city"] != p.city
        ):
            s.pop("group", None)
        s.pop("options", None)
        s.pop("pending", None)
        s.pop("preview", None)

    run(save)
    return p


@app.post("/api/tools/{name}")
def commerce(name: str, args: dict):
    if name not in tools:
        raise HTTPException(404)
    try:
        return validate_call(tools[name])(**args)
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))


class Message(BaseModel):
    text: str = Field(max_length=800)
    veg_only: bool = False


locks = WeakValueDictionary()


@app.post("/api/chat")
async def chat(msg: Message):
    async with locks.setdefault(identity.get(), asyncio.Lock()):
        g = Genie(veg_only=msg.veg_only)
        try:
            reply = await asyncio.to_thread(g.answer, msg.text)
        except ValueError as e:
            reply = str(e)

    async def stream():
        for name in g.trace:
            yield json.dumps({"tool": name}) + "\n"
        yield json.dumps(
            {"picks": g.cards, "checks": g.checks, "approval": g.requires_approval}
        ) + "\n"
        for word in reply.split():
            yield json.dumps({"word": word + " "}) + "\n"
            await asyncio.sleep(0.018)

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@app.get("/api/events")
async def events():
    async def stream():
        previous = ""
        while True:
            try:
                o = await asyncio.to_thread(track_order)
                if previous != o.order_id + o.status:
                    previous = o.order_id + o.status
                    yield "data: " + previous + "\n\n"
            except ValueError:
                pass
            yield ": alive\n\n"
            await asyncio.sleep(6)

    return StreamingResponse(stream(), media_type="text/event-stream")


app.mount("/", remote)
