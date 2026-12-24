"""Rehearse a read-only SQLite to PostgreSQL transfer and restart without using customer data."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, closing
from pathlib import Path
from unittest.mock import patch
import os, sys, tempfile, hashlib

import pgserver
import httpx
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from main import app
from storage import db, pool
from transfer import transfer


def checkout_race(api):
    """Exercise the live code path with a stand-in for every Stripe request."""
    with patch.dict(
        os.environ,
        CHECKOUT_MODE="stripe_live",
        STRIPE_SECRET_KEY="sk_live_fixture",
        STRIPE_WEBHOOK_SECRET="whsec_fixture",
        PUBLIC_BASE_URL="https://example.test",
    ), patch("payments.httpx.request") as request:

        def response(**session):
            return httpx.Response(
                200, json=session, request=httpx.Request("GET", "https://example.test")
            )

        preview = (
            api.post("/api/tools/preview_order", json={}).raise_for_status().json()
        )
        body = {"confirmation_id": preview["confirmation_id"]}
        assert (
            api.post("/api/tools/place_order", json=body)
            .raise_for_status()
            .json()["approved"]
        )
        request.return_value = response(
            id="cs_live_fixture",
            livemode=True,
            url="https://checkout.stripe.com/c/pay/fixture",
        )
        api.post("/api/checkout/start", json=body).raise_for_status()
        data = request.call_args.kwargs["data"]
        request.return_value = response(
            id="cs_live_fixture",
            livemode=True,
            status="complete",
            payment_status="paid",
            client_reference_id=data["client_reference_id"],
            mode="payment",
            currency="inr",
            amount_total=preview["total"] * 100,
        )

        def verify(_):
            return (
                api.post("/api/checkout/verify", json=body)
                .raise_for_status()
                .json()["order_id"]
            )

        with ThreadPoolExecutor(4) as workers:
            assert len(set(workers.map(verify, range(4)))) == 1
        orders = api.get("/api/me").raise_for_status().json()["orders"]
        assert len(orders) == 2 and orders[0]["payment_status"] == "paid_verified"
        with db() as connection:
            assert connection.execute(
                "SELECT order_id FROM checkout_attempts WHERE state='verified'"
            ).fetchall() == [(orders[0]["order_id"],)]
        print(
            "PASS mocked live-mode payment and four concurrent receipt checks committed once in PostgreSQL"
        )


@contextmanager
def postgres(directory):
    server = pgserver.get_server(directory)
    url = server.get_uri()
    with patch.dict(os.environ, APP_ENV="production", DATABASE_URL=url):
        try:
            yield
        finally:
            pool(url).close()
            pool.cache_clear()
            server.cleanup()


def test(directory):
    source = directory / "source.db"
    account = dict(email="driver@example.test", password="temporary migration fixture")
    profile = dict(city="Bengaluru", diet="veg", budget=1200, address="Sample road")

    def credentials(data):
        return {"Authorization": "Bearer " + data.raise_for_status().json()["token"]}

    with patch.dict(
        os.environ, APP_ENV="test", DATABASE=str(source), DATABASE_URL=""
    ), closing(TestClient(app)) as api:
        api.headers.update(
            credentials(api.post("/api/signup", json={**account, "profile": profile}))
        )

        def call(name, **data):
            return api.post("/api/tools/" + name, json=data).raise_for_status().json()

        call("add_to_cart", dish_id="D0001")
        order = call(
            "place_order", confirmation_id=call("preview_order")["confirmation_id"]
        )
        call("add_to_cart", dish_id="D0001")
        pending = call("preview_order")["confirmation_id"]
        api.put("/api/saved/R001?saved=true").raise_for_status()
        old = api.headers["Authorization"]
        backup = (
            api.post("/api/recovery/backup", json={"password": account["password"]})
            .raise_for_status()
            .json()["code"]
        )
    before = hashlib.sha256(source.read_bytes()).digest()
    counts = transfer(source)
    assert (
        counts["users"]
        == counts["orders"]
        == counts["favourites"]
        == counts["addresses"]
        == 1
    )
    with postgres(directory / "pg"):
        assert transfer(source, apply=True) == counts
        try:
            transfer(source, apply=True)
        except ValueError as exc:
            assert "populated" in str(exc)
        else:
            raise AssertionError("Import wrote to a non-empty target")
        with db() as connection:
            assert connection.postgres
            assert (
                connection.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
            )
    assert hashlib.sha256(source.read_bytes()).digest() == before
    with postgres(directory / "pg"), TestClient(app) as api:
        assert api.get("/api/me", headers={"Authorization": old}).status_code == 401
        api.headers.update(credentials(api.post("/api/login", json=account)))
        me = api.get("/api/me").raise_for_status().json()
        assert me["orders"][0]["order_id"] == order["order_id"]
        assert me["orders"][0]["total"] == order["total"] == me["cart"]["total"]
        assert me["saved"] == ["R001"] and me["profile"]["address"] == "Sample road"
        assert (
            api.post(
                "/api/tools/place_order", json={"confirmation_id": pending}
            ).status_code
            == 400
        )
        checkout_race(api)
        api.post(
            "/api/recovery/reset", json={"token": backup, "password": "changed in test"}
        ).raise_for_status()
        assert api.get("/api/me").status_code == 401
    print(
        "PASS read-only source, verified transfer, occupied-target refusal, PostgreSQL restart, order and cart recovery, fresh authorization"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory, patch.dict(
        os.environ, CHECKOUT_MODE="demo", OPENAI_API_KEY=""
    ):
        test(Path(directory))
