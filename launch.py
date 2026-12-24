"""Start the local demo and open the browser only after the app is ready."""

import os
from pathlib import Path
import signal
import sys
import threading
import time
from urllib.request import urlopen
import webbrowser


def local_postgres(preview=False):
    """Keep a private development cluster on disk between launches."""
    if (
        os.getenv("DATABASE_URL")
        or os.getenv("APP_ENV") == "production"
        or os.getenv("CHECKOUT_MODE", "demo") == "stripe_live"
    ):
        sys.exit(
            "Use --postgres only for local development without DATABASE_URL or live payments."
        )
    if os.name != "posix" or os.geteuid() == 0:
        sys.exit(
            "Use a non-root Unix account for local PostgreSQL or supply DATABASE_URL."
        )
    import fcntl

    root = Path(".twiggy-postgres").resolve()
    root.mkdir(mode=0o700, exist_ok=True)
    if root.stat().st_mode & 0o077:
        sys.exit("The local PostgreSQL directory must be private to your account.")
    if preview:
        root = root / "preview"
        root.mkdir(mode=0o700, exist_ok=True)
    # File locks work across container PID namespaces, where process IDs do not.
    lock = (root / "launcher.lock").open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit("This workspace database already has a running Twiggy launcher.")
    os.environ["XDG_RUNTIME_DIR"] = str(root)
    try:
        import pgserver
    except ImportError:
        sys.exit(
            "Install the local PostgreSQL dependencies with python -m pip install -r requirements-local.txt"
        )
    database = pgserver.get_server(root / "data", cleanup_mode="stop")
    database.launch_lock = lock
    os.environ["DATABASE_URL"] = database.get_uri()
    return database


def terminate(signum, frame):
    # Uvicorn replays SIGTERM after draining requests. Unwind the finally block
    # so the embedded database gets an orderly shutdown before the lock drops.
    raise SystemExit(0)


def open_when_ready(server, origin):
    for _ in range(150):
        if server.started:
            try:
                with urlopen(origin + "/health", timeout=1) as result:
                    if result.status == 200:
                        webbrowser.open(origin + "/")
                        return
            except OSError:
                pass
        time.sleep(0.1)


if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    database = (
        local_postgres("--preview" in sys.argv) if "--postgres" in sys.argv else None
    )
    if database:
        signal.signal(signal.SIGTERM, terminate)
    try:
        import uvicorn
        from main import app
    except ModuleNotFoundError as exc:
        sys.exit(
            f"{exc}. Install dependencies using python -m pip install -r requirements.txt"
        )
    port = int(os.getenv("PORT", "8081"))
    host = "0.0.0.0" if "--preview" in sys.argv else "127.0.0.1"
    origin = f"http://{host}:{port}"
    print(f"Opening Twiggy at {origin}/. Press Ctrl+C to stop.", flush=True)
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port))
    if "--no-browser" not in sys.argv:
        threading.Thread(
            target=open_when_ready, args=(server, origin), daemon=True
        ).start()
    try:
        server.run()
    finally:
        if database:
            from storage import pool

            if pool.cache_info().currsize:
                pool(os.environ["DATABASE_URL"]).close()
            database.cleanup()
            database.launch_lock.close()
