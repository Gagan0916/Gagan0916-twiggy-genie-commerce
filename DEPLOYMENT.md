# Deploying a reviewed Twiggy release

The existing Vercel and Render projects both deploy main automatically. The current free demo has no persistent disk or managed database. The PostgreSQL settings below apply to a durable deployment. A change to the Blueprint alone does not configure an existing standalone service. Use a private test environment and a disposable database for rehearsal. Never point testing or evaluation scripts at customer data.

## Configuration

The application reads the process environment. `.env.example` lists variable names and defaults. Set them in your shell or hosting secret manager. There is no automatic dotenv loader. Store database, email, model and payment secrets only on the backend. Never put them in Git, chat, Vercel frontend assets or a client request.

Name | Purpose
---|---
APP_ENV | development or test locally. Set production for a managed deployment, which requires PostgreSQL
DATABASE | Development SQLite path. Use a new path for each test run
DATABASE_URL | PostgreSQL URI from Neon or Supabase with TLS, typically ending in `?sslmode=require`. Takes precedence over DATABASE
DB_POOL_SIZE | Upper bound per server worker, default 6. Keep below the provider connection limit
PORT | Default 8081. Render provides this automatically
CHECKOUT_MODE | Keep demo for competition. No payment credentials are needed
OPENAI_API_KEY, MODEL, MODEL_URL | Optional server-side OpenAI-compatible structured tool planner. Leave the key empty for local mode. Use a trusted HTTPS host and confirm tool support
MODEL_INPUT_USD_PER_MILLION, MODEL_OUTPUT_USD_PER_MILLION | Optional actual provider prices. Missing usage or prices produce null cost in provider mode
PUBLIC_BASE_URL | Exact HTTPS storefront origin with no path. Used for recovery links and Stripe returns
RECOVERY_FROM, RESEND_API_KEY | Verified Resend sender address and a sending key. Both enable email recovery
STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET | Matching server key and endpoint signing secret. Use sandbox credentials for testing

## Before changing storage

1. Preserve the existing deployment and take a verified backup. SQLite on an ephemeral disk can disappear at restart. Export it while the service is available, before changing host settings. Use SQLite’s online backup API. Keep personal data, sessions, and database backups outside Git.
2. Obtain an authorized managed PostgreSQL project and set DATABASE_URL on a staging backend. No managed infrastructure is created by these instructions. Use a separate database per environment. The schema owner needs migration rights.
3. From the repository root run `python dataset.py` and `python seed.py`. The first DB connection also migrates automatically. SQL versions are recorded in migrations. A second seed updates only original menu rows. Never regenerate the official identifiers.
4. Pause writes and settle pending checkouts. Run `python transfer.py /private/snapshot.sqlite` for a read-only integrity check. With the destination DATABASE_URL set, run `python transfer.py /private/snapshot.sqlite --apply` against a fresh database using a direct connection. The importer verifies a supported schema, refuses existing users and checks account, line-item, address, favourite and cart counts plus every order owner and total. Any discrepancy rolls back the import. The destination schema and catalogue are initialized separately. No source rows are changed.
5. Log in again. Registered accounts retain password hashes, orders, cart contents and unexpired backup codes. Session credentials, group links, pending confirmations and email reset links are deliberately excluded. Anonymous sessions cannot be recovered after transfer. Offer guest users an account upgrade before the maintenance window.
6. With a disposable backend, check `/health`, run the two MCP clients, and confirm restart persistence before routing user traffic. Run `python scripts/transfer_check.py` to rehearse a fresh PostgreSQL transfer and restart with synthetic data.

## Account recovery

Verify the sending domain with Resend. Configure PUBLIC_BASE_URL, RECOVERY_FROM and RESEND_API_KEY on the API. Disable link tracking for password mail. Verify the configured sender and test delivery with an authorized inbox before enabling customer access. The service returns the same public response for known and unknown addresses. Email sending runs after the response and delivery failures are logged without the address or link. Monitor the provider for bounces. If the service stops before delivery the user can request another link after one minute.

The link uses a URL fragment that the storefront immediately clears. The server stores a digest of each credential. The newest email link lasts 15 minutes. A backup code lasts a year and creating a new one replaces its predecessor. Successful reset consumes both credentials, revokes login sessions and invalidates active approvals. Without a mail provider, an existing backup code is required. Do not grant access on the basis of a claimed email address.

