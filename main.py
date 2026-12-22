import asyncio, json, time, secrets, hashlib
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse
from pydantic import BaseModel, Field, validate_call
from commerce import Profile, identity, mcp, db, digest, run, tools, track_order
from genie import Genie

from collections import Counter

requests_by_ip = Counter()
window = 0
remote = mcp.streamable_http_app()
app = FastAPI(lifespan=remote.router.lifespan_context)


@app.middleware("http")
async def auth(req: Request, next_call):
    global window
    minute = int(time.time() / 60)
    if minute != window:
        requests_by_ip.clear()
        window = minute
    if req.url.path in ["/api/login", "/api/signup", "/api/eval/token", "/api/chat"]:
        key = (req.client.host if req.client else "unknown", req.url.path)
        requests_by_ip[key] += 1
        if requests_by_ip[key] > (
            15 if req.url.path in ["/api/login", "/api/signup"] else 90
        ):
            return JSONResponse(
                {"detail": "Too many requests. Retry in one minute."}, 429
            )
    if req.url.path not in [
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
    return await next_call(req)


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


def create(profile, user=None):
    uid = secrets.token_hex(16)
    with db() as c:
        cursor = c.execute(
            "INSERT OR IGNORE INTO users VALUES(?,?,?,?)",
            (
                uid,
                user.email.lower() if user else None,
                hashed(uid, user.password) if user else None,
                json.dumps(dict(profile=profile.model_dump(), cart={}, orders={})),
            ),
        )
        if not cursor.rowcount:
            raise HTTPException(409, "Email already registered")
        return issue(c, uid)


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
    return run(lambda s: s["profile"])


@app.put("/api/profile")
def update(p: Profile):
    def save(s):
        s.update(profile=p.model_dump(), cart={})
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


locks = {}


@app.post("/api/chat")
async def chat(msg: Message):
    async with locks.setdefault(identity.get(), asyncio.Lock()):
        g = Genie()
        try:
            reply = await asyncio.to_thread(g.answer, msg.text)
        except ValueError as e:
            reply = str(e)

    async def stream():
        for name in g.trace:
            yield json.dumps({"tool": name}) + "\n"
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
                o = track_order()
                if previous != o.order_id + o.status:
                    previous = o.order_id + o.status
                    yield "data: " + previous + "\n\n"
            except ValueError:
                pass
            yield ": alive\n\n"
            await asyncio.sleep(10)

    return StreamingResponse(stream(), media_type="text/event-stream")


app.mount("/", remote)
