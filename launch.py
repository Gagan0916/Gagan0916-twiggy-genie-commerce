"""Start the local demo and open the browser only after the app is ready."""

import os
from pathlib import Path
import sys
import threading
import time
from urllib.request import urlopen
import webbrowser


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
    try:
        import uvicorn
        from main import app
    except ModuleNotFoundError as exc:
        sys.exit(
            f"{exc}. Install dependencies using python -m pip install -r requirements.txt"
        )
    port = int(os.getenv("PORT", "8081"))
    host = "127.0.0.1"
    origin = f"http://{host}:{port}"
    print(f"Opening Twiggy at {origin}/. Press Ctrl+C to stop.", flush=True)
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port))
    if "--no-browser" not in sys.argv:
        threading.Thread(
            target=open_when_ready, args=(server, origin), daemon=True
        ).start()
    server.run()
