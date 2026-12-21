from datetime import UTC, datetime
from collections.abc import Iterator
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, Session, DeclarativeBase
from app.core.config import settings as cfg


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


postgres = cfg.database_url.startswith("postgresql")
engine = create_engine(
    cfg.database_url,
    pool_pre_ping=True,
    hide_parameters=True,
    connect_args={"options": "-c timezone=UTC"}
    if postgres
    else {"check_same_thread": False, "timeout": 30},
)
if not postgres:

    @event.listens_for(engine, "connect")
    def pragmas(dbapi_connection, _) -> None:
        dbapi_connection.execute("PRAGMA foreign_keys=ON")
        dbapi_connection.execute("PRAGMA journal_mode=WAL")


SessionLocal = sessionmaker(engine, expire_on_commit=False)


def session() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db
