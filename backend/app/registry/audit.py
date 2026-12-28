from typing import Any
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb


def write_audit(
    connection: psycopg.Connection,
    *,
    actor_user_id: UUID,
    action: str,
    resource_type: str,
    resource_id: UUID,
    facility_id: UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    connection.execute(
        """
        INSERT INTO audit.events
            (actor_user_id, action, resource_type, resource_id,
             facility_id, outcome, metadata)
        VALUES (%s, %s, %s, %s, %s, 'success', %s)
        """,
        (
            actor_user_id, action, resource_type, resource_id, facility_id,
            Jsonb(metadata or {}),
        ),
    )


