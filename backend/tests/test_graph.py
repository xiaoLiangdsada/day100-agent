from app.services import jobs
from app.repository import Store
from app.core.db import SessionLocal
from app.schemas import GoalIn, Decision
from app import models as m


def setup_plan(s, **options):
    data = dict(
        title="Java 转型 AI 应用开发",
        direction="编程开发",
        level="Java 三年",
        minutes=60,
        start=s.today(),
    )
    return jobs.create_goal(s, GoalIn(**(data | options)))


def test_graph(user):
    with SessionLocal() as db:
        s = Store(db, 1)
        r = setup_plan(s)
        assert r["status"] == "WAITING_CONFIRMATION", r["error"]
        assert r["output"]["type"] == "clarify"
        assert not db.scalar(s.query(m.Plan))
        r = jobs.transition(s, r["id"], "resume", Decision(answer="独立交付可部署的应用"))
        assert r["status"] == "WAITING_CONFIRMATION", r["error"]
        assert len(r["output"]["window"]["limits"]) == 7
        assert not db.scalar(s.query(m.Plan))
        r = jobs.transition(s, r["id"], "resume", Decision())
        assert r["status"] == "SUCCESS", r["error"]
        assert s.version(r["goal_id"]).number == 1
        assert len(s.rows(m.Task)) == 14
