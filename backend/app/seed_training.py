"""Add a single partial workout to the opt-in Mock demo, leaving existing records untouched."""

from sqlalchemy import select
from app import models as m, schemas as s
from app.core.config import settings
from app.core.db import SessionLocal
from app.repository import Store
from app.services import jobs, training


def seed_training() -> None:
    if settings.llm_provider != "mock":
        raise SystemExit("仅用于 Mock 演示")
    settings.dispatch = "inline"
    with SessionLocal() as db:
        user = db.scalar(select(m.User).where(m.User.email == "demo@day100.example.org", m.User.demo))
        if not user:
            raise SystemExit("请先初始化演示账号")
        store = Store(db, user.id)
        title = "百日居家力量训练 · 体验计划"
        if db.scalar(store.query(m.Goal, m.Goal.title == title)):
            print("体验计划已存在，保留训练记录。")
            return
        run = jobs.create_goal(
            store,
            s.GoalIn(
                title=title,
                direction="健身训练",
                level="初次开始居家训练",
                description="体验逐组记录，学习动作要点和按体感复盘",
                outcome="形成每周三次的练习习惯",
                minutes=25,
                start=store.today(),
            ),
        )
        if run["status"] != "WAITING_CONFIRMATION" or run["output"].get("type") != "approve":
            raise RuntimeError("演示计划未生成")
        result = jobs.transition(store, run["id"], "resume", s.Decision())
        if result["status"] != "SUCCESS":
            raise RuntimeError(result["error"])
        gid = run["goal_id"]
        b = training.brief(store, gid, store.today())
        for i, effort in enumerate(["轻松", "轻松", "适中"]):
            r = b["next"]
            if not r or not r.get("exercise_id"):
                break
            b = training.record(
                store,
                r["task_id"],
                s.LogSet(
                    exercise_id=r["exercise_id"],
                    number=r["done"] + 1,
                    value=r["target"],
                    effort=effort,
                    nonce=f"demo-training-{gid}-{i}",
                    revision=r["revision"],
                ),
            )
        print("体验计划已建立，含示例训练组。")


if __name__ == "__main__":
    seed_training()
