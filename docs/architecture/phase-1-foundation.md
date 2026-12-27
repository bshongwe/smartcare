# Phase 1 — Engineering foundation

## Decisions

- FastAPI modular monolith; Python 3.12+.
- Layerbase-managed PostgreSQL 19 with PostGIS and pgvector.
- SQL migrations are version-controlled in `backend/migrations`.
- The backend is the only application tier permitted to connect to PostgreSQL.
- Mobile and web clients call the versioned API; database credentials never ship to clients.
- Demonstration data is synthetic only.

## Initial domains

- `identity`: user accounts, roles and role assignments.
- `registry`: facilities, services and their availability observations.
- `audit`: security and administrative event history.

## Authentication boundary

Authentication will be implemented and reviewed as a separate incremental change. Do not treat the initial identity tables as a complete authentication implementation. Before enabling registration, add session/token lifecycle, email verification, password recovery, rate limiting, account lockout policy, secure secret management and tests for facility/resource authorisation.

## Database rules

- Keep connection strings in environment variables; never commit secrets.
- Require TLS for hosted database connections.
- Run migrations from a controlled deployment or operator workflow, not from API startup.
- Back up/export before destructive schema changes.
- Keep audit records append-only for the application role.
- Enforce facility scope and resource-level authorisation in backend queries.
- Operational information must expose source and freshness; stale observations must not be represented as current.

## Local development

1. Create a virtual environment and install the project with development extras.
2. Copy `.env.example` to `.env` and set `DATABASE_URL`.
3. Run migrations with `python scripts/migrate.py`.
4. Start the API with `uvicorn backend.app.main:app --reload`.

The API exposes `/health/live` and `/health/ready`. Readiness checks database connectivity.
