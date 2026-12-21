"""Immutable v4 bootstrap. Install once during the migration or isolated test setup."""

from datetime import datetime, UTC
import json
from pathlib import Path

import sqlalchemy as sa


def bootstrap(connection: sa.Connection) -> None:
    now = datetime.now(UTC)
    # Deliberately independent of future ORM model definitions.
    common = [
        ("key", sa.String),
        ("title", sa.String),
        ("state", sa.String),
        ("rank", sa.Integer),
        ("payload", sa.JSON),
        ("revision", sa.Integer),
        ("created_at", sa.DateTime(timezone=True)),
    ]
    content = sa.table(
        "app_content",
        *(sa.column(k, t) for k, t in common),
        sa.column("kind", sa.String),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    revisions = sa.table(
        "content_revisions", *(sa.column(k, t) for k, t in common), sa.column("action", sa.String)
    )
    initial = json.loads(Path(__file__).with_name("content_seed.json").read_text("utf8"))
    rows = [
        dict(item, state="published", revision=1, created_at=now, updated_at=now) for item in initial
    ]
    connection.execute(content.insert(), rows)
    connection.execute(
        revisions.insert(), [{k: row[k] for k, _ in common} | {"action": "seed"} for row in rows]
    )
