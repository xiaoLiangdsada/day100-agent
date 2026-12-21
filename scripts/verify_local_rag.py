"""Run inside the backend container after activating the local embedding route.
All temporary rows are rolled back, including the two sandbox identities.
"""

from secrets import token_hex
from sqlalchemy import select
from app import models as m
from app.agents import memory
from app.core.db import SessionLocal, postgres
from app.repository import Store


def verify():
    assert postgres
    with SessionLocal() as db:
        spec = memory.encoder(db)
        assert spec and spec["provider"] == "local-embedding"
        users = [m.User(email=token_hex(12) + "@example.org", password_hash="!") for _ in range(2)]
        db.add_all(users)
        db.flush()
        first, second = [Store(db, u.id) for u in users]
        source = "我习惯在晚上阅读技术书籍，清晨很难集中注意力"
        question = "我倾向于夜间读技术书，早起不容易专心"
        own = memory.save(first, source, "test")
        foreign = memory.save(second, question, "test")
        db.flush()
        vector = memory.embed(question, spec)
        assert vector and own.embedding is not None
        similarity = 1 - db.scalar(
            select(m.Memory.embedding.cosine_distance(vector)).where(m.Memory.id == own.id)
        )
        results = memory.search(first, question, 3)
        assert [r["id"] for r in results] == [own.id] and foreign.id != own.id
        print("private similarity", round(similarity, 4), "isolated", True)
        content = m.Content(
            kind="direction",
            key=token_hex(8),
            title="偏好样本",
            payload={"outcome": source},
            state="published",
            revision=1,
        )
        db.add(content)
        db.flush()
        vec = memory.embed(memory.passage(content), spec)
        assert vec
        db.add(
            m.ContentVector(content_id=content.id, revision=1, space=memory.space(spec), embedding=vec)
        )
        db.flush()

        def found(semantic=True):
            return any(
                row["id"] == content.id
                for row in memory.lookup(db, "direction", source, 10, semantic=semantic)
            )

        assert not found(False) and found()
        content.revision = 2
        db.flush()
        assert not found()
        content.revision = 1
        content.state = "offline"
        db.flush()
        assert not found() and not memory.lookup(db, "direction", "", 1, ident=content.id)
        db.rollback()
        print(
            "PASS real local embeddings: semantic-only CMS hit, stale version and offline suppressed, two users isolated"
        )


if __name__ == "__main__":
    verify()
