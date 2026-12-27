from pathlib import Path

import psycopg

from backend.app.core.config import get_settings

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "backend" / "migrations"


def main() -> None:
    database_url = get_settings().database_url
    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is missing. Set it in the environment or .env file."
        )

    with psycopg.connect(database_url, autocommit=False) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS public.schema_migrations (
                version TEXT PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        connection.execute("SELECT pg_advisory_xact_lock(741920261)")
        for migration in sorted(MIGRATIONS.glob("*.sql")):
            version = migration.name
            applied = connection.execute(
                "SELECT 1 FROM public.schema_migrations WHERE version = %s",
                (version,),
            ).fetchone()
            if applied:
                print(f"SKIP {version}")
                continue
            connection.execute(migration.read_text(encoding="utf-8"))
            connection.execute(
                "INSERT INTO public.schema_migrations (version) VALUES (%s)",
                (version,),
            )
            print(f"APPLIED {version}")
        connection.commit()


if __name__ == "__main__":
    main()
