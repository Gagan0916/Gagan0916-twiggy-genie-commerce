"""Expiring invitations confer menu access and add-only cart permission."""

import json
import secrets
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from commerce import cart, db, digest, dishes, identity, item, menus, restaurants

router = APIRouter(prefix="/api/groups")


def active_group(state):
    group = state.get("group")
    if group and group["expires"] > time.time():
        return {
            "rid": group["rid"],
            "expires": group["expires"],
            "added": group["added"],
        }


def load(c, uid):
    return json.loads(
        c.execute("SELECT state FROM users WHERE id=?", (uid,)).fetchone()[0]
    )


def save(c, uid, state):
    c.execute("UPDATE users SET state=? WHERE id=?", (json.dumps(state), uid))


def invite_db():
    c = db()
    c.execute(
        "CREATE TABLE IF NOT EXISTS invites(owner TEXT PRIMARY KEY, key TEXT UNIQUE, expires REAL)"
    )
    c.execute("BEGIN IMMEDIATE")
    return c


@router.post("/start/{rid}")
def start(rid: str):
    uid = identity.get()
    with invite_db() as c:
        s = load(c, uid)
        restaurant = restaurants.get(rid)
        if (
            not restaurant
            or not restaurant["is_open"]
            or restaurant["city"] != s["profile"]["city"]
        ):
            raise HTTPException(400, "Select an open restaurant in your city.")
        if any(dishes[d]["restaurant_id"] != rid for d in s["cart"]):
            raise HTTPException(409, "Choose the restaurant already in your cart.")
        code = secrets.token_urlsafe(32)
        expires = time.time() + 1800
        c.execute("DELETE FROM invites WHERE expires<=? OR owner=?", (time.time(), uid))
        c.execute("INSERT INTO invites VALUES(?,?,?)", (uid, digest(code), expires))
        s["group"] = {"rid": rid, "expires": expires, "added": 0}
        s.pop("options", None)
        save(c, uid, s)
        return {"code": code, "group": active_group(s)}


@router.delete("/current")
def close():
    uid = identity.get()
    with invite_db() as c:
        s = load(c, uid)
        s.pop("group", None)
        save(c, uid, s)
        c.execute("DELETE FROM invites WHERE owner=?", (uid,))
    return {}


class Invite(BaseModel):
    code: str = Field(min_length=32, max_length=80)
    dish_id: str | None = None


@router.post("/visit")
def visit(invite: Invite):
    with invite_db() as c:
        row = c.execute(
            "SELECT owner FROM invites WHERE key=? AND expires>?",
            (digest(invite.code), time.time()),
        ).fetchone()
        if not row:
            raise HTTPException(410, "This link has expired or was closed.")
        uid = row[0]
        host = load(c, uid)
        group = active_group(host)
        if not group:
            raise HTTPException(410, "This group has closed.")
        rid = group["rid"]
        guest = load(c, identity.get())["profile"]
        # Delivery goes to the host. Neither profile is exposed to the other.
        profile = {
            **host["profile"],
            "diet": guest["diet"],
            "allergens": guest["allergens"],
        }
        eligible = []
        for d in menus[rid]:
            try:
                item(profile, d)
                eligible.append(item(host["profile"], d))
            except ValueError:
                continue
        if invite.dish_id is not None:
            did = invite.dish_id
            if not any(d.id == did for d in eligible):
                raise HTTPException(400, "That dish is unavailable for this group.")
            if group["added"] >= 25 or host["cart"].get(did, 0) >= 99:
                raise HTTPException(409, "This group has reached its portion limit.")
            if any(dishes[k]["restaurant_id"] != rid for k in host["cart"]):
                raise HTTPException(409, "This cart has changed restaurants.")
            host["cart"][did] = host["cart"].get(did, 0) + 1
            cart(host)
            host["group"]["added"] += 1
            host.pop("preview", None)
            host.pop("pending", None)
            host.pop("options", None)
            save(c, uid, host)
        r = restaurants[rid]
        return {
            "name": r["name"],
            "city": r["city"],
            "items": eligible,
            "count": sum(host["cart"].values()),
            "expires": group["expires"],
        }
