"""Transactions and relational indexes for SQLite development and pooled PostgreSQL."""

from contextlib import contextmanager
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import threading
from seed import seed

_init_lock = threading.Lock()
_initialized = set()


@lru_cache(maxsize=1)
def pool(url):
    from psycopg_pool import ConnectionPool
    from psycopg.conninfo import conninfo_to_dict, make_conninfo

    options = conninfo_to_dict(url)
    host = options.get("host", "")
    if not host.startswith("/") and host not in ("localhost", "127.0.0.1", "::1"):
        if options.get("sslmode", "require") not in (
            "require",
            "verify-ca",
            "verify-full",
        ):
            raise RuntimeError("Remote PostgreSQL requires TLS.")
        url = make_conninfo(url, sslmode=options.get("sslmode", "require"))

    return ConnectionPool(
        url,
        min_size=1,
        max_size=int(os.getenv("DB_POOL_SIZE", "6")),
        timeout=10,
        kwargs={"prepare_threshold": None, "connect_timeout": 10},
    )


class Connection:
    def __init__(self, raw, postgres):
        self.raw = raw
        self.postgres = postgres

    def execute(self, sql, params=()):
        if self.postgres:
            if sql == "BEGIN IMMEDIATE":
                # psycopg opens a transaction on first statement. Writers lock the owner on read.
                return
            sql = sql.replace("?", "%s")
        return self.raw.execute(sql, params)

    def executemany(self, sql, rows):
        if not rows:
            return
        if self.postgres:
            with self.raw.cursor() as cursor:
                cursor.executemany(sql.replace("?", "%s"), rows)
        else:
            self.raw.executemany(sql, rows)

    def lock_state(self, uid):
        query = "SELECT state FROM users WHERE id=?" + (
            " FOR UPDATE" if self.postgres else ""
        )
        return json.loads(self.execute(query, (uid,)).fetchone()[0])


def migrate(c):
    if c.postgres:
        c.execute("SELECT pg_advisory_xact_lock(31415926)")
    else:
        c.execute("BEGIN IMMEDIATE")
    c.execute("CREATE TABLE IF NOT EXISTS migrations(version TEXT PRIMARY KEY)")
    for path in sorted((Path(__file__).parent / "migrations").glob("*.sql")):
        if c.execute(
            "SELECT 1 FROM migrations WHERE version=?", (path.name,)
        ).fetchone():
            continue
        for stmt in path.read_text().split(";"):
            if stmt.strip():
                c.execute(stmt)
        if path.name == "001_commerce.sql":
            seed(c)
            for uid, state in c.execute("SELECT id,state FROM users").fetchall():
                project(c, uid, json.loads(state))
        c.execute("INSERT INTO migrations VALUES(?)", (path.name,))


@contextmanager
def connect(url, path):
    if url:
        with pool(url).connection() as raw:
            yield Connection(raw, True)
    else:
        raw = sqlite3.connect(path, timeout=15)
        try:
            raw.execute("PRAGMA foreign_keys=ON")
            with raw:
                yield Connection(raw, False)
        finally:
            raw.close()


@contextmanager
def db():
    url = os.getenv("DATABASE_URL", "")
    path = os.getenv("DATABASE", "twiggy.db")
    if os.getenv("APP_ENV") == "production" and not url.startswith(
        ("postgres://", "postgresql://")
    ):
        raise RuntimeError("Production requires a PostgreSQL DATABASE_URL.")
    key = url or str(Path(path).resolve())
    if key not in _initialized or (not url and not Path(path).exists()):
        with _init_lock:
            if key not in _initialized or (not url and not Path(path).exists()):
                with connect(url, path) as c:
                    migrate(c)
                _initialized.add(key)
    with connect(url, path) as c:
        yield c


