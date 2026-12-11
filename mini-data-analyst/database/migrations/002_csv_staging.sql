-- Apply AFTER 001. No changes to ecommerce or its records.
BEGIN;
ALTER TABLE app.datasets ADD COLUMN IF NOT EXISTS validation_report jsonb;
ALTER TABLE app.datasets ADD COLUMN IF NOT EXISTS validated_revision integer;
CREATE TABLE IF NOT EXISTS app.dataset_files (
 dataset_id uuid NOT NULL REFERENCES app.datasets(id) ON DELETE CASCADE,
 table_name text NOT NULL CHECK(table_name IN ('categories','countries','customers','devices','event_types','events','order_items','orders','payment_methods','price_changes','products','reviews','sessions','traffic_sources')),
 filename varchar(120) NOT NULL,
 content bytea NOT NULL CHECK(octet_length(content)<=2097152),
 row_count integer NOT NULL CHECK(row_count BETWEEN 0 AND 50000),
 uploaded_at timestamptz NOT NULL DEFAULT now(),
 expires_at timestamptz NOT NULL DEFAULT now()+interval '24 hours',
 PRIMARY KEY(dataset_id,table_name)
);
CREATE INDEX IF NOT EXISTS dataset_files_expiry_idx ON app.dataset_files(expires_at);
CREATE TABLE IF NOT EXISTS app.csv_rate_limits (
 scope text PRIMARY KEY,
 bucket timestamptz NOT NULL DEFAULT date_trunc('minute',now()),
 requests integer NOT NULL DEFAULT 0
);
INSERT INTO app.csv_rate_limits(scope) VALUES ('global') ON CONFLICT DO NOTHING;
REVOKE ALL ON app.dataset_files, app.csv_rate_limits FROM PUBLIC;
COMMIT;
