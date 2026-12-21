"""Run inside the backend container. No external request, rolls back all inserted rows."""

from secrets import token_hex
from unittest.mock import patch
from app.agents import memory
from app.core.db import SessionLocal, postgres
from app.models import User, Memory
from app.repository import Store


def verify() -> None:
    assert postgres
    with SessionLocal() as db:
        users = [User(email=token_hex(10) + "@example.com", password_hash="!") for _ in range(2)]
        db.add_all(users)
        db.flush()
        vector = [1.0] + [0.0] * 1535
        space = memory.space(memory.encoder(db))
        a, b = [Store(db, u.id) for u in users]
        a.add(Memory, content="one", source="test", space=space, embedding=vector)
        a.add(Memory, content="two", source="test", space=space, embedding=list(reversed(vector)))
        b.add(Memory, content="private", source="test", space=space, embedding=vector)
        with patch.object(memory, "embed", return_value=vector):
            found = memory.search(a, "one", 3)
            assert [x["content"] for x in found] == ["one"]
        with patch.object(memory, "embed", return_value=None):
            assert len(memory.search(a, "one", 3)) == 2
        db.rollback()
    print("PASS: pgvector cosine, threshold, isolation, SQL fallback")


if __name__ == "__main__":
    verify()
