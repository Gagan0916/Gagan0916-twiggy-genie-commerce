"""Run against a disposable local database in demo mode, with Chromium and Playwright."""

import os
import secrets
import shutil
from playwright.sync_api import sync_playwright, expect

BASE = os.getenv("STORE_URL", "http://127.0.0.1:3000")
VOICE = """
window.SpeechRecognition = class {
  start() {
    if (window.denyMic) this.onerror({error:"not-allowed"});
    else this.onresult({results:[[{transcript:"Dosa."}]]});
    this.onend();
  }
  abort(){this.onend()}
  stop(){this.onend()}
};
"""


def first_visit(browser):
    p = browser.new_page(viewport=dict(width=390, height=844))
    p.set_default_timeout(12000)
    errors = []
    p.on("pageerror", lambda error: errors.append(error))
    p.add_init_script("""
    document.addEventListener("DOMContentLoaded", () => {
      const letters = document.querySelectorAll(".wordLetters span");
      window.toss = Array.from(letters, letter => {
        const style = getComputedStyle(letter);
        return [style.animationName, Math.sign(parseFloat(style.getPropertyValue("--up")))];
      });
      const skip = document.getElementById("skipIntro");
      if (!skip.hidden) {
        window.skipped = true;
        skip.click();
      }
    });
    """)
    p.goto(BASE + "/#login")
    assert p.evaluate("window.skipped")
    assert p.evaluate("window.toss") == [["letterToss", -1], ["letterToss", 1]] * 3
    p.wait_for_selector("body[data-entry=login] #authForm")
    expect(p.locator("main")).to_be_hidden()
    email = secrets.token_hex(6) + "@example.test"
    password = secrets.token_hex(10)
    p.fill("#entryEmail", email)
    p.click("#switchAuth")
    expect(p.locator("#entrySubmit")).to_have_text("Sign up")
    expect(p.locator("#entryEmail")).to_have_value(email)
    expect(p.locator("#password")).to_have_attribute("autocomplete", "new-password")
    p.fill("#password", password)
    p.press("#password", "Enter")
    p.wait_for_selector(".restaurant")
    expect(p.locator("#member")).to_have_text("Account")
    expect(p.locator("#entry")).to_be_hidden()
    expect(p.locator("#password")).to_have_value("")
    p.reload()
    p.wait_for_selector(".restaurant")
    expect(p.locator("#member")).to_have_text("Account")
    assert not p.evaluate("window.skipped")
    p.click("#member")
    p.click("[data-act=logout]")
    p.wait_for_selector("body[data-entry=login] #authForm")
    p.click("#switchAuth")
    p.fill("#entryEmail", email)
    p.fill("#password", password)
    p.click("#authForm .primary")
    expect(p.locator("#authError")).to_contain_text("already registered")
    p.click("#switchAuth")
    expect(p.locator("#authError")).to_be_hidden()
    expect(p.locator("#password")).to_have_value("")
    expect(p.locator("#password")).to_have_attribute("autocomplete", "current-password")
    p.fill("#password", password)
    p.click("#authForm .primary")
    p.wait_for_selector(".restaurant")
    expect(p.locator("#member")).to_have_text("Account")
    assert not errors, errors
    p.close()
    print("Animated entry, skip, direct sign-up, refresh and login passed")


