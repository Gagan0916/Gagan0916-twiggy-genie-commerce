# Verification record

## Genie clarification and substitutions

The local branch `dev/genie-clarification` starts at `9b34fe8`. This review used temporary databases, offline chat and demo checkout. No live model, payment or production deployment was involved.

Check | Observed result
---|---
Automated suite | All 88 tests passed, including [ten new conversation tests](../tests/test_genie_dialogue.py).
Account and cart | A fresh account retained its address, diet, allergens and budget after logout and login. Two Kadai Paneer combos at Chaat House 49 became two Paneer Butter Masala combos. Spice dropped from 4 to 2, the total stayed ₹368 and the cart awaited approval.
Browser | [Chromium chat](../scripts/chat_check.py) verified a clarifying question, streamed tool activity, quantity changes, approval, the SSE acceptance update, usual order recall and choosing a higher-priced replacement. [Responsive and group tests](../scripts/round2_check.py) passed at eight widths from 320 to 1920 px, including a separate two-browser group order.
MCP | Inspector found both schemas for all 18 tools and exercised the eight core operations. The separate SDK run verified combined search limits and rejection of a reused confirmation.
PostgreSQL | A disposable database survived a restart. Two seeds and six concurrent checkouts produced one order with owner isolation.
Official data | All six SHA-256 checks passed. The validator found 120 restaurants, 3,000 dishes and 40 sample intents.
Strict run | [34/40](evaluation.md) with 17 verified demo orders and zero recorded violations. All supplied prompts, user profiles and scoring checks were retained.
Follow-up simulation | [Four more orders](evaluation-alternatives.md) after a separate customer selection, including an order above ₹2,000. Original successes stayed at 34/40. [Analysis](failure-analysis.md).

## PostgreSQL, password recovery and Stripe

This development update started from `ee676de`. The public deployment was unchanged. All 78 automated tests passed. The following checks also exercised the app in a browser or with a running PostgreSQL server.

| Check | Result |
|---|---|
| PostgreSQL persistence | Two seeds, six competing order requests, one committed order and an API restart passed. The MCP client discovered 18 typed tools and completed the order flow. |
| Local launcher | A first preview restart exposed overlapping PostgreSQL processes. The corrected launcher separates the preview directory, refuses a second owner and stops PostgreSQL on SIGTERM. Two clean shutdowns and restoration of a guest session and cart passed in an isolated regression test. |
| Database transfer | A synthetic SQLite snapshot remained byte-for-byte unchanged. After a PostgreSQL stop and restart, a fresh login restored the order, active cart, address and favourite. The importer refused a second import into the populated database. Old sessions and pending approvals were invalid. |
| Password recovery | Chromium completed backup-code reset at 390 px and email-link reset at 1440 px. The new password worked. At 320 px with no email provider, the backup-code form was available. The delivery service was mocked. Tests also covered provider failure, expired credentials, concurrent redemption and session revocation. |
| Checkout | Signed fixture events, browser verification, repeated delivery and invalid or late approvals were checked. Four concurrent verification requests for one mocked live-mode session produced one receipt and one order on PostgreSQL. Browser cancellation and return passed with a mocked payment provider. No live charge or refund was attempted. |
| Private preview | The preview uses a workspace-local PostgreSQL cluster, simulated checkout and backup-code recovery. Hosted storage, actual email delivery, Stripe account configuration, refunds and physical dispatch remain unverified. |

See the [setup and cutover guide](../DEPLOYMENT.md) for deployment requirements.

## Search and delivery update

The local development branch started from `a31e66a`. All writes used disposable test accounts and databases. The hosted demo was unchanged during these checks.

| Check | Observed result |
|---|---|
| Combined search | In Bengaluru, “dosa within 30 minutes under ₹200” originally showed six dishes above the cap in the storefront. After the fix both clause orders returned zero matches. Raising the cap to ₹300 returned the same three ₹272 dishes in either order. |
| Backend | All 72 tests passed. Tests cover the boundary between “under” and “up to”, tighter structured limits and Genie’s handling of alternatives without cart changes. |
| MCP | The SDK found 18 tools with input and output schemas. Combined searches and the approval, tracking and cancellation flow passed on the local server. |
| Browser | Chromium passed the storefront checks at eight widths from 320 to 1920 px. The 390 and 1440 px checks also covered suggestion limits, clearing filters, alternative dishes, menu estimates and clearing search history. |
| Location | The form restored a saved Visakhapatnam address after the city picker was filtered to Pune. Chromium supplied simulated GPS coordinates. Editing the street reset the distance estimate to the city centre. |
| Checkout and voice | Mocked checkout cancellation and return passed. Speech checks used a browser stub. These checks did not charge a card or test a physical microphone. |
| Offline evaluation | [34 of 40 requests passed](evaluation.md), 17 demo orders were verified and no constraint violations were recorded. [Six exact requests remained unavailable](failure-analysis.md). |

