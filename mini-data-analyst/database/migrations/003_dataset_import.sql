BEGIN;
ALTER TABLE app.datasets DROP CONSTRAINT IF EXISTS datasets_status_check;
ALTER TABLE app.datasets ADD CONSTRAINT datasets_status_check CHECK(status IN ('draft','ready'));
ALTER TABLE app.datasets ADD COLUMN IF NOT EXISTS schema_name text;
ALTER TABLE app.datasets ADD COLUMN IF NOT EXISTS imported_revision integer;
ALTER TABLE app.datasets ADD COLUMN IF NOT EXISTS imported_at timestamptz;
ALTER TABLE app.datasets ADD COLUMN IF NOT EXISTS imported_rows integer NOT NULL DEFAULT 0;
ALTER TABLE app.datasets ADD COLUMN IF NOT EXISTS imported_bytes bigint NOT NULL DEFAULT 0;
CREATE UNIQUE INDEX IF NOT EXISTS datasets_schema_unique ON app.datasets(schema_name);
CREATE TABLE IF NOT EXISTS app.dataset_import_files (
 dataset_id uuid NOT NULL REFERENCES app.datasets(id) ON DELETE CASCADE,
 table_name text NOT NULL,
 filename varchar(120) NOT NULL,
 row_count integer NOT NULL,
 size_bytes integer NOT NULL,
 PRIMARY KEY(dataset_id,table_name)
);
REVOKE ALL ON app.dataset_import_files FROM PUBLIC;
COMMIT;
