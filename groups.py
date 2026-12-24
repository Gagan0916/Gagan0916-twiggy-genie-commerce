"""Expiring invitations confer menu access and own-line editing."""

from contextlib import contextmanager
from storage import save_state
import json
import secrets
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from commerce import (
    shared_quantities,
    enforce_limits,
    cart,
    db,
    digest,
    dishes,
    identity,
    item,
    menus,
    restaurants,
)

router = APIRouter(prefix="/api/groups")


def bill(state):
    members = state["group"].get("members", {})

    def subtotal(lines):
        return sum(dishes[did]["price"] * quantity for did, quantity in lines.items())

    rows = [
        dict(name=m["name"], subtotal=subtotal(m["items"])) for m in members.values()
    ]
    total = subtotal(state["cart"])
    return {
        "participants": [
            dict(name="Host", subtotal=total - sum(row["subtotal"] for row in rows)),
            *rows,
        ],
        "total": total,
    }


def active_group(state):
    group = state.get("group")
    if group and group["expires"] > time.time():
        return {
            "rid": group["rid"],
            "expires": group["expires"],
            "added": group["added"],
            "revision": group.get("revision", 0),
            **bill(state),
        }


def load(c, uid):
    return c.lock_state(uid)


def save(c, uid, state):
    save_state(c, uid, state)


@contextmanager
def invite_db():
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        yield c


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
        s["group"] = {
            "rid": rid,
            "expires": expires,
            "added": 0,
            "members": {},
            "revision": 0,
        }
        s.pop("preview", None)
        s.pop("pending", None)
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
    quantity: int | None = Field(None, ge=0, le=25)
    alias: str | None = Field(None, min_length=1, max_length=30)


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
        if not c.execute(
            "SELECT 1 FROM invites WHERE owner=? AND key=? AND expires>?",
            (uid, digest(invite.code), time.time()),
        ).fetchone():
            raise HTTPException(410, "Invite closed.")
        group = active_group(host)
        if not group:
            raise HTTPException(410, "This group has closed.")
        rid = group["rid"]
        guest = json.loads(
            c.execute(
                "SELECT state FROM users WHERE id=?", (identity.get(),)
            ).fetchone()[0]
        )["profile"]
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
        viewer = identity.get()
        records = host["group"].setdefault("members", {})
        member = records.get(viewer, {"name": f"Guest {len(records)+1}", "items": {}})
        own = member["items"]
        if invite.alias or invite.dish_id is not None:
            if viewer == uid:
                raise HTTPException(409, "Use the host cart to edit your items.")
            if viewer not in records and len(records) >= 25:
                raise HTTPException(409, "Group is full.")
            records[viewer] = member
            if invite.alias:
                name = " ".join(invite.alias.split())
                if (
                    not name
                    or name.casefold() == "host"
                    or any(
                        v["name"].casefold() == name.casefold()
                        for k, v in records.items()
                        if k != viewer
                    )
                ):
                    raise HTTPException(409, "Choose another display name.")
                member["name"] = name
            did = invite.dish_id
            if did is not None:
                old = own.get(did, 0)
                new = old + 1 if invite.quantity is None else invite.quantity
                if not any(d.id == did for d in eligible) and not (old and not new):
                    raise HTTPException(400, "Dish unavailable for this group.")
                if not old and new == 0:
                    raise HTTPException(409, "Only edit your own portions.")
                total = host["cart"].get(did, 0) + new - old
                if group["added"] + new - old > 25 or total > 99:
                    raise HTTPException(409, "Group portion limit reached.")
                if new:
                    own[did] = new
                else:
                    own.pop(did, None)
                if total:
                    host["cart"][did] = total
                else:
                    host["cart"].pop(did, None)
                if (
                    new > old
                    and sum(dishes[k]["price"] * n for k, n in own.items())
                    > guest["budget"]
                ):
                    raise HTTPException(
                        409,
                        "Above your personal budget. Update your preferences or reduce portions.",
                    )
                try:
                    enforce_limits(cart(host), host.get("limits", {}))
                except ValueError as exc:
                    raise HTTPException(
                        409, "Conflicts with the host’s order limits."
                    ) from exc
                host["group"]["added"] += new - old
                host["cart_version"] = host.get("cart_version", 0) + 1
                for key in ("preview", "pending", "options"):
                    host.pop(key, None)
            host["group"]["revision"] = group["revision"] + 1
            save(c, uid, host)
        r = restaurants[rid]
        return {
            **bill(host),
            "mine": own,
            "alias": member["name"],
            "revision": host["group"].get("revision", 0),
            "name": r["name"],
            "city": r["city"],
            "items": eligible,
            "count": sum(host["cart"].values()),
            "expires": group["expires"],
        }
