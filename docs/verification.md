# Verification record

> Historical development snapshot before the production switch. See the [release overview](../README.md) for the current hosted configuration.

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

The [HTTP evaluation](evaluation-http.json) measured mean 242.9 ms, median 175.6 ms and p95 424.9 ms per intent, summing chat turns. The [in-process run](evaluation.json) was conducted during other checks and measured mean 533.7 ms. Neither benchmark establishes sustained throughput. The model was disabled in both runs.
