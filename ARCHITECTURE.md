# How a request becomes an order

```mermaid
flowchart TD
  Browser["Twiggy storefront"] --> Routes["FastAPI · REST and NDJSON"]
  Browser --> Events["Authenticated SSE /api/events"]
  Assistant["External assistant or Inspector"] --> MCP["FastMCP · /mcp"]
  Routes --> Auth["Bearer session → request-scoped owner"]
  MCP --> Auth
  Auth --> Genie["Genie conversation controller"]
  Genie --> Planner["Optional search-only model"]
  Genie --> Tools
  Auth --> Tools["Shared registered commerce functions"]
  Tools --> Policy["Diet, allergy, budget, ETA, preview and approval checks"]
  Policy --> Catalogue["Verified original JSON in memory"]
  Policy --> Storage["Transactional owner state and SQL indexes"]
  Storage --> PG["PostgreSQL pool in production"]
  Storage --> Local["SQLite in development"]
  Events --> Storage
```

## Trust boundaries

The static browser can browse a city without creating an account. Its first mutation obtains an isolated guest session. Sign-up can convert a guest and rotates the session. Login uses scrypt with a unique random per-user salt, n=16384, r=8, p=1. Sessions use 40 random bytes. Only their SHA-256 digests and expiration are stored. The server validates the bearer on each protected request. Logout revokes that session. The optional HttpOnly guest recovery cookie lasts 24 hours and only works at the resume route with a custom header. The browser keeps bearer state per tab. A shared device user should sign out.

FastAPI authentication wraps the mounted SDK before routing. ContextVar identity selects one aggregate. A client cannot pick a user by supplying an ID. The public evaluation endpoint makes a fresh owner, restricts cities and never takes an existing identity. The per-process throttle allows 90 evaluation issues per source per minute. Login and signup have a tighter limit of 15. Use one worker for this demo. Centralize abuse controls and conversational serialization when scaling.

## Shared code

- `commerce.py` registers tools once with the official SDK. REST calls validate the same functions. Genie calls them in process with the current identity. No extra loopback HTTP call or independent agent checkout is needed.
- `dataset.py` checks hashes and field invariants. `seed.py` upserts the six official cities. SQL stores original records, including intentionally hostile descriptions. Runtime search drops descriptions, builds per-restaurant menus, then adds clearly prefixed illustrative branches from `locations.py`. Official evaluation accounts cannot switch to them.
- `discovery.py` keeps restaurant-name results apart from matching dishes. A name-only hit has an empty matches array. Ask for a menu by ID to browse that restaurant. An explicit cuisine or restaurant_name filter selects matching menus. Browser filtering works over the current eligible catalogue. All mutations repeat backend checks.
- The optional OpenAI-compatible planner receives the user's utterance and a bounded search schema. It has no ordering, profile editing or approval capability. The local parser applies deterministic restrictions. Responses contain server catalogue entries. The trace allowlists numeric search limits, portion counts, diet and dish identifiers, then emits a compact result summary. Credentials, addresses and preview IDs stay out of traces. Chat transcripts themselves can include addresses. Use demo data.
- The browser streams newline-delimited JSON through `/api/chat`. Tool events enter an async queue as registered calls finish. The local response streams in words. The model is a structured search planner, not a token generator. Recent conversation pairs (up to 20), choice IDs, cart limits and pending preview survive refresh. “No” invalidates a pending chat approval. The optional planner times out and falls back to local parsing.

## Clarification and substitutions

A meal time alone triggers one question before the optional planner runs. The account keeps the outstanding request for up to five minutes. A reply can supply the missing dish or identify one basket line for an edit. Cart or profile changes clear this state. A new question revokes the pending chat approval.

A milder replacement keeps the number of portions and reuses the active restrictions. Genie can apply a compatible change directly within the same restaurant at the same or lower price. A price increase or a new kitchen requires selecting an option first. The shortlist holds the quoted prices and expires in five minutes. Selecting a stale price fails. The commerce tool rechecks eligibility, and the new preview needs fresh checkout approval.

