from alembic import context
from app.core.db import engine, postgres
from app.models import Base


def include_name(name: str | None, type_: str, parent_names: dict) -> bool:
    # Managed by PostgresSaver.setup(), not SQLAlchemy business migrations.
    return type_ != "table" or name not in {
        "checkpoints", "checkpoint_blobs", "checkpoint_writes", "checkpoint_migrations"
    }


with engine.connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        render_as_batch=not postgres,
        include_name=include_name,
    )
    with context.begin_transaction():
        context.run_migrations()
