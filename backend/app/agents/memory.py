"""Private memory and published CMS retrieval use separate SQL scopes and embedding spaces."""

import math
import re
import httpx
from sqlalchemy import select, or_, case
from sqlalchemy.orm import Session
from app import models as m
from app.core.config import settings as cfg
from app.core.db import postgres
from app.core.log import log
from app.repository import Store, public
from app.llm import policy


def encoder(db: Session) -> dict | None:
    if not postgres:
        return None
    p = policy.config(db)
    if p["mode"] == "mock":
        return None
    if p.get("embedding"):
        row = db.get(m.AIModel, p["embedding"])
        if row and row.enabled:
            return policy.spec(row)
    if cfg.embedding_base_url and cfg.embedding_api_key.get_secret_value():
        return dict(provider="legacy", model=cfg.embedding_model)
    return None


def space(spec: dict | None) -> str:
    if not spec:
        return ""
    return f"{spec['provider']}:{spec['model']}:{spec.get('revision', 0)}"


def vectorize(spec: dict, content: str) -> list[float]:
    name = spec["provider"]
    url = cfg.embedding_base_url.rstrip("/") if name == "legacy" else policy.endpoint(name)
    key = cfg.embedding_api_key.get_secret_value() if name == "legacy" else policy.credential(name)
    r = httpx.post(
        url + "/embeddings",
        headers={"Authorization": "Bearer " + key} if key else {},
        json={"model": spec["model"], "input": content[:1600]},
        timeout=5,
    )
    r.raise_for_status()
    vec = [float(x) for x in r.json()["data"][0]["embedding"]]
    if not 1 <= len(vec) <= 1536 or not all(map(math.isfinite, vec)) or not any(vec):
        raise ValueError("dimension")
    # The same suffix on both sides preserves cosine distance for smaller embeddings.
    return vec + [0.0] * (1536 - len(vec))


def embed(content: str, spec: dict | None = None) -> list[float] | None:
    if not spec:
        return None
    try:
        return vectorize(spec, content)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError) as exc:
        log("embedding", "fallback", error_code=type(exc).__name__)
        return None


def terms(text: str) -> list[str]:
    pieces = re.findall(r"[a-zA-Z0-9]{2,}|[\u4e00-\u9fff]{2,}", text[:100])
    return list(
        dict.fromkeys(
            [p[:40] for p in pieces]
            + [p[i : i + 2] for p in pieces if not p.isascii() for i in range(len(p) - 1)]
        )
    )[:16]


def search(store: Store, query: str, k: int) -> list[dict]:
    spec = encoder(store.db) if not store.db.get(m.User, store.uid).demo else None
    vector = embed(query, spec)
    matches = []
    if vector is not None:
        distance = m.Memory.embedding.cosine_distance(vector)
        stmt = store.query(
            m.Memory,
            m.Memory.confirmed.is_(True),
            m.Memory.embedding.is_not(None),
            m.Memory.space == space(spec),
            distance <= 1 - cfg.similarity_threshold,
        ).order_by(distance)
        matches = list(store.db.scalars(stmt.limit(k)))
    words = terms(query) or [query[:32]]
    hit = or_(*(m.Memory.content.icontains(w, autoescape=True) for w in words))
    manual = m.Memory.source.in_(["用户填写", "用户修订", "用户明确表达"])
    stmt = store.query(m.Memory, m.Memory.confirmed.is_(True), hit).order_by(
        manual.desc(), m.Memory.updated_at.desc()
    )
    rows = list(store.db.scalars(stmt.limit(k)))
    combined = [r for r in rows if r.source.startswith("用户")] + matches + rows
    return [public(v) for v in dict.fromkeys(combined)][:k]


def save(
    store: Store, content: str, source: str, *, rid: int | None = None, category: str = "fact"
) -> m.Memory:
    content = content[:1000].strip()
    existing = store.db.scalar(store.query(m.Memory, m.Memory.content == content))
    explicit = source.startswith("用户")
    if existing:
        if explicit:
            existing.source = source
            existing.confirmed = True
            existing.confidence = 1
            existing.category = category
            existing.source_run_id = rid
        return existing
    spec = encoder(store.db) if not store.db.get(m.User, store.uid).demo else None
    return store.add(
        m.Memory,
        content=content,
        source=source,
        confirmed=explicit,
        confidence=1 if explicit else 0.5,
        category=category,
        source_run_id=rid,
        embedding=embed(content, spec),
        space=space(spec),
    )


