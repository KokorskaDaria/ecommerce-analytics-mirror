BEGIN;
ALTER TABLE app.datasets ADD COLUMN IF NOT EXISTS updated_at timestamptz;
UPDATE app.datasets d
SET updated_at = GREATEST(d.created_at, d.imported_at, (
    SELECT max(f.uploaded_at) FROM app.dataset_files f WHERE f.dataset_id = d.id
))
WHERE d.updated_at IS NULL;
ALTER TABLE app.datasets ALTER COLUMN updated_at SET DEFAULT now();
ALTER TABLE app.datasets ALTER COLUMN updated_at SET NOT NULL;

CREATE OR REPLACE FUNCTION app.touch_dataset_updated_at()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.name, NEW.revision, NEW.status, NEW.validation_report)
       IS DISTINCT FROM (OLD.name, OLD.revision, OLD.status, OLD.validation_report) THEN
        NEW.updated_at := statement_timestamp();
    END IF;
    RETURN NEW;
END;
$$;


DROP TRIGGER IF EXISTS touch_dataset_updated_at ON app.datasets;
CREATE TRIGGER touch_dataset_updated_at BEFORE UPDATE ON app.datasets
FOR EACH ROW EXECUTE FUNCTION app.touch_dataset_updated_at();
COMMIT;