## Distance and money

Haversine distance uses a 6,371 km Earth radius. Travel minutes are the ceiling of distance times three, assuming 20 km/h. Each dish adds its original prep time. One restaurant per basket, parallel preparation and one trip give the maximum line ETA. Portion count does not multiply prep time. Address text is never geocoded. GPS or supplied lat/lng takes priority. Both coordinates must be available to replace the centre.

City | Latitude | Longitude
---|---:|---:
Bengaluru | 12.972 | 77.595
Mumbai | 19.076 | 72.878
Delhi | 28.614 | 77.209
Hyderabad | 17.385 | 78.487
Chennai | 13.083 | 80.271
Pune | 18.520 | 73.857

Prices use whole rupees. Tax and delivery fee are explicitly zero in the simulator. Search max_price applies per portion. Genie subtracts existing lines and divides a stated total across requested servings. Explicit basket constraints survive edits, swaps, preview and placement. The default budget guides recommendations and is a separate second-approval threshold. Direct multi-portion requests can generate an above-default preview. A stated cap cannot be overruled with a second approval. Clear the basket to discard its constraints.

Diet and structured allergens are checked on every orderable line. Nonveg permits all compatible types. Eggetarian excludes meat. Jain requires both vegetarian and the dataset flag. Missing or malformed allergen data fails closed. Alias handling is limited to the supported labels. No catalogue can certify kitchen cross-contact.

## Transaction boundaries

SQL in `migrations/001_commerce.sql` retains the existing accounts and adds profiles, addresses, preferences, conversations, favourites, carts, items, orders, line snapshots, status events, confirmations and groups. An account's JSON aggregate is authoritative for request reads. `storage.project` updates only changed relational records inside the same transaction. This allows a compatible migration and straightforward auditing. Historical prices and prefixed demo IDs are independent of the official menu index. Data volume per owner is a scaling limit.

SQLite takes an immediate write transaction. PostgreSQL locks the selected owner row with SELECT FOR UPDATE and uses a bounded psycopg pool. Migrations take a transaction-scoped advisory lock. A preview records the owner, version, price and ETA snapshots, address and profile snapshot, total, mode and five-minute expiry. A new preview supersedes the previous one. Checkout recomputes the basket under that lock. The active confirmation digest must move to consumed exactly once, pointing to a unique order. Any failure rolls back both writes. An ordinary approval followed by a different explicit confirmation is required above ₹2,000 or the default budget. Duplicating either operation alone cannot place an expensive order. The client remains responsible for obtaining a human's consent before calling the tool.

Group invitations store only the digest of a random 32-byte code and expire after 30 minutes. Guest edits are indexed by authenticated participant and restricted to their lines. Addition intersects guest and host eligibility. Checkout checks current participant profiles for active group contributions. The public bill exposes display aliases and subtotals. Closing a link keeps the basket under host control. Only the host can obtain its preview. The client polls for changes at five to six second intervals.

## Simulator and memory

An order has a creation timestamp and a durable schedule at 0, 60, 120, 180 and 240 seconds. PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED. Status is computed on read even after restart. Future scheduled events are excluded from the client timeline. Cancellation is terminal and permitted only before 120 seconds. The simulator clock is intentionally accelerated and independent of the displayed menu ETA. SSE checks session validity and state every three seconds. The browser polls on stream failure and reconnects. The Orders view includes the restaurant, timestamps and ETA.

Personalized suggestions use saved spice and meal preferences, favourites and eligible past combinations. Frequency wins, recency breaks ties. Cancelled orders are excluded. Forgetting past choices advances a memory cutoff, clears conversational state and resets spice and meal preferences without deleting accounting records. New orders can form new preferences unless memory is switched off. The application does not infer weather.
