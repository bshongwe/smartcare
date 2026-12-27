-- SMARTCARE identity security foundation.
-- Raw session and one-time tokens are never stored in PostgreSQL.

CREATE TABLE IF NOT EXISTS identity.sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL
        REFERENCES identity.users(id) ON DELETE CASCADE,
    token_hash BYTEA NOT NULL UNIQUE
        CHECK (octet_length(token_hash) = 32),
    csrf_token_hash BYTEA,
    client_type TEXT NOT NULL
        CHECK (client_type IN ('web', 'mobile')),
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen_at TIMESTAMPTZ,
    user_agent TEXT,
    CONSTRAINT sessions_client_csrf_check CHECK (
        (client_type = 'web' AND csrf_token_hash IS NOT NULL)
        OR (client_type = 'mobile' AND csrf_token_hash IS NULL)
    ),
    CONSTRAINT sessions_expiry_after_creation
        CHECK (expires_at > created_at)
);

CREATE INDEX IF NOT EXISTS sessions_user_active_idx
    ON identity.sessions (user_id, expires_at DESC)
    WHERE revoked_at IS NULL;

CREATE INDEX IF NOT EXISTS sessions_expiry_idx
    ON identity.sessions (expires_at);

CREATE TABLE IF NOT EXISTS identity.one_time_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL
        REFERENCES identity.users(id) ON DELETE CASCADE,
    purpose TEXT NOT NULL
        CHECK (purpose IN ('email_verification', 'password_reset')),
    token_hash BYTEA NOT NULL UNIQUE
        CHECK (octet_length(token_hash) = 32),
    expires_at TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT one_time_tokens_expiry_after_creation
        CHECK (expires_at > created_at)
);

CREATE INDEX IF NOT EXISTS one_time_tokens_user_purpose_idx
    ON identity.one_time_tokens (user_id, purpose, expires_at DESC)
    WHERE consumed_at IS NULL;

CREATE INDEX IF NOT EXISTS one_time_tokens_expiry_idx
    ON identity.one_time_tokens (expires_at);

-- Fixed-window counters support database-backed throttling across API workers.
-- bucket_key must be a server-generated digest, never a raw email or IP address.
CREATE TABLE IF NOT EXISTS identity.auth_rate_limits (
    bucket_key TEXT PRIMARY KEY,
    window_started_at TIMESTAMPTZ NOT NULL,
    attempt_count INTEGER NOT NULL DEFAULT 0
        CHECK (attempt_count >= 0),
    blocked_until TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS auth_rate_limits_blocked_idx
    ON identity.auth_rate_limits (blocked_until)
    WHERE blocked_until IS NOT NULL;
