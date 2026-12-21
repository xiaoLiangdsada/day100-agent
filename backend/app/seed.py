"""Create an opt-in demonstration account via domain operations."""

from datetime import timedelta
import os
from sqlalchemy import select
from app.core.config import settings as cfg
from app.core.db import SessionLocal
from app.core.security import hasher
from app.repository import Store
from app import models as m, schemas as s
from app.services import jobs, plans
from app.services.progress import between


def seed() -> None:
    password = os.environ.get("DEMO_PASSWORD", "")
    if len(password) < 10 or cfg.llm_provider != "mock":
        raise SystemExit("需设置至少十位的 DEMO_PASSWORD 并使用 mock 模式")
    cfg.dispatch = "inline"
    with SessionLocal() as db:
        email = "demo@day100.example.org"
        if db.scalar(select(m.User).where(m.User.email == email)):
            print("演示账号已存在，未覆盖。")
            return
        user = m.User(email=email, password_hash=hasher.hash(password), demo=True)
        db.add(user)
        db.flush()
        store = Store(db, user.id)
        store.add(
            m.Profile,
            name="林一",
            minutes=90,
            weekend=90,
            level="三年 Java 后端经验",
            direction="编程开发",
        )
        today = store.today()
        start = today - timedelta(7)
        run = jobs.create_goal(
            store,
            s.GoalIn(
                title="100 天内从 Java 后端开发转型为 AI 应用开发工程师",
                description="从 Spring Boot 转向 Python 和 Agent 工程",
                outcome="可部署的智能体作品",
                direction="编程开发",
                level="三年 Java 后端经验",
                minutes=90,
                start=start,
            ),
        )
        if run["status"] != "WAITING_CONFIRMATION":
            raise RuntimeError(run["error"])
        gid = run["goal_id"]
        result = jobs.transition(store, run["id"], "resume", s.Decision())
        if result["status"] != "SUCCESS":
            raise RuntimeError(result["error"])
        for i, minutes in enumerate([65, 45, 80, 55, 0, 70, 60]):
            day = start + timedelta(i)
            tasks = between(store, gid, day, day)
            if minutes:
                plans.edit(
                    store,
                    tasks[0].id,
                    s.EditTask(
                        status="COMPLETED", actual=minutes - 10, revision=0, note="已完成练习与验证"
                    ),
                )
                if i in (0, 2, 5):
                    plans.edit(store, tasks[1].id, s.EditTask(status="COMPLETED", actual=10, revision=0))
                entry = plans.checkin(
                    store,
                    gid,
                    s.Diary(
                        day=day,
                        completed=tasks[0].title,
                        actual=minutes,
                        score=4,
                        difficulty="工作时间不固定，练习容易中断",
                        achievement="保留了" + tasks[0].title + "的项目记录",
                        tomorrow="优先实践",
                        available=90,
                    ),
                )
                entry.feedback = {
                    "achievements": entry.achievement,
                    "unfinished": "复查练习笔记",
                    "problem": entry.difficulty,
                    "suggestion": "先留出一段不被打断的时间完成核心练习，再整理笔记。",
                }
                db.commit()
        jobs.submit(store, gid, "daily", key=f"daily:{gid}:{today}")
        review = jobs.submit(store, gid, "review", {"message": "工作日时间不足", "minutes": 60})
        if review["status"] != "WAITING_CONFIRMATION":
            raise RuntimeError(review["error"])
        result = jobs.transition(store, review["id"], "resume", s.Decision(version=1))
        if result["status"] != "SUCCESS":
            raise RuntimeError(result["error"])
        store.add(
            m.Notice, dedup="demo", message="演示计划已调整为第 2 版，明天起每日练习上限为 60 分钟。"
        )
        db.commit()
        print("演示数据已初始化", email)


if __name__ == "__main__":
    seed()
