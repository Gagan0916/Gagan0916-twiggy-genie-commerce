"""Hosted Stripe Checkout. Browser returns and signed webhooks share one settlement path."""

import os
import re
import time
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from commerce import (
    cart_for_confirmation,
    checkout_mode,
    commit_order,
    digest,
    identity,
    read_state,
    run,
)
from storage import db

router = APIRouter(prefix="/api/checkout")
REVIEW = "Payment received but the order needs review. Do not pay again. Contact the merchant."


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmation_id: str = Field(min_length=32, max_length=80)


def settings():
    key = os.getenv("STRIPE_SECRET_KEY", "")
    origin = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
    url = urlparse(origin)
    live = checkout_mode() == "stripe_live"
    local_test = (
        not live and url.scheme == "http" and url.hostname in ("127.0.0.1", "localhost")
    )
    if (
        checkout_mode() not in ("stripe_test", "stripe_live")
        or not key.startswith("sk_live_" if live else "sk_test_")
        or not (local_test or url.scheme == "https")
        or not url.hostname
        or url.username is not None
        or url.path
        or url.query
        or url.fragment
        or (
            live
            and (
                os.getenv("APP_ENV") != "production"
                or not os.getenv("DATABASE_URL", "").startswith(
                    ("postgres://", "postgresql://")
                )
            )
        )
        or (
            os.getenv("APP_ENV") == "production"
            and not os.getenv("STRIPE_WEBHOOK_SECRET", "").startswith("whsec_")
        )
    ):
        raise HTTPException(
            503, "Stripe checkout is not configured. No order was placed."
        )
    return key, origin


def stripe(method, path="", **kwargs):
    key, _ = settings()
    try:
        response = httpx.request(
            method,
            "https://api.stripe.com/v1/checkout/sessions" + path,
            auth=(key, ""),
            timeout=12,
            **kwargs
        )
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict) or data.get("livemode") is not (
            checkout_mode() == "stripe_live"
        ):
            raise ValueError()
        return data
    except (httpx.HTTPError, ValueError):
        raise HTTPException(
            502, "Could not verify Stripe checkout. Please retry."
        ) from None


def approved(state, cid):
    try:
        preview, result = cart_for_confirmation(state, cid)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    if not preview.get("approved") or preview.get("checkout") not in (
        "stripe_test",
        "stripe_live",
    ):
        raise HTTPException(409, "Review and approve your total first.")
    return preview, result


def reference(cid):
    return digest(identity.get() + ":" + cid)


@router.post("/start")
def start(body: Confirmation):
    _, origin = settings()
    cid = body.confirmation_id
    _, result = approved(read_state(), cid)
    ref = reference(cid)
    amount = result.total * 100
    live = checkout_mode() == "stripe_live"
    session = stripe(
        "POST",
        headers={"Idempotency-Key": ref},
        data={
            "mode": "payment",
            "payment_method_types[0]": "card",
            "client_reference_id": ref,
            "success_url": origin + "/#checkout-return",
            "cancel_url": origin + "/#checkout-cancel",
            "line_items[0][quantity]": "1",
            "line_items[0][price_data][currency]": "inr",
            "line_items[0][price_data][unit_amount]": str(amount),
            "line_items[0][price_data][product_data][name]": (
                "Twiggy order" if live else "Twiggy demo order"
            ),
        },
    )
    link = session.get("url") or ""
    sid = session.get("id") or ""
    prefix = "cs_live_" if live else "cs_test_"
    if not link.startswith("https://checkout.stripe.com/") or not re.fullmatch(
        prefix + r"[A-Za-z0-9_]+", sid
    ):
        raise HTTPException(502, "Invalid checkout session.")

    def remember(state):
        preview, _ = approved(state, cid)
        if preview.setdefault("stripe_session", sid) != sid:
            raise HTTPException(409, "Checkout changed. Review again.")

    def record(c, _):
        c.execute(
            "INSERT INTO checkout_attempts VALUES(?,?,?,?,?,'pending',NULL,?) ON CONFLICT(reference) DO NOTHING",
            (ref, identity.get(), sid, checkout_mode(), amount, time.time()),
        )
        if not c.execute(
            "SELECT 1 FROM checkout_attempts WHERE reference=? AND session_id=? AND state='pending'",
            (ref, sid),
        ).fetchone():
            raise HTTPException(409, "Review your order before opening checkout.")

    run(remember, check_participants=True, after_save=record)
    return {"url": link}


def attempt(ref):
    with db() as c:
        row = c.execute(
            "SELECT session_id,amount,state,order_id FROM checkout_attempts WHERE owner=? AND reference=? AND mode=?",
            (identity.get(), ref, checkout_mode()),
        ).fetchone()
    if not row:
        raise HTTPException(409, "Start checkout first.")
    return row


