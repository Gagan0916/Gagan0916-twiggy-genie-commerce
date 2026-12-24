"""Single-use recovery by email or an account owner's saved backup code."""

import hashlib
import logging
import os
import re
import secrets
import time
from urllib.parse import urlsplit
import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field, field_validator
from commerce import digest, identity
from storage import db, save_state

router = APIRouter(prefix="/api/recovery")
logger = logging.getLogger(__name__)


class AccountEmail(BaseModel):
    email: str = Field(min_length=3, max_length=180)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, email):
        email = email.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+[.][^@\s]+", email):
            raise ValueError("Enter a valid email address.")
        return email


class Password(BaseModel):
    password: str = Field(min_length=10, max_length=200)


class Reset(Password):
    token: str = Field(min_length=32, max_length=96, pattern=r"^[A-Za-z0-9_-]+$")


def hashed(uid, pw):
    return hashlib.scrypt(pw.encode(), salt=uid.encode(), n=16384, r=8, p=1).hex()


def mail_ready():
    origin = urlsplit(os.getenv("PUBLIC_BASE_URL", ""))
    return bool(
        origin.scheme == "https"
        and origin.hostname
        and not origin.username
        and not origin.password
        and origin.path in ("", "/")
        and not origin.query
        and not origin.fragment
        and os.getenv("RESEND_API_KEY")
        and os.getenv("RECOVERY_FROM")
    )


def credential(c, uid, kind, seconds):
    raw = secrets.token_urlsafe(32)
    now = time.time()
    c.execute(
        "INSERT INTO recovery_credentials VALUES(?,?,?,?,?) ON CONFLICT(owner,kind) DO UPDATE SET token_hash=excluded.token_hash,issued=excluded.issued,expires=excluded.expires",
        (uid, kind, digest(raw), now, now + seconds),
    )
    return raw


def deliver(address, raw):
    link = os.environ["PUBLIC_BASE_URL"].rstrip("/") + "/#reset=" + raw
    httpx.post(
        "https://api.resend.com/emails",
        headers={"Authorization": "Bearer " + os.environ["RESEND_API_KEY"]},
        json={
            "from": os.environ["RECOVERY_FROM"],
            "to": [address],
            "subject": "Reset your Twiggy password",
            "text": "Open this one-time link within 15 minutes to choose a new Twiggy password.\n\n"
            + link
            + "\n\nIf you didn’t request this, ignore this email. Never share this link.",
        },
        timeout=10,
    ).raise_for_status()


def mail_reset(address):
    # Run account lookup and delivery after the identical public response.
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT id FROM users WHERE email=? AND password IS NOT NULL"
            + (" FOR UPDATE" if c.postgres else ""),
            (address,),
        ).fetchone()
        if not row:
            return
        uid = row[0]
        if c.execute(
            "SELECT 1 FROM recovery_credentials WHERE owner=? AND kind='email' AND issued>?",
            (uid, time.time() - 60),
        ).fetchone():
            return
        raw = credential(c, uid, "email", 900)
    try:
        deliver(address, raw)
    except httpx.HTTPError:
        logger.warning("Recovery email delivery failed. Check the mail provider.")
        with db() as c:
            c.execute(
                "DELETE FROM recovery_credentials WHERE token_hash=?", (digest(raw),)
            )


@router.post("/request", status_code=202)
def request_reset(body: AccountEmail, background: BackgroundTasks):
    if not mail_ready():
        raise HTTPException(
            503, "Email recovery is unavailable. Use a saved recovery code."
        )
    background.add_task(mail_reset, body.email)
    return {
        "message": "If this email has a Twiggy account, a reset link will arrive shortly. It expires in 15 minutes."
    }


@router.post("/backup")
def backup(body: Password):
    uid = identity.get()
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        state = c.lock_state(uid)
        password = c.execute(
            "SELECT password FROM users WHERE id=?", (uid,)
        ).fetchone()[0]
        if (
            not password
            or state.get("guest")
            or not secrets.compare_digest(password, hashed(uid, body.password))
        ):
            raise HTTPException(403, "Check your current password.")
        return {"code": credential(c, uid, "backup", 365 * 86400)}


@router.post("/reset")
def reset(body: Reset):
    key = digest(body.token)
    invalid = HTTPException(
        400, "This link or recovery code is invalid or has expired."
    )
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT owner FROM recovery_credentials WHERE token_hash=? AND expires>?",
            (key, time.time()),
        ).fetchone()
        if not row:
            raise invalid
        uid = row[0]
        state = c.lock_state(uid)
        if (
            c.execute(
                "DELETE FROM recovery_credentials WHERE owner=? AND token_hash=? AND expires>?",
                (uid, key, time.time()),
            ).rowcount
            != 1
        ):
            raise invalid
        c.execute("DELETE FROM recovery_credentials WHERE owner=?", (uid,))
        c.execute(
            "UPDATE users SET password=? WHERE id=?", (hashed(uid, body.password), uid)
        )
        c.execute('DELETE FROM sessions WHERE "user"=?', (uid,))
        c.execute("DELETE FROM invites WHERE owner=?", (uid,))
        for k in ("preview", "pending", "options", "group"):
            state.pop(k, None)
        save_state(c, uid, state)
    return {"message": "Password updated. Sign in again on each device."}
