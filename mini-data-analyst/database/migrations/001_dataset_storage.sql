-- Run once in Neon SQL Editor or DBeaver. Does not modify ecommerce.
BEGIN;
CREATE SCHEMA IF NOT EXISTS app;
CREATE TABLE IF NOT EXISTS app.owners (
    token_hash text PRIMARY KEY CHECK (token_hash ~ '^[0-9a-f]{64}$'),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS app.datasets (
    id uuid PRIMARY KEY,
    owner_hash text NOT NULL REFERENCES app.owners(token_hash),
    name varchar(100) NOT NULL CHECK (length(btrim(name)) > 0),
    status text NOT NULL DEFAULT 'draft' CHECK (status = 'draft'),
    created_at timestamptz NOT NULL DEFAULT now(),
    revision integer NOT NULL DEFAULT 0 CHECK (revision >= 0)
);
CREATE INDEX IF NOT EXISTS datasets_owner_created_idx ON app.datasets(owner_hash, created_at DESC);
REVOKE ALL ON SCHEMA app FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA app FROM PUBLIC;
COMMIT;
