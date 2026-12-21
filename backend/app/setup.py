from contextlib import contextmanager
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.sqlite import SqliteSaver
from app.core.db import postgres
from app.core.config import settings as cfg


@contextmanager
def checkpointer():
    saver = (
        PostgresSaver.from_conn_string(cfg.database_url.replace("postgresql+psycopg:", "postgresql:"))
        if postgres
        else SqliteSaver.from_conn_string(cfg.checkpoint_path)
    )
    with saver as value:
        yield value


if __name__ == "__main__":
    with checkpointer() as cp:
        cp.setup()
