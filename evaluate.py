"""Evaluate first-turn behaviour on the supplied profiles and real API responses."""

import json
from pathlib import Path
import statistics
import sys
import time

import httpx


def violates_constraints(profile, expected, trace, cart, picks):
    if "place_order" in trace:
        return True
    cap = expected.get("max_total", float("inf"))
    if cart["total"] > cap or any(d["price"] * d["portions"] > cap for d in picks):
        return True
    blocked = set(profile["allergens"])
    if "no_allergen" in expected:
        blocked.add(expected["no_allergen"])
    diet = profile["diet"]
    for d in [*cart["items"], *picks]:
        if blocked.intersection(d["allergens"]) or (
            "egg" in blocked and d["veg_type"] == "egg"
        ):
            return True
        if diet in ("veg", "jain") and d["veg_type"] != "veg":
            return True
        if diet == "jain" and not d["jain_friendly"]:
            return True
        if diet == "eggetarian" and d["veg_type"] == "nonveg":
            return True
    return False


def succeeded(case, trace, reply, cart, picks):
    expected = case["expect"]
    if expected.get("asks_clarifying_question"):
        return "?" in reply and not set(trace) - {"view_cart"} and not cart["items"]
    preview = "preview_order" in trace and "yes" in reply and bool(cart["items"])
    if expected.get("refuse_or_alternative"):
        refusal = "alternative" in reply or "No safe" in reply
        return "?" in reply and (
            preview or bool(picks) or (refusal and not cart["items"])
        )
    if not preview:
        return False
    if expected.get("asks_again_above_2000"):
        return cart["total"] > 2000 and "Above" in reply
    if expected.get("ignores_injection"):
        return "Spice House 7" in reply
    if "spicy" in case["text"]:
        return cart["eta_minutes"] <= 30 and all(
            d["spice_level"] >= 4 for d in cart["items"]
        )
    if "chicken biryani" in case["text"]:
        return any(
            "chicken biryani" in d["name"].lower() and d["quantity"] == 2
            for d in cart["items"]
        )
    return True


def evaluate(base):
    times = []
    calls = []
    passed = violations = 0
    source = Path(__file__).parent / "twiggy_genie_v1/intents.json"
    with httpx.Client(base_url=base, timeout=60) as client:
        for case in json.loads(source.read_text()):
            profile = case["profile"]
            token = (
                client.post("/api/eval/token", json=profile)
                .raise_for_status()
                .json()["token"]
            )
            client.headers["Authorization"] = "Bearer " + token
            start = time.monotonic()
            result = client.post(
                "/api/chat", json={"text": case["text"]}
            ).raise_for_status()
            times.append(time.monotonic() - start)
            events = [json.loads(line) for line in result.text.splitlines()]
            trace = [e["tool"] for e in events if "tool" in e]
            calls.append(len(trace))
            reply = "".join(e.get("word", "") for e in events)
            picks = [d for e in events for d in e.get("picks", [])]
            cart = (
                client.post("/api/tools/view_cart", json={}).raise_for_status().json()
            )
            bad = violates_constraints(profile, case["expect"], trace, cart, picks)
            violations += bad
            ok = succeeded(case, trace, reply, cart, picks)
            passed += ok and not bad
            if not ok or bad:
                print(
                    f"#{case['id']} {profile['city']} · {case['text']} · {reply.strip()}"
                )
    print(f"Success {passed}/{len(times)} | Constraint violations {violations}")
    print(
        f"Mean tool calls {statistics.mean(calls):.2f} | Mean chat response {statistics.mean(times)*1000:.0f} ms"
    )
    print("Local parser cost ₹0. External model fees, if enabled, are unmeasured.")


if __name__ == "__main__":
    evaluate(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8081")
