-- Keep synthetic demonstration records out of the verified public directory.
ALTER TABLE registry.facilities
    ADD COLUMN IF NOT EXISTS data_origin TEXT NOT NULL DEFAULT 'unclassified';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'facilities_data_origin_check'
          AND conrelid = 'registry.facilities'::regclass
    ) THEN
        ALTER TABLE registry.facilities
            ADD CONSTRAINT facilities_data_origin_check
            CHECK (data_origin IN ('official', 'synthetic', 'unclassified'));
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'facilities_synthetic_unpublishable'
          AND conrelid = 'registry.facilities'::regclass
    ) THEN
        ALTER TABLE registry.facilities
            ADD CONSTRAINT facilities_synthetic_unpublishable
            CHECK (
                data_origin <> 'synthetic'
                OR (
                    verification_status <> 'verified'
                    AND is_published = false
                )
            );
    END IF;
END
$$;

CREATE INDEX IF NOT EXISTS facilities_synthetic_demo_idx
    ON registry.facilities (name)
    WHERE data_origin = 'synthetic' AND is_active = true;

COMMENT ON COLUMN registry.facilities.data_origin IS
    'Provenance classification. Only official records can appear in public directory queries; unclassified records remain hidden.';
