import pytest
from pydantic import ValidationError
from datetime import timedelta
from app.schemas import Roadmap
from app.services.plans import validate, window
from app.services.progress import statistics
from app.repository import Store
from app.core.db import SessionLocal
from app import models as m


def test_coverage_limits_duplicates():
    item = dict(
        day="2026-01-01",
        title="实现接口",
        minutes=35,
        description="创建接口",
        priority="高",
        steps=["测试"],
        criteria="返回成功",
        kind="实践",
    )
    validate([item], {item["day"]: 35})
    with pytest.raises(ValueError):
        validate([item], {item["day"]: 30})
    with pytest.raises(ValueError):
        validate([item, item], {item["day"]: 70})
    with pytest.raises(ValidationError):
        Roadmap.model_validate(
            {
                "phases": [dict(first=1, last=99, title="项目", milestone="初版", criteria="可用")],
                "weeks": ["练习"] * 15,
            }
        )


def test_calendar_budget(user):
    with SessionLocal() as db:
        s = Store(db, 1)
        today = s.today()
        goal = s.add(
            m.Goal,
            title="练习",
            description="",
            level="",
            outcome="",
            resources="",
            direction="自定义",
            minutes=95,
            difficulties="",
            start=today,
        )
        s.add(
            m.Checkin,
            goal_id=goal.id,
            day=today,
            actual=25,
            completed="整理资料",
            achievement="",
            difficulty="",
            score=3,
            tomorrow="",
            available=15,
        )
        limits = window(s, goal, "plan", today)["limits"]
        assert len(limits) == 7 and limits[str(today + timedelta(1))] == 15
        assert statistics(s, goal.id, today, 7)["actual"] == 25
