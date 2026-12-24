CREATE TABLE recovery_credentials (
    owner TEXT NOT NULL REFERENCES users(id),
    kind TEXT NOT NULL CHECK(kind IN ('email','backup')),
    token_hash TEXT NOT NULL UNIQUE,
    issued DOUBLE PRECISION NOT NULL,
    expires DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (owner,kind)
);
CREATE INDEX idx_recovery_expires ON recovery_credentials(expires);
CREATE TABLE checkout_attempts (
    reference TEXT PRIMARY KEY,
    owner TEXT NOT NULL REFERENCES users(id),
    session_id TEXT NOT NULL UNIQUE,
    mode TEXT NOT NULL CHECK(mode IN ('stripe_test','stripe_live')),
    amount INTEGER NOT NULL CHECK(amount>0),
    state TEXT NOT NULL CHECK(state IN ('pending','verified','review','expired')),
    order_id TEXT UNIQUE REFERENCES orders(id),
    updated DOUBLE PRECISION NOT NULL,
    CHECK ((state='verified') = (order_id IS NOT NULL))
);
CREATE INDEX idx_checkout_owner ON checkout_attempts(owner,state,updated);
