from collections.abc import Iterator

import psycopg
from psycopg_pool import ConnectionPool

from backend.app.core.config import get_settings


def open_connection() -> Iterator[psycopg.Connection]:
    settings = get_settings()
    with psycopg.connect(
        settings.database_url,
        connect_timeout=settings.db_connect_timeout_seconds,
    ) as connection:
        yield connection


def check_database() -> bool:
    settings = get_settings()
    try:
        with psycopg.connect(
            settings.database_url,
            connect_timeout=settings.db_connect_timeout_seconds,
        ) as connection:
            connection.execute("SELECT 1")
        return True
    except psycopg.Error:
        return False
