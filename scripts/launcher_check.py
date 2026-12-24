"""Check restart and single-process ownership on a disposable local cluster."""

import os, shutil, socket, subprocess, sys, tempfile, time
from contextlib import contextmanager
from pathlib import Path
import httpx

root = Path(__file__).resolve().parents[1]


@contextmanager
def running(folder, env):
    command = [sys.executable, "launch.py", "--postgres", "--no-browser"]
    process = subprocess.Popen(command, env=env, cwd=folder, stdout=subprocess.DEVNULL)
    try:
        with httpx.Client(
            base_url="http://127.0.0.1:" + env["PORT"], trust_env=False
        ) as client:
            for _ in range(250):
                if process.poll() is not None:
                    raise RuntimeError("Premature launcher exit")
                try:
                    if client.get("/health").is_success:
                        break
                except httpx.ConnectError:
                    pass
                time.sleep(0.1)
            else:
                raise RuntimeError("Launcher did not become ready")
            assert client.get("/api/capabilities").json()["persistent"]
            concurrent = subprocess.run(
                command, env=env, cwd=folder, capture_output=True, text=True, timeout=12
            )
            assert (
                concurrent.returncode and "already has a running" in concurrent.stderr
            )
            yield client
    finally:
        process.terminate()
        process.wait(15)
    path = folder / ".twiggy-postgres" / "data"
    assert not (path / "postmaster.pid").exists()
    assert "database system is shut down" in (path / "log").read_text().splitlines()[-1]


def check(folder):
    shutil.copy(root / "launch.py", folder)
    (folder / "static").symlink_to(root / "static", target_is_directory=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
    env = dict(
        os.environ,
        PORT=port,
        APP_ENV="development",
        DATABASE_URL="",
        CHECKOUT_MODE="demo",
        PYTHONPATH=str(root) + os.pathsep + os.environ.get("PYTHONPATH", ""),
    )
    with running(folder, env) as client:
        session = (
            client.post("/api/guest", json=dict(city="Bengaluru", diet="veg"))
            .raise_for_status()
            .json()
        )
        auth = {"Authorization": "Bearer " + session["token"]}
        client.post(
            "/api/tools/add_to_cart", json={"dish_id": "D0001"}, headers=auth
        ).raise_for_status()
    with running(folder, env) as client:
        assert (
            client.get("/api/me", headers=auth)
            .raise_for_status()
            .json()["cart"]["total"]
            == 343
        )
    print(
        "PASS launch lock, clean SIGTERM, persistent PostgreSQL session and cart after restart"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=root) as name:
        check(Path(name))