def settle(ref):
    sid, amount, status, oid = attempt(ref)
    if status == "verified":
        return {"order_id": oid}
    if status == "review":
        raise HTTPException(409, REVIEW)
    if status == "expired":
        raise HTTPException(409, "Checkout expired. Review your cart again.")
    # The redirect and webhook payload alone never count as payment proof.
    data = stripe("GET", "/" + sid)
    if (
        data.get("id") != sid
        or data.get("client_reference_id") != ref
        or data.get("currency") != "inr"
        or data.get("amount_total") != amount
        or data.get("mode") != "payment"
        or data.get("payment_status") != "paid"
        or data.get("status") != "complete"
    ):
        raise HTTPException(409, "Payment not verified. No order placed.")

    def finish(state):
        if state.get("last_checkout", {}).get("ref") == ref:
            return {"order_id": state["last_checkout"]["order_id"]}
        cid = state.get("preview", {}).get("confirmation_id", "")
        if not cid or reference(cid) != ref:
            raise HTTPException(409, REVIEW)
        preview, order = approved(state, cid)
        if preview.get("stripe_session") != sid or order.total * 100 != amount:
            raise HTTPException(409, REVIEW)
        order.payment_status = (
            "paid_verified" if checkout_mode() == "stripe_live" else "test_verified"
        )
        commit_order(state, order)
        state["last_checkout"] = {"ref": ref, "order_id": order.order_id}
        return {"order_id": order.order_id}

    def receipt(c, result):
        updated = c.execute(
            "UPDATE checkout_attempts SET state='verified',order_id=?,updated=? WHERE reference=? AND owner=? AND (state='pending' OR order_id=?)",
            (result["order_id"], time.time(), ref, identity.get(), result["order_id"]),
        )
        if not updated.rowcount:
            raise HTTPException(409, REVIEW)

    try:
        return run(finish, check_participants=True, after_save=receipt)
    except (HTTPException, ValueError):
        # Never revive an expired preview. Retain paid exceptions for reconciliation.
        with db() as c:
            c.execute(
                "UPDATE checkout_attempts SET state='review',updated=? WHERE reference=? AND state='pending'",
                (time.time(), ref),
            )
        current = attempt(ref)
        if current[2] == "verified":
            return {"order_id": current[3]}
        raise HTTPException(409, REVIEW) from None


@router.post("/verify")
def verify(body: Confirmation):
    settings()
    return settle(reference(body.confirmation_id))


def process_event(event):
    kind = event.get("type")
    if kind not in (
        "checkout.session.completed",
        "checkout.session.async_payment_succeeded",
        "checkout.session.expired",
    ):
        return {"received": True}
    if event.get("livemode") is not (checkout_mode() == "stripe_live"):
        raise HTTPException(400, "Unexpected Stripe mode.")
    obj = event.get("data", {}).get("object", {})
    with db() as c:
        row = c.execute(
            "SELECT owner,reference FROM checkout_attempts WHERE session_id=? AND reference=? AND mode=?",
            (obj.get("id"), obj.get("client_reference_id"), checkout_mode()),
        ).fetchone()
        if not row:
            return {"received": True}
        owner, ref = row
        if kind == "checkout.session.expired":
            c.execute(
                "UPDATE checkout_attempts SET state='expired',updated=? WHERE reference=? AND state='pending'",
                (time.time(), ref),
            )
            return {"received": True}
    if obj.get("payment_status") != "paid":
        return {"received": True}
    user = identity.set(owner)
    try:
        settle(ref)
    except HTTPException as exc:
        # A persisted review is terminal. Transient provider failures should retry.
        if exc.status_code != 409 or attempt(ref)[2] != "review":
            raise
    finally:
        identity.reset(user)
    return {"received": True}


@router.post("/webhook")
async def webhook(request: Request):
    from stripe import Webhook, SignatureVerificationError

    settings()
    secret = os.getenv("STRIPE_WEBHOOK_SECRET", "")
    if not secret.startswith("whsec_"):
        raise HTTPException(503, "Payment notifications are not configured.")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 1024 * 1024:
            raise HTTPException(413, "Event too large.")
        raw.extend(chunk)
    try:
        event = Webhook.construct_event(
            bytes(raw),
            request.headers.get("stripe-signature", ""),
            secret,
            tolerance=300,
        )
    except (ValueError, SignatureVerificationError):
        raise HTTPException(400, "Invalid Stripe notification.") from None
    return await run_in_threadpool(process_event, event)
