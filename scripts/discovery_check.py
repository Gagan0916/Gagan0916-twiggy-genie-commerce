"""Run the restaurant browsing and cart-switch checks against an isolated demo."""

import os
import shutil
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def check(browser, width, url):
    errors = []
    page = browser.new_page(
        viewport={"width": width, "height": 850}, reduced_motion="reduce"
    )
    page.set_default_timeout(15000)
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url)
    page.wait_for_selector(".restaurant")
    if width > 740:
        page.click(".arrows [data-act=next]")
        expect(page.locator(".arrows [data-act=prev]")).to_be_enabled()
        page.click(".arrows [data-act=prev]")
        expect(page.locator(".arrows [data-act=prev]")).to_be_disabled()
    page.click("[data-act=allRestaurants]")
    expect(page.locator(".restaurant").nth(8)).to_be_visible()
    page.click("#sort")
    page.click('[data-id="Nearest first"]')
    page.wait_for_selector("#panel", state="hidden")

    def distances():
        return [
            float(s.split()[-2])
            for s in page.locator(".restaurant .meta").all_inner_texts()
        ]

    all_distances = distances()
    assert all_distances == sorted(all_distances)
    page.click("[data-id=near]")
    assert distances() and max(distances()) <= 5
    page.click("[data-id=near]")
    assert distances() == all_distances

    # Restaurant names may describe a different cuisine from their menu.
    search = page.locator("#query")
    search.fill("Biryani Express")
    page.wait_for_selector("#hints [data-act=openPlace]")
    search.press("ArrowDown")
    page.keyboard.press("Enter")
    expect(page.locator("#panelTitle")).to_have_text("Biryani Express")
    thumb = page.locator(".menu .dish .thumb").first
    expect(thumb).to_be_visible()
    assert thumb.bounding_box()["height"] >= 80
    page.click(".storeSummary button")
    expect(page.locator(".storeSummary button")).to_have_attribute(
        "aria-pressed", "true"
    )
    page.click(".menu [data-act=close]")
    page.click("#saved")
    expect(page.locator(".restaurant")).to_have_count(1)
    page.click("#saved")

    page.locator(".restaurant .open").first.click()
    page.click("[data-act=menuFilter][data-id=rated]")
    stars = page.locator(".dish .rating").all_inner_texts()
    assert stars and all(float(x) >= 4.5 for x in stars)
    page.click("[data-act=menuFilter][data-id=rated]")
    page.fill("#menuSearch", "dosai")
    dishes = page.locator(".dish h3").all_inner_texts()
    assert dishes and all("Dosa" in d for d in dishes)
    page.locator(".dish .add").first.click()
    expect(page.locator("#menuCart")).to_contain_text("1 item")
    page.click(".menu [data-act=close]")
    page.locator(".restaurant .open").nth(1).click()
    new_dish = page.locator(".dish h3").first.inner_text()
    for decision in ("keep", "replace"):
        page.locator(".dish .add").first.click()
        page.click(f"#switchCart [value={decision}]")
        page.wait_for_selector("#switchCart", state="detached")
        if decision == "keep":
            expect(page.locator(".dish .stepper")).to_have_count(0)
    page.wait_for_selector(".dish .stepper")
    page.click("#menuCart button")
    expect(page.locator(".cartline")).to_have_count(1)
    expect(page.locator(".cartline")).to_contain_text(new_dish)
    page.click(".cart [data-act=close]")
    search.fill("spicy under ₹300")
    page.click(".hero .genie")
    expect(page.locator("#chatText")).to_have_value("spicy under ₹300")
    expect(page.locator("#messages .user")).to_have_count(0)
    assert not errors, errors
    page.close()
    print(
        width, "restaurant discovery, menu filters, cart switch and Genie draft passed"
    )


if __name__ == "__main__":
    base = os.getenv("STORE_URL", "http://127.0.0.1:8081")
    if urlsplit(base).hostname not in {"127.0.0.1", "localhost"}:
        raise ValueError("Run on an isolated local demo backend.")
    with sync_playwright() as pw:
        chrome = pw.chromium.launch(executable_path=shutil.which("chromium"))
        for viewport in (390, 1440):
            check(chrome, viewport, base)
        chrome.close()