## Earlier release

The remaining notes describe the historical development snapshot before the production switch. See the [release overview](../README.md) for the current hosted configuration.

## Scope

The base revision was 6ca8793. The development tree stayed local on dev/round2-genie. All automated mutations used simulated accounts. Local checks used disposable databases. Remote checks used new evaluator identities and the currently published simulator. Credentials and raw authentication logs are excluded.

| Check | Observed result |
|---|---|
| Dataset verification | All six supplied files matched the downloaded ZIP byte for byte. Repeated hashes verified after edits. |
| Baseline | 24 tests passed. All original SDK, Inspector and browser scripts exited successfully. [Baseline](BASELINE_AUDIT.md). |
| Final regressions | 70 tests passed, including 46 added cases. The final unittest run took 44.427 s alongside integration tests. |
| Python SDK | Bearer rejection, 18 schemas, eight required methods, double approval, replay rejection, tracking and cancellation passed over HTTP. Repeated against PostgreSQL. |
| Inspector 2.20.0 | 18 schemas and all eight required methods, separate owner and guest, seven portions, double approval and cancellation passed. |
| Databases | SQLite and PostgreSQL each passed two seeds and an application restart. Six submissions produced one order and five rejections. SQL counts, addresses, group totals, conversation and history survived. The PostgreSQL script subsequently created one more order for SDK verification. |
| Docker | Local build succeeded with the system CA bundle mounted at build time. With networking disabled, HTTP 200 was observed for GET /health, GET / and POST /api/eval/token in the image. |
| Browser | Animated sign-in, skip, sign-up, duplicate account, expired login, denial recovery, GPS reset, manual address, guest checkout and return login passed. The responsive run exercised all eight widths, a synonym, a name-only hit, quantity steps, drawer, chat and two independent browser contexts. |
| Voice | Mock transcript and denied/unsupported microphone checks passed. The speech stub captured Hindi language selection, readback, stop and mute. |
| Streaming | The browser received text/event-stream, saw the transition to ACCEPTED in chat and restored the previous basket without another order. Remaining stages were tested with a controlled clock. |
| Stripe | Browser redirects and payment binding with mocked test-mode responses passed. No live payment was attempted. |
| Remote verification | Both https://twiggy-genie-commerce.onrender.com and https://twiggygenie-phi.vercel.app accepted the exact four-field ₹500 request and returned a fresh empty cart through the SDK. Both listed the older eight typed tools. Direct Render also passed all eight calls, including cancellation. |

## Performance

Lighthouse 13.9.1 ran headless Chromium against the local home route. The first run exposed the loading panel pushing the entire catalogue down after paint. Reserving the first viewport and waiting for menu data before displaying the shelves removed the measured shift. These are individual lab runs on the development storefront, before final copy and cart-spacing edits. They do not include cold start, mobile hardware or public network latency.

Profile | Performance before → after | CLS before → after | LCP after | Blocking after | Accessibility | Best practices | SEO
---|---:|---:|---:|---:|---:|---:|---:
Desktop | 76 → 100 | 0.847 → 0 | 0.5 s | 50 ms | 100 | 100 | 100
Mobile | 72 → 99 | 0.795 → 0 | 1.6 s | 80 ms | 100 | 100 | 100

See [extracted Lighthouse metrics](lighthouse.json). To repeat with Chromium available, use `npx --yes lighthouse@13.9.1 http://127.0.0.1:8081 --chrome-flags="--headless" --output=json --output-path=mobile.json` and repeat with `--preset=desktop` and a different output path.

The [HTTP evaluation](evaluation-http.json) measured mean 242.9 ms, median 175.6 ms and p95 424.9 ms per intent, summing chat turns. The earlier in-process run was conducted during other checks and measured mean 533.7 ms. Neither benchmark establishes sustained throughput. The model was disabled in both runs.
