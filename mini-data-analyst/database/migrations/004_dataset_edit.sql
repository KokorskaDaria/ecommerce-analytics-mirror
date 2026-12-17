BEGIN;
CREATE TABLE IF NOT EXISTS app.dataset_edit_files (
    dataset_id uuid NOT NULL REFERENCES app.datasets(id) ON DELETE CASCADE,
    edit_id uuid NOT NULL,
    table_name text NOT NULL,
    filename varchar(120) NOT NULL,
    content bytea NOT NULL CHECK (octet_length(content) <= 2097152),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '24 hours',
    PRIMARY KEY (dataset_id, edit_id, table_name)
);
CREATE INDEX IF NOT EXISTS dataset_edit_files_expiry_idx ON app.dataset_edit_files(expires_at);
REVOKE ALL ON app.dataset_edit_files FROM PUBLIC;
COMMIT;
