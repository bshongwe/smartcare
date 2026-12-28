-- SMARTCARE authoritative facility-source provenance foundation.
-- This migration creates staging and review persistence only.
-- It does not ingest source data or modify public facility records.

CREATE TABLE registry.data_sources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code TEXT NOT NULL UNIQUE CHECK (btrim(code) <> ''),
    name TEXT NOT NULL CHECK (btrim(name) <> ''),
    owner TEXT NOT NULL CHECK (btrim(owner) <> ''),
    landing_url TEXT NOT NULL CHECK (btrim(landing_url) <> ''),
    endpoint TEXT,
    access_method TEXT NOT NULL
        CHECK (access_method IN (
            'manual', 'file', 'rest', 'gis', 'standards_api'
        )),
    permission_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (permission_status IN (
            'pending', 'approved', 'restricted', 'denied', 'expired'
        )),
    permission_evidence_uri TEXT,
    terms_reviewed_at TIMESTAMPTZ,
    allowed_fields TEXT[] NOT NULL DEFAULT '{}',
    prohibited_fields TEXT[] NOT NULL DEFAULT '{}',
    attribution_text TEXT,
    refresh_policy JSONB NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(refresh_policy) = 'object'),
    credential_secret_ref TEXT,
    is_enabled BOOLEAN NOT NULL DEFAULT false,
    created_by UUID REFERENCES identity.users(id) ON DELETE SET NULL,
    updated_by UUID REFERENCES identity.users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT data_sources_field_lists_disjoint
        CHECK (NOT (allowed_fields && prohibited_fields)),
    CONSTRAINT enabled_source_has_permission
        CHECK (
            NOT is_enabled OR (
                permission_status = 'approved'
                AND terms_reviewed_at IS NOT NULL
                AND permission_evidence_uri IS NOT NULL
                AND btrim(permission_evidence_uri) <> ''
                AND cardinality(allowed_fields) > 0
            )
        )
);

CREATE INDEX data_sources_status_enabled_idx
    ON registry.data_sources (permission_status, is_enabled);

CREATE TABLE registry.import_batches (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id UUID NOT NULL
        REFERENCES registry.data_sources(id) ON DELETE RESTRICT,
    initiated_by UUID REFERENCES identity.users(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN (
            'queued', 'running', 'completed',
            'completed_with_errors', 'failed'
        )),
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    received_count INTEGER NOT NULL DEFAULT 0 CHECK (received_count >= 0),
    new_count INTEGER NOT NULL DEFAULT 0 CHECK (new_count >= 0),
    changed_count INTEGER NOT NULL DEFAULT 0 CHECK (changed_count >= 0),
    unchanged_count INTEGER NOT NULL DEFAULT 0 CHECK (unchanged_count >= 0),
    rejected_count INTEGER NOT NULL DEFAULT 0 CHECK (rejected_count >= 0),
    review_candidate_count INTEGER NOT NULL DEFAULT 0
        CHECK (review_candidate_count >= 0),
    safe_error_summary TEXT,
    adapter_version TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT import_batches_completion_state CHECK (
        (status IN ('queued', 'running') AND completed_at IS NULL)
        OR (
            status IN ('completed', 'completed_with_errors', 'failed')
            AND completed_at IS NOT NULL
        )
    ),
    UNIQUE (id, source_id)
);

CREATE INDEX import_batches_source_started_idx
    ON registry.import_batches (source_id, started_at DESC);

CREATE TABLE registry.source_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id UUID NOT NULL
        REFERENCES registry.data_sources(id) ON DELETE RESTRICT,
    external_record_id TEXT NOT NULL
        CHECK (btrim(external_record_id) <> ''),
    latest_version_id UUID,
    applied_version_id UUID,
    workflow_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (workflow_status IN (
            'pending', 'review_required', 'approved', 'rejected', 'ignored'
        )),
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_id, external_record_id),
    UNIQUE (id, source_id)
);

CREATE INDEX source_records_workflow_idx
    ON registry.source_records (source_id, workflow_status, last_seen_at DESC);

CREATE TABLE registry.source_record_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_record_id UUID NOT NULL,
    source_id UUID NOT NULL,
    import_batch_id UUID NOT NULL,
    source_url TEXT,
    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    source_updated_at TIMESTAMPTZ,
    content_hash BYTEA NOT NULL
        CHECK (octet_length(content_hash) = 32),
    normalized_payload JSONB NOT NULL
        CHECK (jsonb_typeof(normalized_payload) = 'object'),
    adapter_version TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT source_versions_record_source_fk
        FOREIGN KEY (source_record_id, source_id)
        REFERENCES registry.source_records (id, source_id)
        ON DELETE RESTRICT,
    CONSTRAINT source_versions_batch_source_fk
        FOREIGN KEY (import_batch_id, source_id)
        REFERENCES registry.import_batches (id, source_id)
        ON DELETE RESTRICT,
    UNIQUE (id, source_record_id)
);

CREATE INDEX source_record_versions_history_idx
    ON registry.source_record_versions (source_record_id, created_at DESC);
CREATE INDEX source_record_versions_hash_idx
    ON registry.source_record_versions (source_record_id, content_hash);

ALTER TABLE registry.source_records
    ADD CONSTRAINT source_records_latest_version_fk
    FOREIGN KEY (latest_version_id, id)
    REFERENCES registry.source_record_versions (id, source_record_id)
    ON DELETE RESTRICT
    DEFERRABLE INITIALLY DEFERRED;

