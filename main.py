import os, asyncio, json, time, secrets
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse
from pydantic import BaseModel, Field, validate_call
from commerce import (
    remember_address,
    CITIES,
    Profile,
    identity,
    mcp,
    db,
    digest,
    run,
    tools,
    add_to_cart,
)
from storage import project
from genie import Genie, usual_order
from payments import router as payments_router, settings as checkout_settings
from recovery import (
    router as recovery_router,
    AccountEmail,
    Password,
    hashed,
    mail_ready,
)
from contextlib import asynccontextmanager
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


@asynccontextmanager
async def lifespan(application):
    if os.getenv("APP_ENV") == "production":
        # Establish storage and run migrations before accepting production traffic.
        await asyncio.to_thread(health)
    if os.getenv("CHECKOUT_MODE", "demo") != "demo":
        checkout_settings()
    async with remote.router.lifespan_context(application):
        yield


app = FastAPI(lifespan=lifespan)
app.include_router(recovery_router)
app.include_router(router)
app.include_router(payments_router)
app.mount("/static", StaticFiles(directory="static"), name="static")


class ResponseCompression(GZipMiddleware):
    async def __call__(self, scope, receive, send):
        # Avoid buffering streamed chat, tracking events, and MCP packets.
        if scope.get("path") in ("/api/chat", "/api/events", "/mcp"):
            return await self.app(scope, receive, send)
        return await super().__call__(scope, receive, send)


app.add_middleware(ResponseCompression, minimum_size=1500)


from fastapi.exceptions import RequestValidationError


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    # Do not reflect raw fields such as passwords, invite codes or tokens.
    return JSONResponse(
        {"detail": [{"loc": e["loc"], "msg": e["msg"]} for e in exc.errors()]}, 422
    )


