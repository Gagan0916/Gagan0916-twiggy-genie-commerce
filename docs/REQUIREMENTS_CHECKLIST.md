# Acceptance matrix

> The [release overview](../README.md) includes test logins, feature status and the AI usage log. Public checks below refer to application revision [070dede](https://github.com/Gagan0916/twiggygenie/commit/070dede834cde7de6adb630db9c1468475f22c67) on 25 December 2026.

PASS indicates observed behavior under the documented tests. Local and public checks are identified separately. Competition scoring and hidden test outcomes remain unknown.

ID | Status | Evidence and limitations
---|---|---
M1 Authentication | PASS | [Storefront suite](../tests/test_storefront.py) and [browser run](../scripts/store_check.py) cover signup, password login, guest upgrade, revocation, remembered guests and addresses. [Round 2 regressions](../tests/test_round2.py) cover expiry, saved defaults, owner checks and preference reset.
M2 Commerce API | PASS | [HTTP tests](../tests/test_guardrails.py) exercise filters, ETA, closed restaurants, cart edits, reorder and every simulator stage. [Additional cases](../tests/test_round2.py) cover details, name matching, current prices, tax, cancellation and quantity bounds.
M3 MCP server | PASS | The [Python SDK](../scripts/mcp_check.py) on the public backend and [Inspector](../scripts/inspector_check.py) on a local demo verified input and output schemas for 18 tools over Streamable HTTP. Both exercised the eight mandatory operations. The public check placed and cancelled one simulated order and verified confirmation replay rejection.
M4 Genie agent | PASS in tested flows | [Dialogue tests](../tests/test_genie_dialogue.py) cover the two vague meal requests, one-question follow-ups, multi-line quantity edits, lower spice, cost and venue changes, and expired context. The [browser check](../scripts/chat_check.py) exercises approval, choice and live tracking. The external model remains unverified.
M5 Guardrails | PASS | [46 additional tests](../tests/test_round2.py) plus [original regression coverage](../tests/test_guardrails.py) cover all four diets, label aliases, allergy conflicts, hostile descriptions, two-stage approval, single use, expiry, owner, version, address, changed price and closure. [Restart check](../scripts/persistence_check.py) races six submissions on both databases.
M6 Evaluations | PASS for the 25-intent reporting requirement | [All 40 intents](evaluation.md) run end to end with metrics in the README. 34 successes, 17 verified orders, no observed violations. Four additional [simulated choices](evaluation-alternatives.md) completed orders. The separate 38/40 strict score target remains unmet. [Reasons](failure-analysis.md).
G1 Streaming | PASS | [Live browser test](../scripts/chat_check.py) expands real preview activity. [Trace capture](genie.png) shows local tool filters and summaries. The response streams NDJSON.
G2 Preference memory | PASS | [Memory tests](../tests/test_guardrails.py) check frequency, restaurant context, isolation and revalidation. [Forget test](../tests/test_round2.py) retains order history. [Live browser test](../scripts/chat_check.py) restores a previous basket without placing it.
G3 Tracking | PASS | Authenticated SSE produced acceptance in chat after one simulator minute. The [lifecycle test](../tests/test_guardrails.py) exercises all states with controlled time. [Restart check](../scripts/persistence_check.py) verifies durable history. A forced proxy disconnect was not independently exercised.
B1 Voice | PARTIAL | [Voice test](../scripts/voice_check.py) mocks recognition, transcript editing, language, readback, stop and mute. [Store test](../scripts/store_check.py) checks denied and unavailable microphones. No physical microphone or speaker test.
B2 Hinglish | PASS | [Additional regressions](../tests/test_round2.py) exercise Hinglish price and spice edits, Hindi and Telugu queries and portions. [Original tests](../tests/test_guardrails.py) exercise spoken aliases. The parser supports a phrase subset.
B3 Groups | PASS | [Two-context browser check](../scripts/round2_check.py) verifies alias, contributions, updates, shared total and host closure. [HTTP checks](../tests/test_round2.py) reject edits to someone else's lines and changed diet conflicts. [Expiry and isolation tests](../tests/test_guardrails.py) cover link lifecycle.
B4 Context | PASS | [Meal period tests](../tests/test_guardrails.py) cover IST meal boundaries. [Browser checks](../scripts/round2_check.py) exercise constrained suggestions. No weather provider configured.

## Release checks

Item | Status | Evidence
---|---|---
Dataset and identifiers | PASS | Six files matched the official ZIP, [hashes](official.sha256), 120 unique restaurants, 3,000 exact dish identifiers, 25 per restaurant, 40 intents, six evaluation cities. Repeated seeding passed.
Evaluator endpoint | PASS | The public backend accepted the four-field profile for veg, nonveg, Jain and eggetarian users. Each response contained only a fresh token. Each new account had the requested profile, an empty cart and no orders. [Local contract tests](../tests/test_round2.py).
Desktop and mobile | PASS | [Chromium test](../scripts/round2_check.py) checked 320, 375, 390, 430, 768, 1024, 1440 and 1920 px, including cart controls. [Measured performance](verification.md).
PostgreSQL and SQLite | PASS | [Disposable restart suite](../scripts/persistence_check.py) checked six racing requests, relational counts, two seeds and application restart on both engines. A real local PostgreSQL server used production mode.
Docker | PASS | Built locally, then ran the isolated image without outbound network and checked homepage, health and token issuance. See [evidence](verification.md).
Public release | PASS in tested flows | The [Vercel site](https://twiggygenie-phi.vercel.app/) loaded and returned search results in fresh Chromium sessions at 390 and 1440 px. The [Render API](https://twiggy-genie-commerce.onrender.com/health) passed its health check. The public Genie conversation clarified dinner, changed the quantity to two and swapped to a milder paneer dish at the same price.
Hosted storage and availability | LIMITED | The free Render instance can take time to wake. Its local SQLite data can disappear on sleep or restart. Managed PostgreSQL is not configured on this deployment. See [deployment notes](../DEPLOYMENT.md).
Third-party LLM, Stripe service, Claude Desktop and Cursor | NOT VERIFIED | No provider inference, payment or desktop assistant session was used. Checkout verification used simulated test responses. Official SDK and Inspector were used.
Repository creation and visibility | PASS | GitHub reports a public repository created on 22 December 2026 at 20:38:11 IST, after the 21 December cutoff shown in the submission form. This check covers visibility and creation time only.
