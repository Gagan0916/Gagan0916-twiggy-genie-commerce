"""Browser checks for the Round 2 storefront. Run only on an isolated demo backend."""

from pathlib import Path
import os, shutil
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect

base = os.getenv("STORE_URL", "http://127.0.0.1:8081")
assert urlsplit(base).hostname in {"127.0.0.1", "localhost"}
out = Path(os.getenv("SCREENSHOTS", "docs"))
out.mkdir(exist_ok=True)
errors = []


def page(browser, width):
    p = browser.new_page(
        viewport={"width": width, "height": 900 if width > 768 else 844},
        reduced_motion="reduce",
    )
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.set_default_timeout(15000)
    p.goto(base)
    p.wait_for_selector("#shelves .productCard")
    p.evaluate("document.fonts.ready")
    return p


def capture(p, name):
    p.wait_for_timeout(400)
    p.screenshot(path=out / (name + ".png"), animations="disabled")


def layout(p):
    assert p.evaluate("document.documentElement.scrollWidth===innerWidth")
    assert p.evaluate(
        """() => [...document.querySelectorAll('header button,.productCard,#mobileNav button,dialog .foot button')].every(el=>{const b=el.getBoundingClientRect();return b.width===0||b.left>=-1&&b.right<=innerWidth+1})"""
    )


def test_grid(b, width):
    p = page(b, width)
    layout(p)
    if width in [390, 1440]:
        capture(p, "mobile" if width == 390 else "storefront")
    p.fill("#query", "biryani")
    p.wait_for_selector("#separate h2")
    expect(p.locator("#grid .productCard")).to_have_count(0)
    expect(p.locator("#grid")).to_contain_text("No matches")
    p.fill("#query", "dosai")
    p.press("#query", "Enter")
    p.wait_for_selector("#grid .productCard")
    assert all(
        "Dosa" in name for name in p.locator("#grid .productTitle").all_inner_texts()
    )
    first = p.locator("#grid .productCard").first
    first.locator(".add").click()
    expect(first.locator(".stepper")).to_contain_text("1")
    first.locator("[data-act=plus]").click()
    expect(first.locator(".stepper")).to_contain_text("2")
    first.locator("[data-act=minus]").click()
    expect(first.locator(".stepper")).to_contain_text("1")
    p.locator("[data-act=cart]:visible").first.click()
    p.wait_for_selector("dialog.cart")
    expect(p.locator("dialog")).to_contain_text("Taxes")
    layout(p)
    if width == 390:
        capture(p, "cart")
    p.click("dialog [data-act=close]")
    p.locator("[data-act=chat]:visible").first.click()
    p.wait_for_selector("#chatText")
    layout(p)
    if width == 1440:
        expect(p.locator("#liveCart")).to_contain_text("Dosa")
    p.close()
    print(
        width,
        "layout, empty search, synonym, stepper, drawer and chat passed",
        flush=True,
    )


def chat(b):
    p = page(b, 1440)
    p.click("#location")
    p.fill("[name=address]", "Example Road")
    p.click("[form=prefForm]")
    p.wait_for_selector("dialog", state="hidden")
    p.click(".hero .genie")

    def say(text):
        p.fill("#chatText", text)
        p.press("#chatText", "Enter")

    say("Find spicy vegetarian food under ₹300 in 30 minutes, no peanuts")
    p.wait_for_selector("#messages .pickOption:enabled")
    p.locator("#messages summary").first.click()
    expect(p.locator("#messages")).to_contain_text("search_restaurants")
    capture(p, "genie")
    p.reload()
    p.wait_for_selector(".restaurant")
    p.click(".hero .genie")
    expect(p.locator("#messages .pickOption").nth(1)).to_be_enabled()
    say("Add the second one")
    p.wait_for_selector("#messages [data-id=yes]")
    expect(p.locator("#liveCart")).to_contain_text("Order total")
    capture(p, "review")
    p.click("#messages [data-id=no]")
    expect(p.locator("#messages [data-id=yes]")).to_be_hidden()
    p.close()
    print("Conversation and selected choices survived refresh", flush=True)


def group(b):
    host = page(b, 1440)
    host.click("#group")
    host.locator("[data-act=begin]").first.click()
    invite = host.input_value("#shareUrl")
    guest = page(b, 390)
    guest.goto(invite)
    guest.reload()
    guest.wait_for_selector("[data-act=contribute]")
    guest.once("dialog", lambda d: d.accept("Asha"))
    guest.click("[data-act=alias]")
    guest.locator("[data-act=contribute]").first.click()
    guest.wait_for_selector("[data-act=groupMinus]")
    expect(host.locator("#hostCart")).to_contain_text("Asha", timeout=16000)
    capture(guest, "group")
    guest.locator("[data-act=groupMinus]").first.click()
    expect(host.locator("#hostCart")).to_contain_text("0 portions", timeout=16000)
    host.click("[data-act=finish]")
    guest.close()
    host.close()
    print(
        "Two isolated browsers, shared totals, guest addition/removal and host close passed",
        flush=True,
    )


with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=shutil.which("chromium"))
    for w in [320, 375, 390, 430, 768, 1024, 1440, 1920]:
        test_grid(b, w)
    chat(b)
    group(b)
    assert not errors, errors
    b.close()