def lookup_session(header):
    with db() as c:
        return c.execute(
            'SELECT "user" FROM sessions WHERE token=? AND expires>?',
            (digest(header[7:]), time.time()),
        ).fetchone()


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
        "/api/recovery/request",
        "/api/recovery/reset",
        "/api/recovery/backup",
        "/api/checkout/start",
        "/api/checkout/verify",
    ]:
        key = (req.client.host if req.client else "unknown", req.url.path)
        requests_by_ip[key] += 1
        if requests_by_ip[key] > (
            15
            if req.url.path in ["/api/login", "/api/signup"]
            or req.url.path.startswith("/api/recovery/")
            else 90
        ):
            return JSONResponse(
                {"detail": "Too many requests. Retry in one minute."}, 429
            )
    if not req.url.path.startswith("/static/") and req.url.path not in [
        "/api/recovery/request",
        "/api/recovery/reset",
        "/api/checkout/webhook",
        "/api/capabilities",
        "/api/catalog",
        "/api/cities",
        "/api/guest/resume",
        "/index.html",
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
        row = (
            await asyncio.to_thread(lookup_session, header)
            if header.startswith("Bearer ")
            else None
        )
        if not row:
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
    if req.url.path in ("/", "/index.html"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'"
        )
    return response


@app.api_route("/index.html", methods=["GET", "HEAD"], include_in_schema=False)
@app.head("/", include_in_schema=False)
@app.get("/")
def home():
    return FileResponse("index.html")


@app.get("/health")
def health():
    with db() as c:
        c.execute("SELECT 1")
    return {"ok": True}


@app.get("/api/capabilities")
def capabilities():
    return {
        "email_recovery": mail_ready(),
        "checkout": os.getenv("CHECKOUT_MODE", "demo"),
        "persistent": bool(os.getenv("DATABASE_URL")),
    }


class Login(AccountEmail, Password):
    pass


class Signup(Login):
    profile: Profile


def issue(c, uid):
    token = secrets.token_urlsafe(40)
    c.execute(
        "INSERT INTO sessions VALUES(?,?,?)",
        (digest(token), uid, time.time() + 86400 * 30),
    )
    return {"token": token}


def create(profile, user=None, guest=False, evaluation=False):
    uid = secrets.token_hex(16)
    state = dict(
        profile=profile.model_dump(),
        cart={},
        orders={},
        guest=guest,
        evaluation=evaluation,
        saved=[],
        cart_version=0,
    )
    remember_address(state)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if user and c.postgres:
            c.execute("SELECT pg_advisory_xact_lock(hashtext(?))", (user.email,))
        cursor = c.execute(
            "INSERT INTO users VALUES(?,?,?,?) ON CONFLICT DO NOTHING",
            (
                uid,
                user.email.lower() if user else None,
                hashed(uid, user.password) if user else None,
                json.dumps(state),
            ),
        )
        if not cursor.rowcount:
            raise HTTPException(409, "Email already registered")
        project(c, uid, state)
        return issue(c, uid)


@app.get("/api/cities")
def cities():
    return dict(sorted(centers.items()))


@app.get("/api/catalog")
@lru_cache(maxsize=12)
def catalog(city: str = "Bengaluru"):
    if city not in centers:
        raise HTTPException(422, "Choose an available city.")
    return browse(Profile(city=city, diet="nonveg").model_dump())


@app.post("/api/guest")
def guest(profile: Profile):
    return create(profile, guest=True)


GUEST_COOKIE = "twiggy-guest"
GUEST_PATH = "/api/guest/resume"


def clear_guest_cookie(response):
    response.delete_cookie(
        GUEST_COOKIE, path=GUEST_PATH, httponly=True, samesite="strict"
    )


@app.put("/api/guest/remember")
def remember_guest(req: Request, response: Response, enabled: bool):
    if not read_state().get("guest"):
        raise HTTPException(409, "Guest session required.")
    if enabled:
        response.set_cookie(
            GUEST_COOKIE,
            req.headers["authorization"][7:],
            max_age=86400,
            httponly=True,
            secure=req.url.scheme == "https",
            samesite="strict",
            path=GUEST_PATH,
        )
    else:
        clear_guest_cookie(response)
    return {}


@app.post(GUEST_PATH)
def resume_guest(req: Request, response: Response):
    # This cookie never authorizes commerce operations. Only a same-origin
    # script can request the token, and upgrading an account revokes it.
    if req.headers.get("x-twiggy-resume") != "1":
        raise HTTPException(403, "Use the storefront to resume.")
    raw = req.cookies.get(GUEST_COOKIE)
    if raw:
        with db() as c:
            row = c.execute(
                'SELECT state FROM sessions JOIN users ON users.id=sessions."user" '
                "WHERE token=? AND expires>?",
                (digest(raw), time.time()),
            ).fetchone()
        if row and json.loads(row[0]).get("guest"):
            return {"token": raw}
        clear_guest_cookie(response)
    return {"token": None}


@app.post("/api/register")
def register(user: Login, response: Response):
    """Upgrade a temporary guest account and rotate its credentials."""
    uid = identity.get()
    password = hashed(uid, user.password)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        state = c.lock_state(uid)
        if not state.get("guest"):
            raise HTTPException(409, "This session cannot be upgraded.")
        state["guest"] = False
        if c.postgres:
            c.execute("SELECT pg_advisory_xact_lock(hashtext(?))", (user.email,))
        if c.execute("SELECT 1 FROM users WHERE email=?", (user.email,)).fetchone():
            raise HTTPException(409, "Email already registered.")
        updated = c.execute(
            "UPDATE users SET state=?, email=?, password=? WHERE id=?",
            (json.dumps(state), user.email.strip().lower(), password, uid),
        )
        if not updated.rowcount:
            raise HTTPException(409, "Email already registered. Try signing in.")
        c.execute('DELETE FROM sessions WHERE "user"=?', (uid,))
        clear_guest_cookie(response)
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
    with db() as c:
        reviews = c.execute(
            "SELECT amount,reference FROM checkout_attempts WHERE owner=? AND state='review' ORDER BY updated DESC",
            (identity.get(),),
        ).fetchall()
        email = c.execute(
            "SELECT email FROM users WHERE id=?", (identity.get(),)
        ).fetchone()[0]
    remembered = [
        o
        for o in recent
        if o["status"] != "CANCELLED"
        and o["created"] > state.get("memory_since", 0)
        and state["profile"].get("memory_enabled", True)
    ]
    from statistics import median
    from commerce import item, dishes

    freq = Counter()
    for order in remembered:
        for d in order["items"]:
            try:
                line = item(state["profile"], dishes[d["id"]])
            except (KeyError, ValueError):
                continue
            freq[line.name] += d["quantity"]
    return dict(
        memory=dict(
            frequent=freq.most_common(5),
            typical_total=(
                median([o["total"] for o in remembered]) if remembered else None
            ),
        ),
        checkout=os.getenv("CHECKOUT_MODE", "demo"),
        payment_reviews=[dict(amount=n, reference=ref[:12]) for n, ref in reviews],
        user_id=identity.get(),
        email=email,
        addresses=state.get("addresses", []),
        conversation=state.get("conversation", []),
        offline=not bool(os.getenv("OPENAI_API_KEY")),
        pending=bool(
            state.get("pending")
            and state.get("preview", {}).get("expires_at", 0) > time.time()
        ),
        second=state.get("preview", {}).get("asked", False),
        profile=state["profile"],
        group=active_group(state),
        guest=state.get("guest", False),
        saved=state.get("saved", []),
        orders=recent,
        usual=usual_order(state),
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
    try:
        return add_to_cart(mode="restore", order_id=oid)
    except ValueError as e:
        raise HTTPException(404 if str(e) == "Order not found." else 409, str(e))


@app.post("/api/signup")
def signup(user: Signup):
    return create(user.profile, user)


@app.post("/api/eval/token")
def token(profile: Profile):
    if profile.city not in CITIES:
        raise HTTPException(422, "Use one of the six official cities.")
    return create(profile, evaluation=True)


@app.post("/api/login")
def login(user: Login, response: Response):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT id,password FROM users WHERE email=?"
            + (" FOR UPDATE" if c.postgres else ""),
            (user.email,),
        ).fetchone()
        if not row or not secrets.compare_digest(row[1], hashed(row[0], user.password)):
            raise HTTPException(401, "Invalid login")
        clear_guest_cookie(response)
        return issue(c, row[0])


@app.post("/api/logout")
def logout(req: Request, response: Response):
    clear_guest_cookie(response)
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
        if s.get("evaluation") and p.city not in CITIES:
            raise HTTPException(422, "Choose an official evaluation city.")
        remember_address(s)
        s["profile"] = p.model_dump()
        remember_address(s)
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


@app.delete("/api/addresses/{index}")
def forget_address(index: int):
    def forget(s):
        if not 0 <= index < len(s.get("addresses", [])):
            raise HTTPException(404, "Address not found.")
        entry = s["addresses"].pop(index)
        if all(s["profile"].get(k) == v for k, v in entry.items()):
            s["profile"].update(address="", locality="", pin="", lat=None, lng=None)
            for key in ("options", "preview", "pending"):
                s.pop(key, None)

    run(forget)
    return {}


@app.delete("/api/memory")
def forget_memory():
    def forget(s):
        s["memory_since"] = time.time()
        s["profile"].update(spice=None, meal_preference="")
        for key in ("conversation", "options", "pending", "preview", "clarification"):
            s.pop(key, None)

    run(forget)
    return {}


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
    queue = asyncio.Queue()
    loop = asyncio.get_running_loop()
    steps = []

    def emit(step):
        steps.append(step)
        loop.call_soon_threadsafe(queue.put_nowait, step)

    g = Genie(veg_only=msg.veg_only, on_tool=emit)

    def answer():
        try:
            reply = g.answer(msg.text)
        except ValueError as e:
            reply = str(e)

        def save_history(s):
            s["conversation"] = (
                s.get("conversation", [])
                + [
                    {
                        "user": msg.text,
                        "reply": reply,
                        "picks": g.cards,
                        "checks": g.checks,
                        "steps": steps,
                    }
                ]
            )[-20:]

        run(save_history)
        return reply

    async def work():
        try:
            async with locks.setdefault(identity.get(), asyncio.Lock()):
                return await asyncio.to_thread(answer)
        finally:
            queue.put_nowait(None)

    async def stream():
        task = asyncio.create_task(work())
        while (step := await queue.get()) is not None:
            yield json.dumps(step) + "\n"
        reply = await task
        yield json.dumps(
            {
                "picks": g.cards,
                "alternatives": g.alternatives,
                "checks": g.checks,
                "approval": g.requires_approval,
                "second": g.second,
                "offline": not os.getenv("OPENAI_API_KEY")
                or g.usage.get("fallback", False),
                "usage": g.usage,
            }
        ) + "\n"
        for word in reply.split():
            yield json.dumps({"word": word + " "}) + "\n"
            await asyncio.sleep(0.008)

    return StreamingResponse(
        stream(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"}
    )


def order_snapshot(session_digest):
    """A session may expire or be revoked while the event stream is open."""
    with db() as c:
        row = c.execute(
            'SELECT state FROM users JOIN sessions ON users.id=sessions."user" '
            'WHERE sessions.token=? AND sessions."user"=? AND sessions.expires>?',
            (session_digest, identity.get(), time.time()),
        ).fetchone()
    if not row:
        return None
    state = json.loads(row[0])
    return {oid: status(state, oid).status for oid in state["orders"]}


@app.get("/api/events")
async def events(req: Request):
    session_digest = digest(req.headers["authorization"][7:])

    async def stream():
        previous = {}
        while True:
            current = await asyncio.to_thread(order_snapshot, session_digest)
            if current is None:
                return
            changed = [
                {"order_id": oid, "status": stage}
                for oid, stage in current.items()
                if previous.get(oid) != stage
            ]
            if changed:
                yield "data: " + json.dumps({"orders": changed}) + "\n\n"
            else:
                yield ": alive\n\n"
            previous = current
            await asyncio.sleep(3)

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )


app.mount("/", remote)
