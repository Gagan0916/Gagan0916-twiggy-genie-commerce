# Deploying a reviewed Twiggy release

The existing Vercel and Render projects both deploy main automatically. The current free demo has no persistent disk or managed database. The PostgreSQL settings below apply to a durable deployment. A change to the Blueprint alone does not configure an existing standalone service. Use a private test environment and a disposable database for rehearsal. Never point testing or evaluation scripts at customer data.

## Configuration

The application reads the process environment. `.env.example` lists variable names and defaults. Set them in your shell or hosting secret manager. There is no automatic dotenv loader. Keep the connection URI, model key, and Stripe test secret entirely on the backend.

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
PUBLIC_BASE_URL, STRIPE_SECRET_KEY | Only for separate stripe_test mode. Set the exact browser origin and a test-only key. Real payment capture is unsupported

## Before changing storage

1. Preserve the existing deployment and take a verified backup. SQLite on an ephemeral disk can disappear at restart. Export it while the service is available, before changing host settings. Use SQLite’s online backup API. Keep personal data, sessions, and database backups outside Git.
2. Obtain an authorized managed PostgreSQL project and set DATABASE_URL on a staging backend. No managed infrastructure is created by these instructions. Use a separate database per environment. The schema owner needs migration rights.
3. From the repository root run `python dataset.py` and `python seed.py`. The first DB connection also migrates automatically. SQL versions are recorded in migrations. A second seed updates only original menu rows. Never regenerate the official identifiers.
4. For an existing SQLite installation, the in-place migration backfills SQL records from user state. A switch to a different managed server does **not** copy accounts automatically. For a data-bearing cutover, pause writes, back up again, and transfer the users table (id, email, password and state) into a fresh, access-controlled target with the legacy schema before running migration 001. Do this through a reviewed data migration, verify account counts and sampled order totals and require fresh logins. Do not copy active sessions or invitation keys. No cross-host data transfer was attempted here.
5. With a disposable backend, check `/health`, run the two MCP clients, and confirm restart persistence before routing user traffic.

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
