-- Complete persisted governance metadata for registry source onboarding.
-- Existing source definitions remain disabled until explicitly reviewed/enabled.

ALTER TABLE registry.data_sources
    ADD COLUMN permitted_use TEXT,
    ADD COLUMN permission_reviewed_by UUID
        REFERENCES identity.users(id) ON DELETE RESTRICT;

ALTER TABLE registry.data_sources
    ADD CONSTRAINT enabled_source_has_governance_metadata
    CHECK (
        NOT is_enabled OR (
            permitted_use IS NOT NULL AND btrim(permitted_use) <> ''
            AND attribution_text IS NOT NULL
            AND btrim(attribution_text) <> ''
            AND refresh_policy <> '{}'::jsonb
            AND permission_reviewed_by IS NOT NULL
        )
    );

COMMENT ON COLUMN registry.data_sources.permitted_use IS
    'Documented permitted purpose and display/use restrictions for this source.';
COMMENT ON COLUMN registry.data_sources.permission_reviewed_by IS
    'User who reviewed the source permission and reuse terms.';
COMMENT ON COLUMN registry.data_sources.refresh_policy IS
    'Structured source-specific refresh and freshness expectations.';
