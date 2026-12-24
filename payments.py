"""Hosted Stripe Checkout in test mode only. No card details reach Twiggy."""

import os
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, HTTPException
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

router = APIRouter(prefix="/api/checkout")


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmation_id: str = Field(min_length=32, max_length=80)


def settings():
    key = os.getenv("STRIPE_SECRET_KEY", "")
    origin = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
    url = urlparse(origin)
    secure = url.scheme == "https" or (
        url.scheme == "http" and url.hostname in ("127.0.0.1", "localhost")
    )
    if (
        checkout_mode() != "stripe_test"
        or not key.startswith("sk_test_")
        or not secure
        or not url.hostname
        or url.username is not None
        or url.path
        or url.query
        or url.fragment
    ):
        raise HTTPException(
            503, "Test checkout is not configured. No order was placed."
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
        if not isinstance(data, dict) or data.get("livemode") is not False:
            raise ValueError()
        return data
    except (httpx.HTTPError, ValueError):
        raise HTTPException(
            502, "Could not reach test checkout. Please retry."
        ) from None


def approved(state, cid):
    try:
        preview, result = cart_for_confirmation(state, cid)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    if not preview.get("approved") or preview.get("checkout") != "stripe_test":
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
    # One hosted session per account and approved preview, even across retries.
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
            "line_items[0][price_data][unit_amount]": str(result.total * 100),
            "line_items[0][price_data][product_data][name]": "Twiggy demo order",
        },
    )
    link = session.get("url") or ""
    sid = session.get("id") or ""
    if not link.startswith("https://checkout.stripe.com/") or not sid.startswith(
        "cs_test_"
    ):
        raise HTTPException(502, "Invalid test checkout session.")

    def remember(state):
        preview, _ = approved(state, cid)
        if preview.setdefault("stripe_session", sid) != sid:
            raise HTTPException(409, "Checkout changed. Review again.")

    run(remember)
    return {"url": link}


@router.post("/verify")
def verify(body: Confirmation):
    settings()
    cid = body.confirmation_id
    ref = reference(cid)
    state = read_state()
    if state.get("last_checkout", {}).get("ref") == ref:
        return {"order_id": state["last_checkout"]["order_id"]}
    preview, result = approved(state, cid)
    sid = preview.get("stripe_session")
    if not sid:
        raise HTTPException(409, "Start checkout first.")
    # The browser's return URL is never accepted as proof of a payment.
    data = stripe("GET", "/" + sid)
    if (
        data.get("id") != sid
        or data.get("client_reference_id") != ref
        or data.get("currency") != "inr"
        or data.get("amount_total") != result.total * 100
        or data.get("mode") != "payment"
        or data.get("payment_status") != "paid"
        or data.get("status") != "complete"
    ):
        raise HTTPException(409, "Test payment not verified. No order placed.")

    def finish(state):
        if state.get("last_checkout", {}).get("ref") == ref:
            return {"order_id": state["last_checkout"]["order_id"]}
        current, order = approved(state, cid)
        if current.get("stripe_session") != sid or order.total != result.total:
            raise HTTPException(409, "Cart changed. Review it again.")
        order.payment_status = "test_verified"
        commit_order(state, order)
        state["last_checkout"] = {"ref": ref, "order_id": order.order_id}
        return {"order_id": order.order_id}

    return run(finish, check_participants=True)
