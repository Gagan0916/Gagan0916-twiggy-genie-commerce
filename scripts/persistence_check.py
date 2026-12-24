"""Launch, race checkout, stop and restart a local server with disposable storage."""

import os, sys, time, subprocess, tempfile, socket
from pathlib import Path
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
import httpx


@contextmanager
def serve(base, env):
    proc = subprocess.Popen(
        [sys.executable, "launch.py", "--no-browser"],
        env=env,
        stdout=subprocess.DEVNULL,
    )
    try:
        with httpx.Client(base_url=base, timeout=20) as client:
            for _ in range(200):
                if proc.poll() is not None:
                    raise RuntimeError("Startup failed")
                try:
                    if client.get("/health").is_success:
                        break
                except httpx.ConnectError:
                    pass
                time.sleep(0.1)
            else:
                raise RuntimeError("Server did not start")
            yield client
    finally:
        proc.terminate()
        proc.wait(15)


def check(directory, url):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
    base = "http://127.0.0.1:" + port
    env = dict(
        os.environ,
        APP_ENV="production" if url else "test",
        DATABASE_URL=url,
        DATABASE=str(directory / "db.sqlite"),
        PORT=port,
        CHECKOUT_MODE="demo",
        OPENAI_API_KEY="",
    )
    for _ in range(2):
        subprocess.run([sys.executable, "seed.py"], env=env, check=True)
    with serve(base, env) as client:
        profile = dict(
            city="Bengaluru",
            diet="veg",
            budget=900,
            allergens=["peanut"],
            address="Example Road",
        )

        def account():
            result = (
                client.post("/api/eval/token", json=profile).raise_for_status().json()
            )
            return {"Authorization": "Bearer " + result["token"]}

        a, b = account(), account()

        def tool(name, **data):
            return (
                client.post("/api/tools/" + name, headers=a, json=data)
                .raise_for_status()
                .json()
            )

        tool("add_to_cart", dish_id="D0001")
        cid = tool("preview_order")["confirmation_id"]

        def submit(_):
            return client.post(
                "/api/tools/place_order", headers=a, json={"confirmation_id": cid}
            ).status_code

        with ThreadPoolExecutor(6) as exe:
            assert sorted(exe.map(submit, range(6))) == [200] + [400] * 5
        oid = tool("track_order")["order_id"]
        code = (
            client.post("/api/groups/start/R001", headers=a)
            .raise_for_status()
            .json()["code"]
        )
        client.post(
            "/api/groups/visit",
            headers=b,
            json=dict(code=code, dish_id="D0001", alias="Tester"),
        ).raise_for_status()
        client.post("/api/chat", headers=a, json={"text": "preview"}).raise_for_status()
        assert client.get("/api/me", headers=b).json()["orders"] == []
    with serve(base, env) as client:
        s = client.get("/api/me", headers=a).raise_for_status().json()
        assert len(s["orders"]) == 1 and s["orders"][0]["order_id"] == oid
        assert s["group"]["total"] == s["cart"]["total"] == 343
        assert s["conversation"] and s["addresses"][0]["address"] == "Example Road"
        assert tool("track_order", order_id=oid)["timeline"]
        if url:
            subprocess.run(
                [sys.executable, "scripts/mcp_check.py", base], env=env, check=True
            )
    if url:
        import psycopg

        connection = psycopg.connect(url)
    else:
        import sqlite3

        connection = sqlite3.connect(env["DATABASE"])
    try:
        for table, count in dict(
            restaurants=120, dishes=3000, orders=2 if url else 1, group_participants=1
        ).items():
            assert (
                connection.execute("SELECT count(*) FROM " + table).fetchone()[0]
                == count
            )
        assert connection.execute(
            "SELECT count(*) FROM confirmations WHERE stage='consumed'"
        ).fetchone()[0] == (2 if url else 1)
    finally:
        connection.close()
    print(
        "PASS",
        "PostgreSQL" if url else "SQLite",
        "two seeds, six concurrent submissions, one order, restart and owner-isolated data",
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        if "--postgres" in sys.argv:
            import pgserver

            server = pgserver.get_server(directory / "pg")
            try:
                check(directory, server.get_uri())
            finally:
                server.cleanup()
        else:
            check(directory, "")
