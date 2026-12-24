"""Mock browser speech APIs to check edit-before-send, playback and stop without recording."""

import os
import shutil
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect

base = os.getenv("STORE_URL", "http://127.0.0.1:8081")
assert urlsplit(base).hostname in {"localhost", "127.0.0.1"}
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
    p = browser.new_page(viewport={"width": 390, "height": 844})
    p.add_init_script("""
        window.SpeechRecognition=class{
          start(){setTimeout(()=>{this.onresult({results:[[{transcript:"Find veg dinner"}]]});this.onend()},300)}
          abort(){this.onend()}
        };
        window.calls=[];
        Object.defineProperty(window,"speechSynthesis",{value:{
            speak(utterance){window.calls.push([utterance.lang,utterance.text.length])},
            cancel(){window.calls.push("stopped")}
        }});
    """)
    p.goto(base)
    p.wait_for_selector(".productCard")
    p.click("#mobileNav [data-act=chat]")
    p.select_option("#speechLanguage", "hi-IN")
    p.click("#audio")
    p.click("#chatForm .voice")
    expect(p.locator("#chatText")).to_have_value("Find veg dinner")
    assert p.locator("#messages .user").count() == 0
    p.fill("#chatText", "Find veg dinner under ₹300")
    p.press("#chatText", "Enter")
    p.wait_for_selector("#messages .pickOption:enabled")
    assert p.evaluate("window.calls.some(v=>v[0]==='hi-IN' && v[1]>0)")
    p.click("[data-act=stopSpeaking]")
    assert p.evaluate("window.calls.at(-1)") == "stopped"
    p.click("#audio")
    expect(p.locator("#audio")).to_contain_text("off")
    assert not p.locator("#messages [data-id=yes]").count()
    browser.close()
    print(
        "PASS mocked speech recognition, editable transcript, language, readback, stop and mute"
    )
