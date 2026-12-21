import json
from pathlib import Path

import httpx

from app import lessons, models as m
from app.core.config import settings
from app.core.db import SessionLocal
from app.llm import gateway
from sqlalchemy import select
from test_flow import api
from test_training import ask, create, log


def goal(c):
    return dict(
        title="3个月学习英语",
        direction="学习成长",
        level="零基础",
        outcome="读准字母并独立完成自我介绍",
        minutes=30,
        start=api(c, "/me")["today"],
    )


def test_single_generation_and_same_teaching(user, monkeypatch):
    calls = []

    def response(url, **kwargs):
        context = json.loads(kwargs["json"]["messages"][1]["content"])
        calls.append(context)
        count = len(context["first_week"])
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "stages": [{"title": "学习英语", "criteria": "独立对话"}] * 4,
                                    "weeks": ["学习字母发音"] * 15,
                                    "days": [
                                        {
                                            "title": "练习英语字母发音",
                                            "drill": "对照 A B C 跟读",
                                            "check": "独立读准字母",
                                        }
                                    ]
                                    * count,
                                }
                            )
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(gateway.httpx, "post", response)
    payload = goal(user)
    run = api(user, "/goals", payload)
    assert run["status"] == "WAITING_CONFIRMATION" and run["output"]["type"] == "approve"
    assert len(calls) == 1 and calls[0]["profile"]["level"] == "零基础"
    assert "编程开发" not in str(calls)
    output = run["output"]
    assert output["road"]["phases"][-1]["last"] == 100
    assert output["tasks"][0]["sources"][0]["key"] == "lesson-english-letters"
    assert len(output["tasks"]) == 7 and all(t["minutes"] == 30 for t in output["tasks"])
    monkeypatch.setattr(settings, "llm_provider", "mock")
    assert api(user, f"/runs/{run['id']}/resume", {})["status"] == "SUCCESS"
    brief = api(user, "/goals/1/brief")
    teach = brief["next"]["lesson"]
    assert teach["lesson"] == "english-letters"
    reply = ask(user, "给我一个教学视频")
    assert reply["lesson"] == teach and not reply["exercise_id"] and "动作库" not in reply["answer"]
    assert ask(user, "给我一个听力教学视频")["lesson"]["lesson"] == "english-listening"
    assert ask(user, "给我一个日语口语教学视频")["lesson"] is None
    with SessionLocal() as db:
        for r in db.scalars(select(m.Content).where(m.Content.key.like("lesson-%"))):
            r.state = "offline"
        db.commit()
    assert not api(user, "/goals/1/brief")["next"]["lesson"]
    assert ask(user, "给我一个教学视频")["lesson"] is None


def test_fitness_matches_live_next_and_specific_tutorial(user):
    create(user)
    b = api(user, "/goals/1/brief")
    reply = ask(user, "给我一个教学视频")
    assert reply["exercise_id"] == b["next"]["exercise_id"] and reply["lesson"] is None
    tid = b["next"]["task_id"]
    api(user, f"/tasks/{tid}/sets", log(b, value=180))
    assert ask(user, "今天的动作讲解和视频")["exercise_id"] == "arm-circles"
    assert ask(user, "讲解一下徒手深蹲")["exercise_id"] == "bodyweight-squat"
    assert ask(user, "今天肩膀疼，能给我视频跟练吗")["exercise_id"] is None


def test_old_tasks_and_subject_boundaries():
    with SessionLocal() as db:
        courses = lessons.published_courses(db)
    course = lessons.task_lesson(
        courses,
        {"title": "3个月学习英语"},
        "掌握字母发音基础",
        "跟读26个字母",
        {"title": "建立拼读基础"},
        [],
    )
    assert course["lesson"] == "english-letters"
    assert lessons.task_lesson(courses, {"title": "学日语"}, "口语练习", "日常问候", None, []) is None
    assert lessons.task_lesson(courses, {"title": "练习摄影"}, "人像构图", "自拍", None, []) is None
    assert (
        lessons.task_lesson(courses, {"title": "Python入门"}, "变量", "编写代码", None, [])["lesson"]
        == "python-start"
    )
    assert (
        lessons.task_lesson(courses, {"title": "英语"}, "加强听力", "听写三个数字", None, [])["lesson"]
        == "english-listening"
    )


def test_published_asset_ids_and_automatic_binding():
    root = Path(__file__).resolve().parents[2] / "frontend/app/public/lessons"
    for k, mv in lessons.MOVES.items():
        assert lessons.clip_for(k, mv["title"], mv["payload"]) == k
        assert lessons.clip_for(k, mv["title"] + "变式", mv["payload"]) == ""
        assert lessons.clip_for(k, mv["title"], mv["payload"] | {"clip": "none"}) == ""
    if root.parent.is_dir():
        assert {f.stem for f in root.glob("*.mp4")} == set(lessons.LESSONS) | set(lessons.MOVES)