def walkthrough(browser, width):
    errors = []
    context = browser.new_context(
        viewport=dict(width=width, height=850),
        geolocation={"latitude": 17.68, "longitude": 83.22},
        permissions=["geolocation"],
    )
    context.add_init_script(VOICE)
    p = context.new_page()
    p.on("pageerror", lambda error: errors.append(error))
    p.set_default_timeout(12000)
    p.goto(BASE + "/index.html#login")
    p.wait_for_selector("body[data-entry=login] #authForm")
    expect(p.locator("main")).to_be_hidden()
    assert p.evaluate("document.body.scrollWidth") == width
    assert p.locator("#entryEmail").bounding_box()["width"] > 175
    p.click("#revealPassword")
    assert p.get_attribute("#password", "type") == "text"
    p.click(".guestContinue")
    p.wait_for_selector(".restaurant")
    expect(p.locator("#entry")).to_be_hidden()
    p.click("#location")
    p.fill("#cityFilter", "Vizag")
    assert p.input_value("[name=city]") == "Visakhapatnam"
    p.click("#locate")
    expect(p.locator("#gpsStatus")).to_contain_text("Using GPS")
    p.fill("[name=address]", "Sample Road")
    expect(p.locator("#gpsStatus")).to_contain_text("city centre")
    p.fill("[name=locality]", "Beach")
    p.fill("[name=pin]", "530001")
    p.click("[form=prefForm]")
    expect(p.locator("#city")).to_have_text("Visakhapatnam")
    p.wait_for_selector("dialog", state="hidden")
    expect(p.locator("#estimateOrigin")).to_contain_text("city centre")
    p.click("#estimateOrigin")
    p.fill("#cityFilter", "Pune")
    expect(p.locator("[name=city]")).to_have_value("Pune")
    p.select_option("#book", "0")
    expect(p.locator("[name=city]")).to_have_value("Visakhapatnam")
    expect(p.locator("[name=address]")).to_have_value("Sample Road")
    expect(p.locator("#cityFilter")).to_have_value("")
    p.click("#locate")
    expect(p.locator("#gpsStatus")).to_contain_text("Using GPS")
    p.click("[form=prefForm]")
    p.wait_for_selector("dialog", state="hidden")
    expect(p.locator("#estimateOrigin")).to_contain_text("saved GPS")
    p.click("nav .voice")
    expect(p.locator("#query")).to_have_value("Dosa")
    expect(p.locator("#title")).to_contain_text("Dosa")
    p.evaluate("window.denyMic=true")
    p.click("nav .voice")
    expect(p.locator("#notice")).to_contain_text("Microphone blocked")
    p.fill("#query", "")
    p.wait_for_selector("#shelves .productCard")
    p.click("#meals")
    p.click(".moreMeals")
    assert p.locator("#grid .productCard").count() == 24
    assert p.evaluate("document.body.scrollWidth") == width
    p.click("#compare")
    p.locator("dialog .mealTile").first.click()
    assert p.input_value("#menuSearch") == p.locator(".dish h3").first.inner_text()
    p.locator(".dish .add").first.click()
    p.wait_for_selector(".stepper")
    p.keyboard.press("Escape")
    p.locator("[data-act=cart]:visible").first.click()
    p.click("[data-act=another]")
    assert "3 people" in p.inner_text(".split")
    p.check("#rememberGuest")
    expect(p.locator("#rememberGuest")).to_be_enabled()
    p.click("[data-act=preview]")
    p.click(".review [data-act=address]")
    p.fill("[name=address]", "Edited Road")
    p.click("[form=prefForm]")
    p.click("[data-act=preview]")
    expect(p.locator(".address")).to_contain_text("Edited Road, Beach, 530001")
    p.click("[data-act=place]")
    p.wait_for_selector(".orders .order")
    p.close()
    p = context.new_page()
    p.on("pageerror", lambda error: errors.append(error))
    p.set_default_timeout(12000)
    p.goto(BASE + "/#login")
    p.wait_for_selector(".restaurant")
    p.click("#member")
    p.click("dialog [data-act=orders]")
    expect(p.locator(".order")).to_contain_text("Edited Road")
    p.keyboard.press("Escape")
    p.click("#member")
    p.click("dialog [data-act=signup]")
    expect(p.locator("#entrySubmit")).to_have_text("Sign up")
    email = secrets.token_hex(6) + "@example.test"
    password = secrets.token_hex(10)
    p.fill("[name=email]", email)
    p.fill("#password", password)
    p.click("#authForm .primary")
    expect(p.locator("#member")).to_have_text("Account")
    p.click("#member")
    p.click("[data-act=logout]")
    p.wait_for_selector("body[data-entry=login] #authForm")
    expect(p.locator("#member")).to_be_hidden()
    p.fill("[name=email]", email)
    p.fill("#password", password + "bad")
    p.click("#authForm .primary")
    expect(p.locator("#authError")).to_be_visible()
    p.fill("#password", password)
    p.click("#authForm .primary")
    expect(p.locator("#member")).to_have_text("Account")
    p.click("#member")
    p.click("dialog [data-act=orders]")
    expect(p.locator(".order")).to_contain_text("Edited Road")
    assert not errors, errors
    context.close()
    print(width, "passed")


def startup(browser):
    p = browser.new_page()
    p.set_default_timeout(12000)
    p.add_init_script("sessionStorage.setItem('twiggy-session','expired')")
    p.route(
        "**/api/catalog?*",
        lambda route: route.fulfill(status=503, body="Busy"),
        times=1,
    )
    p.goto(BASE + "/#login")
    expect(p.locator("#authError")).to_contain_text("expired")
    p.click(".guestContinue")
    p.click("[data-act=reload]")
    p.wait_for_selector(".restaurant")
    p.close()
    p = browser.new_page(reduced_motion="reduce", viewport=dict(width=320, height=640))
    p.add_init_script("""
    Object.defineProperty(window, "sessionStorage", {get(){throw new Error("disabled")}});
    window.SpeechRecognition = window.webkitSpeechRecognition = undefined;
    """)
    p.goto(BASE + "/#login")
    p.wait_for_selector("body[data-entry=login] #authForm")
    assert p.evaluate("document.body.scrollWidth") == 320
    expect(p.locator("#skipIntro")).to_be_hidden()
    expect(p.locator(".wordLetters span").first).to_have_css("animation-name", "none")
    p.click(".guestContinue")
    p.wait_for_selector(".restaurant", timeout=12000)
    p.click("nav .voice")
    expect(p.locator("#query")).to_be_focused()
    p.close()
    print("Startup recovery passed")


with sync_playwright() as pw:
    expect.set_options(timeout=12000)
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
    first_visit(browser)
    startup(browser)
    for w in [375, 1350]:
        walkthrough(browser, w)
    browser.close()
