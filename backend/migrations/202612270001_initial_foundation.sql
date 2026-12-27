-- SMARTCARE initial database foundation.
-- All records created during the MVP demonstration must be synthetic.

CREATE SCHEMA IF NOT EXISTS identity;
CREATE SCHEMA IF NOT EXISTS registry;
CREATE SCHEMA IF NOT EXISTS audit;

CREATE TABLE IF NOT EXISTS identity.users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    display_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending_verification'
        CHECK (status IN ('pending_verification', 'active', 'suspended')),
    email_verified_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT users_email_normalized CHECK (email = lower(email))
);

CREATE UNIQUE INDEX IF NOT EXISTS users_email_unique
    ON identity.users (email);

CREATE TABLE IF NOT EXISTS identity.roles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS identity.user_roles (
    user_id UUID NOT NULL REFERENCES identity.users(id) ON DELETE CASCADE,
    role_id UUID NOT NULL REFERENCES identity.roles(id) ON DELETE RESTRICT,
    assigned_by UUID REFERENCES identity.users(id) ON DELETE SET NULL,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, role_id)
);

INSERT INTO identity.roles (code, name, description)
VALUES
    ('patient', 'Patient', 'Public user with access to personal workflows.'),
    ('nurse', 'Nurse', 'Authorised healthcare worker with nursing permissions.'),
    ('clinician', 'Clinician', 'Authorised clinician permissions.'),
    ('clinic_clerk', 'Clinic Clerk', 'Facility-scoped administrative operations.'),
    ('facility_manager', 'Facility Manager', 'Facility-level operational oversight.'),
    ('regional_admin', 'Regional Administrator', 'Approved regional aggregate access.'),
    ('platform_admin', 'Platform Administrator', 'Platform administration without automatic clinical access.')
ON CONFLICT (code) DO NOTHING;

CREATE TABLE IF NOT EXISTS registry.facilities (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    external_identifier TEXT,
    name TEXT NOT NULL,
    facility_type TEXT NOT NULL,
    address TEXT,
    location GEOGRAPHY(POINT, 4326),
    phone TEXT,
    verification_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK (verification_status IN ('unverified', 'pending', 'verified', 'rejected')),
    source_name TEXT,
    source_verified_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS facilities_external_identifier_unique
    ON registry.facilities (external_identifier)
    WHERE external_identifier IS NOT NULL;

CREATE INDEX IF NOT EXISTS facilities_location_gist
    ON registry.facilities USING GIST (location);

CREATE TABLE IF NOT EXISTS registry.services (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS registry.facility_services (
    facility_id UUID NOT NULL
        REFERENCES registry.facilities(id) ON DELETE CASCADE,
    service_id UUID NOT NULL
        REFERENCES registry.services(id) ON DELETE RESTRICT,
    availability_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK (availability_status IN ('unverified', 'available', 'unavailable', 'temporarily_unavailable')),
    source_name TEXT,
    source_updated_at TIMESTAMPTZ,
    verified_at TIMESTAMPTZ,
    PRIMARY KEY (facility_id, service_id)
);

CREATE TABLE IF NOT EXISTS audit.events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_user_id UUID REFERENCES identity.users(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id UUID,
    facility_id UUID REFERENCES registry.facilities(id) ON DELETE SET NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('success', 'denied', 'failure')),
    request_id TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS audit_events_actor_time_idx
    ON audit.events (actor_user_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS audit_events_resource_idx
    ON audit.events (resource_type, resource_id, occurred_at DESC);

-- Application roles must not be granted UPDATE or DELETE on audit.events.
-- Runtime DB credentials and grants are configured outside this migration.
