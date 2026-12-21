"""Ten reproducible business scenarios. CI provider = Mock. No inference claims."""

from datetime import date, timedelta
import json
from pathlib import Path
import pytest
from sqlalchemy import select
from app import models as m
from app.core.db import SessionLocal
from app.agents.evaluation import measure
from test_flow import api
from test_content import editor as editor, action, find

CASES = json.loads((Path(__file__).parents[1] / "evaluations" / "cases.json").read_text("utf-8"))


def score(c, r, case):
    proposal = r["output"]
    with SessionLocal() as db:
        catalog = {
            row.id: (row.key, row.revision, row.title)
            for row in db.scalars(select(m.Content).where(m.Content.state == "published"))
        }
    trace = api(c, f"/admin/ai/trace/{r['id']}")
    metrics = measure(
        proposal["road"],
        proposal["tasks"],
        proposal["window"]["limits"],
        catalog,
        case["keywords"],
        trace,
    )
    assert all(
        metrics[key]
        for key in ("schema", "continuous", "within_limits", "actionable", "references", "unique")
    ), metrics
    assert metrics["topics"] and metrics["days"] == 7, metrics
    assert metrics["mode"] == "mock" and metrics["tokens"] == 0 and metrics["active_ms"] > 0
    assert metrics["review"] == "pending"


@pytest.mark.parametrize("case", CASES, ids=[item["id"] for item in CASES])
def test_case(editor, case):
    c = editor
    today = date.fromisoformat(api(c, "/me")["today"])
    body = {key: case[key] for key in ("title", "direction", "minutes", "level", "outcome")}
    body.update(
        start=str(today - timedelta(days=case["elapsed"])), resources="个人电脑、笔记本或自备训练场地"
    )
    proposal = api(c, "/goals", body)
    score(c, proposal, case)
    kind = case["id"]
    if kind == "offline":
        used = proposal["output"]["tasks"][0]["workout"][2]["exercise_id"]
        action(c, find(c, "exercise", used), "offline")
        rid = proposal["id"]
        failed = api(c, f"/runs/{rid}/resume", dict(gate=proposal["output"]["gate"]))
        assert failed["status"] == "FAILED" and not api(c, "/goals/1")["plan"]
        new = api(c, f"/runs/{rid}/retry", {})
        assert new["status"] == "WAITING_CONFIRMATION", new
        assert not any(p["exercise_id"] == used for t in new["output"]["tasks"] for p in t["workout"])
        assert new["output"]["gate"] != proposal["output"]["gate"]
        score(c, new, case)
        proposal = new
    initial = api(c, f"/runs/{proposal['id']}/resume", dict(gate=proposal["output"]["gate"]))
    assert initial["status"] == "SUCCESS" and initial["output"]["version"] == 1
    board = api(c, "/goals/1")
    if kind == "short":
        assert sum(t["minutes"] for t in board["tasks"]) <= 5
    if kind == "fitness":
        assert any(t["workout"] and t["sources"] for t in board["tasks"])
    if kind not in ("missed", "change", "reject"):
        return
    if kind == "missed":
        assert board["week"]["streak_missed"] >= 4
    cmd = {} if kind == "missed" else dict(message="交付目标改为 HTTP 服务", minutes=15)
    r = api(c, "/goals/1/jobs/review", cmd)
    assert r["status"] == "WAITING_CONFIRMATION" and r["output"]["diff"]
    if kind == "change":
        assert all(n <= 15 for n in r["output"]["window"]["limits"].values())
    if kind == "missed":
        assert r["output"]["report"]["adjust"] and r["output"]["report"]["reasons"]
    accepted = kind != "reject"
    decided = api(
        c, f"/runs/{r['id']}/resume", dict(gate=r["output"]["gate"], accept=accepted, version=1)
    )
    assert decided["status"] == "SUCCESS"
    current = api(c, "/goals/1")
    assert current["plan"]["number"] == (2 if accepted else 1)
    assert api(c, "/goals/1/versions/1")["document"] == board["plan"]["document"]
    if not accepted:
        assert current["versions"] == board["versions"] and current["tasks"] == board["tasks"]
