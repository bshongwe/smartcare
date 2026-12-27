from collections.abc import Iterator
from contextlib import contextmanager

import psycopg

from backend.app.core.config import get_settings


@contextmanager
def open_connection() -> Iterator[psycopg.Connection]:
    settings = get_settings()
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not configured.")

    with psycopg.connect(
        settings.database_url,
        connect_timeout=settings.db_connect_timeout_seconds,
    ) as connection:
        yield connection


def check_database() -> bool:
    settings = get_settings()
    if not settings.database_url:
        return False

    try:
        with psycopg.connect(
            settings.database_url,
            connect_timeout=settings.db_connect_timeout_seconds,
        ) as connection:
            connection.execute("SELECT 1")
        return True
    except psycopg.Error:
        return False
