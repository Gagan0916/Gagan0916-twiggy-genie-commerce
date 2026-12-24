"""Copy a consistent, read-only Twiggy SQLite snapshot into empty PostgreSQL storage."""

import argparse
import json
import os
from pathlib import Path
import sqlite3
import time
from contextlib import closing
from storage import db, project


def transfer(snapshot, apply=False):
    uri = Path(snapshot).resolve(strict=True).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as source:
        source.execute("BEGIN")
        if (
            source.execute("PRAGMA integrity_check").fetchone() != ("ok",)
            or source.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Source integrity check failed.")
        versions = {row[0] for row in source.execute("SELECT version FROM migrations")}
        supported = {
            path.name for path in Path(__file__).with_name("migrations").glob("*.sql")
        }
        if "001_commerce.sql" not in versions or not versions <= supported:
            raise ValueError("Unsupported snapshot version.")
        tables = {
            t[0]
            for t in source.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if (
            "checkout_attempts" in tables
            and source.execute(
                "SELECT 1 FROM checkout_attempts WHERE state='pending'"
            ).fetchone()
        ):
            raise ValueError("Settle all pending checkout attempts before transfer.")
        counts = {
            name: source.execute("SELECT COUNT(*) FROM " + name).fetchone()[0]
            for name in (
                "users",
                "orders",
                "order_items",
                "addresses",
                "cart_items",
                "favourites",
            )
        }
        if not apply:
            return counts
        if not os.environ.get("DATABASE_URL", "").startswith(
            ("postgresql://", "postgres://")
        ):
            raise ValueError(
                "Set DATABASE_URL to the empty destination PostgreSQL database."
            )
        now = time.time()
        with db() as target:
            target.execute("LOCK TABLE users IN ACCESS EXCLUSIVE MODE")
            if target.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                raise ValueError("Refusing to merge into a populated destination.")
            for uid, email, password, raw in source.execute(
                "SELECT id,email,password,state FROM users"
            ):
                state = json.loads(raw)
                for key in ("preview", "pending", "options", "group"):
                    state.pop(key, None)
                target.execute(
                    "INSERT INTO users VALUES(?,?,?,?)",
                    (uid, email, password, json.dumps(state)),
                )
            for uid, raw in target.execute("SELECT id,state FROM users").fetchall():
                project(target, uid, json.loads(raw))
            target.executemany(
                "INSERT INTO confirmations VALUES(?,?,?,?,?,?,?)",
                source.execute(
                    "SELECT * FROM confirmations WHERE stage IN ('consumed','invalidated')"
                ).fetchall(),
            )
            if "checkout_attempts" in tables:
                target.executemany(
                    "INSERT INTO checkout_attempts VALUES(?,?,?,?,?,?,?,?)",
                    source.execute("SELECT * FROM checkout_attempts").fetchall(),
                )
            if "recovery_credentials" in tables:
                target.executemany(
                    "INSERT INTO recovery_credentials VALUES(?,?,?,?,?)",
                    source.execute(
                        "SELECT * FROM recovery_credentials WHERE kind='backup' AND expires>?",
                        (now,),
                    ).fetchall(),
                )
            for name, expected in counts.items():
                if (
                    target.execute("SELECT COUNT(*) FROM " + name).fetchone()[0]
                    != expected
                ):
                    raise ValueError(
                        "Row count mismatch in " + name + ". Transfer rolled back."
                    )
            for oid, owner, total in source.execute(
                "SELECT id,owner,total FROM orders"
            ):
                if target.execute(
                    "SELECT owner,total FROM orders WHERE id=?", (oid,)
                ).fetchone() != (owner, total):
                    raise ValueError("Order verification failed. Transfer rolled back.")
        return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write to an empty DATABASE_URL. Default only checks the source.",
    )
    args = parser.parse_args()
    print(
        "Transferred" if args.apply else "Source check only",
        transfer(args.snapshot, args.apply),
    )