ALTER TABLE registry.source_records
    ADD CONSTRAINT source_records_applied_version_fk
    FOREIGN KEY (applied_version_id, id)
    REFERENCES registry.source_record_versions (id, source_record_id)
    ON DELETE RESTRICT
    DEFERRABLE INITIALLY DEFERRED;

CREATE TABLE registry.source_record_reviews (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_record_version_id UUID NOT NULL
        REFERENCES registry.source_record_versions(id) ON DELETE RESTRICT,
    decision TEXT NOT NULL
        CHECK (decision IN ('approved', 'rejected', 'ignored')),
    reviewed_by UUID NOT NULL
        REFERENCES identity.users(id) ON DELETE RESTRICT,
    reviewed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    decision_note TEXT,
    audit_event_id UUID UNIQUE
        REFERENCES audit.events(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX source_record_reviews_latest_idx
    ON registry.source_record_reviews (
        source_record_version_id, created_at DESC, id DESC
    );

CREATE TABLE registry.facility_match_candidates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_record_version_id UUID NOT NULL
        REFERENCES registry.source_record_versions(id) ON DELETE RESTRICT,
    candidate_facility_id UUID NOT NULL
        REFERENCES registry.facilities(id) ON DELETE RESTRICT,
    match_method TEXT NOT NULL
        CHECK (match_method IN (
            'authoritative_id',
            'exact_normalized_name_address',
            'manual_candidate'
        )),
    match_evidence TEXT NOT NULL,
    decision_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (decision_status IN ('pending', 'accepted', 'rejected')),
    reviewed_by UUID REFERENCES identity.users(id) ON DELETE RESTRICT,
    reviewed_at TIMESTAMPTZ,
    decision_note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT match_candidate_review_state CHECK (
        (decision_status = 'pending'
            AND reviewed_by IS NULL AND reviewed_at IS NULL)
        OR
        (decision_status IN ('accepted', 'rejected')
            AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)
    ),
    UNIQUE (source_record_version_id, candidate_facility_id)
);

CREATE INDEX facility_match_candidates_review_idx
    ON registry.facility_match_candidates (decision_status, created_at);

CREATE TABLE registry.facility_source_links (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    facility_id UUID NOT NULL
        REFERENCES registry.facilities(id) ON DELETE RESTRICT,
    source_record_id UUID NOT NULL
        REFERENCES registry.source_records(id) ON DELETE RESTRICT,
    source_record_version_id UUID NOT NULL,
    link_status TEXT NOT NULL DEFAULT 'active'
        CHECK (link_status IN ('active', 'revoked')),
    linked_by UUID NOT NULL
        REFERENCES identity.users(id) ON DELETE RESTRICT,
    linked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    revoked_by UUID REFERENCES identity.users(id) ON DELETE RESTRICT,
    revoked_at TIMESTAMPTZ,
    is_primary BOOLEAN NOT NULL DEFAULT false,
    CONSTRAINT facility_source_link_version_fk
        FOREIGN KEY (source_record_version_id, source_record_id)
        REFERENCES registry.source_record_versions (id, source_record_id)
        ON DELETE RESTRICT,
    CONSTRAINT facility_source_link_revocation_state CHECK (
        (link_status = 'active' AND revoked_by IS NULL AND revoked_at IS NULL)
        OR
        (link_status = 'revoked' AND revoked_by IS NOT NULL AND revoked_at IS NOT NULL)
    )
);

CREATE UNIQUE INDEX facility_source_links_active_record_idx
    ON registry.facility_source_links (source_record_id)
    WHERE link_status = 'active';
CREATE INDEX facility_source_links_facility_idx
    ON registry.facility_source_links (facility_id, link_status);
CREATE UNIQUE INDEX facility_source_links_primary_active_idx
    ON registry.facility_source_links (facility_id)
    WHERE link_status = 'active' AND is_primary = true;

-- Source snapshots and review decisions are append-only. Corrections are new
-- versions or new decisions; historical evidence must never be rewritten.
CREATE FUNCTION registry.reject_immutable_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'Rows in %.% are immutable', TG_TABLE_SCHEMA, TG_TABLE_NAME
        USING ERRCODE = '55000';
    RETURN NULL;
END;
$$;

CREATE TRIGGER source_record_versions_immutable
    BEFORE UPDATE OR DELETE ON registry.source_record_versions
    FOR EACH ROW EXECUTE FUNCTION registry.reject_immutable_mutation();

CREATE TRIGGER source_record_reviews_immutable
    BEFORE UPDATE OR DELETE ON registry.source_record_reviews
    FOR EACH ROW EXECUTE FUNCTION registry.reject_immutable_mutation();

COMMENT ON TABLE registry.data_sources IS
    'Approved facility source definitions; credentials use secret references only.';
COMMENT ON TABLE registry.import_batches IS
    'Auditable import executions; batches never write directly to public facilities.';
COMMENT ON TABLE registry.source_records IS
    'Stable external record identities; workflow_status is not an approval authority.';
COMMENT ON TABLE registry.source_record_versions IS
    'Immutable sanitized snapshots of allowlisted source fields.';
COMMENT ON TABLE registry.source_record_reviews IS
    'Append-only decisions tied to one exact immutable source version.';
COMMENT ON TABLE registry.facility_match_candidates IS
    'Human-reviewed facility match candidates tied to the exact source version.';
COMMENT ON TABLE registry.facility_source_links IS
    'Reviewed links from external source records to existing SMARTCARE facilities.';
