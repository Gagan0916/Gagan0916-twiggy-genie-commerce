"""Check the login and recovery screens with an isolated database and mail stub."""

import os, secrets, shutil, socket, sys, tempfile, threading, time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import uvicorn
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from main import app


@contextmanager
def serve():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = "http://127.0.0.1:" + str(sock.getsockname()[1])
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(
        target=server.run, kwargs={"sockets": [sock]}, daemon=True
    )
    thread.start()
    try:
        for _ in range(200):
            if server.started:
                break
            time.sleep(0.05)
        assert server.started
        yield url
    finally:
        server.should_exit = True
        thread.join(5)
        sock.close()


def check(browser, base, mail, width, method):
    email = secrets.token_hex(8) + "@example.test"
    password = secrets.token_hex(12)
    new = secrets.token_hex(12)
    p = browser.new_page(
        viewport={"width": width, "height": 844}, reduced_motion="reduce"
    )
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.set_default_timeout(12000)
    p.goto(base + "/#login")
    p.click("#switchAuth")
    expect(p.locator("#forgot")).to_be_hidden()
    p.fill("#entryEmail", email)
    p.fill("#password", password)
    p.click("#authForm .primary")
    p.wait_for_selector(".restaurant")
    p.click("#member")
    p.click("[data-act=backupCode]")
    p.fill("#newSecret", password)
    p.click("#recoveryForm .primary")
    code = p.locator("#backupValue").inner_text()
    assert len(code) == 43
    p.click("dialog .foot button")
    p.wait_for_selector("dialog", state="hidden")
    expect(p.locator("#backupValue")).to_have_count(0)
    p.click("#member")
    p.click("[data-act=logout]")
    p.click("#forgot")
    if method == "email":
        p.fill("#recoveryEmail", email)
        p.click("#recoveryForm .primary")
        expect(p.locator("#panelTitle")).to_have_text("Check your inbox")
        address, token = mail.call_args.args
        assert address == email
        p.goto(base + "/#reset=" + token)
        p.wait_for_selector("#confirmSecret")
        assert token not in p.url
    else:
        p.click("[data-act=useCode]")
        p.wait_for_selector("#recoveryCode")
        if folder := os.getenv("SCREENSHOTS"):
            Path(folder).mkdir(parents=True, exist_ok=True)
            p.screenshot(path=str(Path(folder) / "recovery.png"), animations="disabled")
        p.fill("#recoveryCode", code)
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
    p.fill("#newSecret", new)
    p.fill("#confirmSecret", password)
    p.click("#recoveryForm .primary")
    expect(p.locator("#recoveryError")).to_contain_text("match")
    p.fill("#confirmSecret", new)
    p.click("#recoveryForm .primary")
    expect(p.locator("#entryHint")).to_contain_text("Password updated")
    p.fill("#entryEmail", email)
    p.fill("#password", new)
    p.click("#authForm .primary")
    p.wait_for_selector(".restaurant")
    expect(p.locator("#member")).to_have_text("Account")
    assert not errors, errors
    p.close()
    print(width, method, "recovery and new login passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp, patch.dict(
        os.environ,
        APP_ENV="test",
        DATABASE_URL="",
        DATABASE=temp + "/demo.db",
        CHECKOUT_MODE="demo",
        PUBLIC_BASE_URL="https://example.test",
        RECOVERY_FROM="reset@example.test",
        RESEND_API_KEY="fixture",
    ), patch("recovery.deliver") as mail, serve() as base, sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            check(b, base, mail, 390, "backup")
            check(b, base, mail, 1440, "email")
        finally:
            b.close()