## Payment verification

1. Use a separate Stripe sandbox with INR card payments enabled. Set CHECKOUT_MODE to `stripe_test`, PUBLIC_BASE_URL to the browser origin and STRIPE_SECRET_KEY to the matching test key. Configure a Stripe webhook on the backend at `/api/checkout/webhook` for `checkout.session.completed`, `checkout.session.async_payment_succeeded` and `checkout.session.expired`. Store the corresponding signing secret in STRIPE_WEBHOOK_SECRET. Use the unmodified request body. Production startup requires the signing secret for Stripe modes.
2. Check small and above-budget approvals, cancellation and return, browser closure, repeated events, delays beyond five minutes and a changed basket. The server checks the Checkout Session with Stripe against the owner-bound reference, exact INR amount, mode, complete status and paid status. The order, receipt and consumed confirmation are committed together. The hosted payment form handles the card.
3. Monitor `checkout_attempts` for `review` and old `pending` rows. Reconcile the stored session ID and amount in Stripe. A paid session arriving after an invalidated approval must never create an order. Contact the customer, refund any unmatched charge using Stripe's merchant dashboard and record the resolution in the merchant support system. A live order cannot be cancelled as a demo order.
4. `stripe_live` requires APP_ENV=production, PostgreSQL, an HTTPS origin, a matching live server key and a webhook secret. It can charge real money. Leave it disabled on the simulator. Before real transactions, provide actual merchant fulfilment, accessible support, reconciliation and refund operations, then verify the authorized provider configuration in a separate release. Never switch environments with payments outstanding.

## Render

Use the checked-in Dockerfile, one process and the health path `/health`. Review `render.yaml` before importing a Blueprint. It names the existing service. Do not connect an experimental branch to its production auto-deploy settings. The Blueprint leaves DATABASE_URL as an operator-supplied secret and sets production mode. Production fails closed without PostgreSQL. A local Docker smoke test can use SQLite in an isolated container.

```sh
docker build -t twiggy-round2:local .
docker run --rm -p 127.0.0.1:8081:8081 -e CHECKOUT_MODE=demo twiggy-round2:local
```

BuildKit optionally accepts a public CA bundle with `--secret id=build_ca,src=/etc/ssl/certs/ca-certificates.crt` when a corporate proxy requires it. It is mounted only for the pip installation step. Keep certificate checks enabled.

## Vercel and protocol routing

`vercel.json` copies index.html and static assets into dist. It proxies `/api/:path*`, `/health` and the exact `/mcp` path to the existing Render host. For staging, replace all three destinations with the intended separate backend before building the frontend. Vercel has no database credentials. Match frontend and backend revisions.

For judging, prefer the direct backend base `https://twiggy-genie-commerce.onrender.com`. Use a single base for token issuance and MCP initialization. Preserve Authorization, Accept, Content-Type and MCP protocol headers. Disable proxy buffering for streaming routes. Long-lived events may disconnect behind frontend proxies. The browser reconnects and polls. Check the evaluator from an unsigned client and avoid adding browser authentication or CAPTCHA to the two evaluator routes. Require bearer auth on MCP. A free web service can cold-start, so check health before the demonstration.

## Releases and recovery

Keep environment-specific secrets in the hosting dashboard. A release requires explicit approval. Deploy the compatible backend first, run the [protocol steps](docs/MCP_SETUP.md), then switch the frontend and verify guest browsing, a simulated order and SSE. Use application tags and database snapshots to identify the pair.

Before every schema change, schedule a managed snapshot or use pg_dump in custom format via a protected libpq service definition. Store exports encrypted with restricted access. Restore to a new isolated database and verify dataset counts, logged-in ownership and order totals. For rollback freeze writes, select the previous Vercel and Render builds, switch the backend to a verified compatible snapshot if required and rerun health and ownership checks. Reconcile writes made after the snapshot before reopening. Avoid destructive down migrations.

The managed database, new hosted build, custom model and provider checkout still require authorized configuration and independent verification. The simulator is a competition demo and must not process actual purchases.
