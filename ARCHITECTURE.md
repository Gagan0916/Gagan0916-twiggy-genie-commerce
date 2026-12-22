# Architecture

## Request path

```mermaid
flowchart LR
  Web[Browser] -->|Bearer token| API[FastAPI]
  Client[MCP client] -->|Bearer token at /mcp| MCP[FastMCP]
  API --> Genie[Genie]
  API --> Group[Group invitations]
  API --> Tools[Commerce tools]
  Genie --> Tools
  MCP --> Tools
  Group --> Policy[Menu and cart rules]
  Tools --> Policy
  Policy --> Data[(Catalogue and SQLite)]
```

The browser uses FastAPI over JSON, newline-delimited chat events and server-sent order updates. main.py authenticates both web requests and the official SDK's stateless Streamable HTTP endpoint. A request-local context carries the authenticated user ID. No public tool accepts a user ID.

Genie dispatches the same Python callables registered with FastMCP. It invokes them in process to avoid a second network hop. The SDK generates schemas from annotations and Pydantic models. The browser presents the tool trace followed by a word stream after execution. It does not stream model reasoning.

## Storefront

The public GET /api/catalog endpoint caches one anonymous open-restaurant menu per supported city. Authenticated requests go through search_restaurants for user-specific filtering and ETA. The browser further filters this result for discovery. The server always rechecks the original catalogue before cart mutations. Full restaurant names and IDs stay intact for ordering even when a card omits the numeric branch suffix.

A new visitor can browse without database writes. The first save, cart, preference or chat action creates a guest via POST /api/guest. POST /api/register converts that guest to an account in one transaction, invalidates its old tokens and issues a new one. GET /api/me combines the authenticated profile, saved restaurant IDs, cart and order history. PUT /api/saved/{rid} updates favourites. POST /api/reorder/{oid} only restores orders belonging to that account, requires an empty cart and revalidates the complete cart before committing.

The static frontend is served by FastAPI. static/catalog.js contains filtering, ranking and photo selection. static/store.js owns screen state, the side panels, account and ordering flows. The frontend renders catalogue strings and user input as escaped text. A same-origin content security policy limits resource loading. Streaming routes bypass compression to avoid buffering individual updates.

## Data and safety

At startup commerce.py indexes the supplied JSON and removes all restaurant descriptions. Profile checks run before menu results are exposed and again when constructing a cart. The is_open flag decides availability. A cart contains dishes from one restaurant. ETA is the slowest prep time plus ceiling of three minutes per approximate straight-line kilometre. Coordinates default to city centre unless the user shares a location. Address text is displayed separately.

SQLite stores a unique account, salted scrypt password hash and JSON state per user. Session rows contain SHA-256 digests of random bearer tokens with 30-day expiry. Browser tokens live in session storage. Logout revokes the session. Updates use BEGIN IMMEDIATE so two requests cannot consume one preview. A profile edit invalidates pending approval. A compatible cart survives the edit. Incompatible changes roll back with HTTP 409 until the user explicitly chooses to clear the cart.

A preview stores a random 256-bit ID, validated line items, total and five-minute expiry in the account. An edit invalidates it. Placement rebuilds the cart, verifies the snapshot and consumes approval with the order write. Above ₹2,000, the default budget or a retained lower chat limit, the first attempt records a challenge. A subsequent explicit approval must set extra_confirmed. External clients are responsible for collecting human consent. A server can verify the protocol sequence but cannot see the external conversation.

## Conversation and delivery

genie.py prioritizes pending approvals, tracking and cart edits. Ambiguous inputs prompt one question. A unique cart line enables quantity changes and milder replacements. The most recent order supplies “my usual”. Optional planner.py converts a message into validated search filters. It receives no catalogue descriptions, credentials or checkout tools. The local parser normalizes common English and Hinglish requests. It can miss negations, unusual units and complex combinations. Explicit chat limits carry into follow-up suggestions and swaps for the current cart. Saved dietary restrictions apply across the catalogue, chat, direct tools, group contributions and checkout. Spoken preferences do not rewrite the saved profile.

For comparison requests, Genie ranks eligible dishes by the meal period in India, dish and restaurant rating, ETA and price. A shortlist contains at most three distinct dishes. The server records their IDs, portion counts and the fastest, cheapest and highest-rated IDs for five minutes. Selections resolve against those IDs and go back through add_to_cart. If there is no exact match, Genie offers eligible alternatives or asks what to change. Neither path adds a substitute automatically.

## Shared orders

The host chooses an open restaurant in their city. POST /api/groups/start/{rid} returns a random invitation code. A link carries that code in the URL fragment. The server stores a digest with the host ID and a 30-minute expiry. Reissuing a link revokes its predecessor. The host browser checks /api/me every five seconds while the invitation is active.

POST /api/groups/visit uses the guest’s own bearer token and the invitation. It returns a menu filtered by both saved profiles, using the host’s delivery location, and a portion count. Each write adds one eligible portion, up to 25 per invitation. In the same SQLite transaction it invalidates the host’s shortlist and approval. No guest receives the host’s address, session token, confirmation ID or order history. The invitation grants no checkout permission. Closing it preserves the host’s cart.

## Order tracking

Each status read derives progress from the persisted order timestamp. Orders advance one stage per minute through PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED. Cancellation is available during the first two stages. The event stream checks the latest order every six seconds.

## Operating limits

This design targets one worker. SQLite serializes writes and the per-user chat lock is process-local. Before high traffic, move state to a shared transactional store, use distributed rate limits, rotate sessions, add account recovery and protect the public evaluation endpoint. Menu labels cannot establish cross-contact safety. Real fulfilment requires restaurant, payment and courier integrations.
