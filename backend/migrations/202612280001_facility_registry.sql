-- SMARTCARE facility registry permissions and public-directory controls.
-- Facility data in the MVP must be synthetic or approved public information.
ALTER TABLE registry.facilities
    ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT true,
    ADD COLUMN IF NOT EXISTS is_published BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE registry.facilities
    ADD CONSTRAINT facilities_publication_requires_verification
    CHECK (NOT is_published OR (is_active AND verification_status = 'verified'));
CREATE INDEX IF NOT EXISTS facilities_public_directory_idx
    ON registry.facilities (name)
    WHERE is_active = true AND is_published = true
      AND verification_status = 'verified';
CREATE TABLE IF NOT EXISTS registry.facility_user_access (
    facility_id UUID NOT NULL REFERENCES registry.facilities(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES identity.users(id) ON DELETE CASCADE,
    access_level TEXT NOT NULL DEFAULT 'manager' CHECK (access_level = 'manager'),
    assigned_by UUID REFERENCES identity.users(id) ON DELETE SET NULL,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (facility_id, user_id)
);
CREATE INDEX IF NOT EXISTS facility_user_access_user_idx
    ON registry.facility_user_access (user_id, facility_id);
COMMENT ON TABLE registry.facility_user_access IS
    'Facility-scoped registry permissions; assigned users must also hold the facility_manager role.';
