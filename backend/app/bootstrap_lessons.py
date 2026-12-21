"""Add new sample lessons once without replacing any staff-authored row or revision."""

from datetime import UTC, datetime
import sqlalchemy as sa

from app.lessons import course_rows


def bootstrap_lessons(connection: sa.Connection) -> None:
    content = sa.Table("app_content", sa.MetaData(), autoload_with=connection)
    history = sa.Table("content_revisions", sa.MetaData(), autoload_with=connection)
    now = datetime.now(UTC)
    for course in course_rows():
        if connection.scalar(sa.select(content.c.id).where(content.c.key == course["key"])):
            continue
        row = dict(course, state="published", revision=1, created_at=now)
        connection.execute(content.insert().values(**row, updated_at=now))
        del row["kind"]
        connection.execute(history.insert().values(**row, action="seed"))
