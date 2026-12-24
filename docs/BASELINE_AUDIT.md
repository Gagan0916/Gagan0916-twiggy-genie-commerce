# Round 2 baseline

Before edits, branch dev/round2-genie started at 6ca8793 on main. Reviewed tracked tree (61 files), available history, documentation, Python services, sessions, storage, catalogues, static assets and scripts, tests, saved evaluation and hosting configs. No user database used. GitHub API returned public, Gagan0916/twiggygenie, created 2026-12-22T15:08:11Z. The brief unlock timestamp was unavailable. Eligibility remains unverified.

## Reproduction

Python 3.12, temporary SQLite, simulated checkout, no planner key. All 24 unittests passed in 14.133 s. The unmodified evaluate.py ran all 40 intents via localhost. 34 passed (85%), 17 orders checked, 58 turns, 0 reported violations, 2.10 calls per intent, mean 411.3 ms, p95 642.1 ms, $0 inference. Preserved per-turn output in baseline.json. Cases 5, 6, 15, 20, 29 and 34 missed exact fulfilment. Pune and Delhi lack the requested biryanis. Bengaluru lacks Spice House 7. Mumbai and Hyderabad lack eligible desserts within ₹150. Preserve the strict rubric.

All six official files compared equal byte for byte with the supplied ZIP. Local scripts mcp_check, inspector_check, store_check, checkout_check (mock), chat_check passed, including the live acceptance transition. A separate HTTPS official Python SDK check against twiggy-genie-commerce.onrender.com obtained a fresh evaluation token without browser login, initialized Streamable HTTP, listed eight typed tools and exercised all eight, including staged approval, replay rejection and cancellation. This used the existing release with first approval false, second true. It does not verify an unpublished build.

## Findings from inspection

* Restaurant names, cuisines and dishes share one matching string. Biryani Express leaks unrelated dishes into search. Eligibility and honest empty states need separate checks.
* Sessions are hashed, expiring and revocable. Bearer expiry is checked on SSE. No address book, phone, explicit memory reset or durable conversation transcript. Evaluators can select illustrative cities. Auth errors need input redaction.
* SQLite serializes checkout but the deployment disk is ephemeral. One aggregate per user, no versioned migrations, relational records or pool. Group invites only add items.
* Replaying the exact extra_confirmed=true request twice or duplicating yes can satisfy both approvals. A spoken cap can be exceeded on edits. Missing allergen metadata can raise a lookup error. Untrusted restaurant descriptions are already stripped before use.
* SDK schemas are available, but there are no dedicated profile or dish tools. Chat activity is buffered until completion. Tracking has no polling fallback. Current mobile checks do not cover all eight widths or an always accessible bottom navigation. The initial login screen delays browsing.
* Repair these paths without replacing the SDK, the shared tool functions, supplied catalogue, password hashing, local photos, or checkout simulator.