def passage(row: m.Content) -> str:
    p = row.payload
    return " ".join(
        [row.title]
        + [
            str(p[k])
            for k in (
                "category",
                "group",
                "muscle",
                "gear",
                "focus",
                "summary",
                "example",
                "outcome",
                "steps",
                "caution",
                "body",
            )
            if p.get(k)
        ]
    )[:1550]


def index_batch(db: Session, limit: int = 12) -> int:
    spec = encoder(db)
    if not spec:
        return 0
    c, v = m.Content, m.ContentVector
    rows = list(
        db.scalars(
            select(c)
            .outerjoin(v, v.content_id == c.id)
            .where(
                c.kind.in_(["direction", "exercise", "article", "routine"]),
                c.state == "published",
                or_(v.id.is_(None), v.revision != c.revision, v.space != space(spec)),
            )
            .order_by(c.id)
            .limit(limit)
            .with_for_update(of=c, skip_locked=True)
        )
    )
    n = 0
    for row in rows:
        vec = embed(passage(row), spec)
        if not vec:
            break
        current = db.scalar(select(v).where(v.content_id == row.id))
        if current is None:
            current = v(content_id=row.id)
            db.add(current)
        current.space, current.revision, current.embedding = space(spec), row.revision, vec
        n += 1
    db.commit()
    return n


def lookup(
    db: Session,
    kind: str,
    query: str,
    k: int,
    ident: int | None = None,
    revision: int | None = None,
    semantic: bool = True,
) -> list[dict]:
    c, v = m.Content, m.ContentVector
    stmt = select(c).where(c.kind == kind, c.state == "published")
    if ident:
        stmt = stmt.where(c.id == ident)
    if revision:
        stmt = stmt.where(c.revision == revision)
    if ident or not query:
        rows = list(db.scalars(stmt.order_by(c.rank, c.id).limit(k)))
    else:
        spec = encoder(db) if semantic else None
        vector = embed(query, spec)
        fields = [c.title, c.key] + [
            c.payload[key].as_string()
            for key in (
                "group",
                "muscle",
                "gear",
                "body",
                "category",
                "focus",
                "english",
                "summary",
                "example",
            )
        ]
        matches = [
            or_(*(f.icontains(token, autoescape=True) for f in fields))
            for token in terms(query)[:8] or [query]
        ]
        rank = sum(case((hit, 1), else_=0) for hit in matches)
        rows = list(
            db.scalars(
                stmt.where(or_(*matches))
                .order_by((c.title == query).desc(), rank.desc(), c.rank, c.id)
                .limit(k)
            )
        )
        if vector is not None:
            distance = v.embedding.cosine_distance(vector)
            ranked = stmt.join(v, v.content_id == c.id).where(
                v.revision == c.revision,
                v.space == space(spec),
                distance <= 1 - cfg.similarity_threshold,
            )
            semantic_hits = list(db.scalars(ranked.order_by(distance).limit(k)))
            # Reciprocal rank fusion. A direct title match takes precedence.
            scores = {}
            for group in (rows, semantic_hits):
                for i, entry in enumerate(group):
                    scores[entry] = scores.get(entry, 0) + 1 / (10 + i)
            rows = sorted(scores, key=lambda row: (row.title != query, -scores[row], row.rank, row.id))
    out = []
    for r in dict.fromkeys(rows):
        item = dict(
            id=r.id, key=r.key, kind=kind, title=r.title, revision=r.revision, summary=passage(r)[:205]
        )
        if ident:
            item["details"] = {
                key: (value[:1600] if isinstance(value, str) else value)
                for key, value in r.payload.items()
                if key not in ("cover", "frames", "video", "url", "demo", "link")
            }
        out.append(item)
    return out[:k]