def project(c, uid, s, previous=None):
    """Maintain structured records in the same transaction as the owner aggregate.
    Demo dish IDs are namespaced, so historical lines store immutable IDs and prices
    independently of the replaceable official search index.
    """
    old = previous or {}
    changed = lambda name: previous is None or s.get(name) != old.get(name)
    if changed("profile") or changed("memory_since"):
        p = s["profile"]
        c.execute(
            "INSERT INTO profiles VALUES(?,?,?,?,?) ON CONFLICT(owner) DO UPDATE SET city=excluded.city,diet=excluded.diet,budget=excluded.budget,data=excluded.data",
            (uid, p["city"], p["diet"], p["budget"], json.dumps(p)),
        )
        c.execute(
            "INSERT INTO preferences VALUES(?,?) ON CONFLICT(owner) DO UPDATE SET data=excluded.data",
            (
                uid,
                json.dumps(
                    dict(
                        spice=p.get("spice"),
                        meal=p.get("meal_preference"),
                        enabled=p.get("memory_enabled", True),
                        since=s.get("memory_since"),
                    )
                ),
            ),
        )
    if changed("addresses"):
        c.execute("DELETE FROM addresses WHERE owner=?", (uid,))
        c.executemany(
            "INSERT INTO addresses VALUES(?,?,?)",
            [(uid, i, json.dumps(a)) for i, a in enumerate(s.get("addresses", []))],
        )
    if changed("cart") or changed("cart_version"):
        c.execute(
            "INSERT INTO carts VALUES(?,?) ON CONFLICT(owner) DO UPDATE SET version=excluded.version",
            (uid, s.get("cart_version", 0)),
        )
        c.execute("DELETE FROM cart_items WHERE owner=?", (uid,))
        c.executemany(
            "INSERT INTO cart_items VALUES(?,?,?)",
            [(uid, k, v) for k, v in s["cart"].items()],
        )
    if changed("conversation"):
        c.execute(
            "INSERT INTO conversations VALUES(?,?) ON CONFLICT(owner) DO UPDATE SET data=excluded.data",
            (uid, json.dumps(s.get("conversation", []))),
        )
    if changed("saved"):
        c.execute("DELETE FROM favourites WHERE owner=?", (uid,))
        c.executemany(
            "INSERT INTO favourites VALUES(?,?)", [(uid, r) for r in s.get("saved", [])]
        )
    if changed("group"):
        c.execute("DELETE FROM group_orders WHERE owner=?", (uid,))
        if g := s.get("group"):
            c.execute(
                "INSERT INTO group_orders VALUES(?,?,?)", (uid, g["rid"], g["expires"])
            )
            c.executemany(
                "INSERT INTO group_participants VALUES(?,?,?,?)",
                [
                    (uid, k, m["name"], json.dumps(m["items"]))
                    for k, m in g.get("members", {}).items()
                ],
            )
    created = None
    for oid, order in s["orders"].items():
        prior = old.get("orders", {}).get(oid)
        if order == prior:
            continue
        if prior is None:
            created = oid
            c.execute(
                "INSERT INTO orders VALUES(?,?,?,?,?)",
                (oid, uid, order["created"], order["total"], json.dumps(order)),
            )
            c.executemany(
                "INSERT INTO order_items VALUES(?,?,?,?)",
                [(oid, i["id"], i["quantity"], i["price"]) for i in order["items"]],
            )
        else:
            c.execute(
                "UPDATE orders SET data=? WHERE id=? AND owner=?",
                (json.dumps(order), oid, uid),
            )
        # Durable simulator schedule. Timeline readers expose only events due so far.
        if order["status"] == "CANCELLED":
            c.execute(
                "DELETE FROM order_status_history WHERE order_id=? AND at_time>?",
                (oid, order.get("cancelled_at", order["created"])),
            )
            c.execute(
                "INSERT INTO order_status_history VALUES(?,?,?) ON CONFLICT DO NOTHING",
                (oid, "CANCELLED", order.get("cancelled_at", order["created"])),
            )
        if prior is None:
            events = [
                (oid, k, order["created"] + i * 60)
                for i, k in enumerate(
                    ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")
                )
                if order["status"] != "CANCELLED"
                or order["created"] + i * 60
                <= order.get("cancelled_at", order["created"])
            ]
            c.executemany("INSERT INTO order_status_history VALUES(?,?,?)", events)
    if changed("preview"):
        if old.get("preview"):
            key = sha256(old["preview"]["confirmation_id"].encode()).hexdigest()
            updated = c.execute(
                "UPDATE confirmations SET stage=?,order_id=? WHERE token_hash=? AND owner=? AND stage IN ('issued','challenged','approved')",
                ("consumed" if created else "invalidated", created, key, uid),
            )
            if created and updated.rowcount != 1:
                raise ValueError("Preview already used. Request a new preview.")
        if p := s.get("preview"):
            stage = (
                "approved"
                if p.get("approved")
                else "challenged" if p.get("asked") else "issued"
            )
            c.execute(
                "INSERT INTO confirmations VALUES(?,?,?,?,?,?,NULL) ON CONFLICT(token_hash) DO UPDATE SET stage=excluded.stage WHERE confirmations.owner=excluded.owner AND confirmations.stage='invalidated'",
                (
                    sha256(p["confirmation_id"].encode()).hexdigest(),
                    uid,
                    p.get("cart_version", 0),
                    p["total"],
                    p["expires_at"],
                    stage,
                ),
            )


def save_state(c, uid, s, previous=None):
    if previous is None:
        previous = c.lock_state(uid)
    if s == previous:
        return
    project(c, uid, s, previous)
    c.execute("UPDATE users SET state=? WHERE id=?", (json.dumps(s), uid))
