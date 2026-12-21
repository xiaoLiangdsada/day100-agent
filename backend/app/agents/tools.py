from concurrent.futures import ThreadPoolExecutor
from datetime import date
from time import monotonic
from typing import Literal
from langchain.tools import tool
from pydantic import Field
from sqlalchemy import select, func, text
from app import models as m
from app.core.db import SessionLocal, postgres
from app.repository import Store, public
from app.services import training
from app.services.progress import between, statistics, roadmap
from app.services.events import emit
from app.agents.memory import search, lookup
from app.schemas import Strict

Name = Literal[
    "get_user_progress",
    "get_goal_direction",
    "search_exercises",
    "get_exercise_detail",
    "search_training_templates",
    "get_training_template",
    "search_tutorial_articles",
    "get_tutorial_detail",
    "get_user_profile",
    "get_active_goal",
    "get_current_plan",
    "get_day_brief",
    "get_conversation",
    "get_training_history",
    "get_last_session",
    "get_daily_tasks",
    "get_recent_task_progress",
    "get_weekly_statistics",
    "get_milestone_progress",
    "get_review_history",
    "search_user_memory",
]
CMS = {
    "get_goal_direction": "direction",
    "search_exercises": "exercise",
    "get_exercise_detail": "exercise",
    "search_training_templates": "routine",
    "get_training_template": "routine",
    "search_tutorial_articles": "article",
    "get_tutorial_detail": "article",
}
DESCRIPTIONS = {
    "get_user_progress": "读取截至当前日的用户目标执行统计",
    "get_goal_direction": "按目标方向名称查询已经发布的目标说明和示例。query 填目标方向名称",
    "search_exercises": "按关键词查找在架动作和版本",
    "get_exercise_detail": "按数字 id 读取在架动作步骤和注意事项",
    "search_training_templates": "按关键词搜索已发布训练模板",
    "get_training_template": "按数字 id 查询已发布模板",
    "search_tutorial_articles": "按关键词查找已发布的教程和常见问题",
    "get_tutorial_detail": "按数字 id 查询上架教程正文",
    "get_user_profile": "读取已登录用户的可用时间、时区与偏好",
    "get_active_goal": "读取本流程所绑定的目标及能力背景",
    "get_current_plan": "读取当前生效的阶段与周目标",
    "get_day_brief": "核对当日任务、实际训练组数、打卡与下一行动",
    "get_conversation": "读取当前目标最近的对话",
    "get_last_session": "查询指定日期前有实际组记录的最近一次训练",
    "get_training_history": "统计实际训练与体感",
    "get_daily_tasks": "按本地日期读取当日行动与验收标准",
    "get_recent_task_progress": "读取截至指定日期的最近执行情况",
    "get_weekly_statistics": "读取七天的真实完成率和时间偏差",
    "get_milestone_progress": "查询当前版本各阶段及里程碑进度",
    "get_review_history": "按时间倒序查询最近的复盘摘要",
    "search_user_memory": "按语义查询与当前目标相关的用户记忆",
}
pool = ThreadPoolExecutor(max_workers=6)


class Arguments(Strict):
    id: int | None = Field(None, gt=0, le=2147483647)
    revision: int | None = Field(None, gt=0, le=2147483647)
    day: date | None = None
    days: int = Field(default=7, ge=1, le=100)
    query: str = Field(default="", max_length=250)
    k: int = Field(default=4, ge=1, le=10)


class Result(Strict):
    name: Name
    data: dict | list[dict]


def read(name: Name, uid: int, gid: int, args: Arguments, rid: int) -> dict | list:
    with SessionLocal() as db:
        if postgres:
            db.execute(text("SET LOCAL statement_timeout = 7000"))
        s = Store(db, uid)
        if name == "get_user_profile" and gid is None:
            return {k: getattr(s.profile, k) for k in ("preference", "minutes", "weekend", "timezone")}
        if name == "search_user_memory" and gid is None:
            return search(s, args.query, args.k) if args.query else []
        if name == "get_conversation":
            from app.services.dialogues import context

            return context(s, s.one(m.Run, m.Run.id == rid))[0][-args.k :]
        if name == "search_tutorial_articles" and gid is None:
            return lookup(db, "article", args.query, args.k, semantic=db.get(m.Run, rid).mode != "mock")
        goal = s.goal(gid)
        day = args.day or s.today()
        if name in CMS:
            if (
                not goal.training
                and CMS[name] in ("exercise", "routine")
                and db.get(m.Run, rid).kind == "assistant"
            ):
                return []
            if (
                name in ("get_exercise_detail", "get_training_template", "get_tutorial_detail")
                and not args.id
            ):
                raise ValueError("缺少内容编号")
            records = lookup(
                db,
                CMS[name],
                args.query or (goal.direction if name == "get_goal_direction" else ""),
                args.k,
                args.id,
                args.revision,
                db.get(m.Run, rid).mode != "mock",
            )
            if CMS[name] == "direction":
                return [r for r in records if r["title"] == goal.direction]
            if CMS[name] == "article":
                from app.lessons import LESSONS, subject

                track = subject(goal.title + " " + goal.outcome)
                return [
                    r
                    for r in records
                    if (
                        (goal.training or r["key"] not in ("article-0", "article-1"))
                        and (
                            not r["key"].startswith("lesson-")
                            or (
                                not goal.training
                                and LESSONS.get(r["key"][7:], {}).get("category") == track
                            )
                        )
                    )
                ]
            if CMS[name] == "routine" and records:
                from app import content_repository as repo

                available = repo.catalog(db)
                return [
                    r for r in records if not repo.issues(db.get(m.Content, r["id"]).payload, available)
                ]
            return records
        match name:
            case "get_user_profile":
                # Capability is goal-specific. Do not treat legacy profile defaults as evidence.
                return {
                    k: getattr(s.profile, k) for k in ("preference", "minutes", "weekend", "timezone")
                } | {"direction": goal.direction, "level": goal.level}
            case "get_active_goal":
                return public(goal)
            case "get_current_plan":
                value = roadmap(s, gid)
                return {k: value[k] for k in ("phases", "weeks", "number")} | {
                    "target": value["document"].get("target")
                }
            case "get_day_brief":
                return training.brief(s, gid, day)
            case "get_last_session":
                return training.last_session(s, gid, day, args.query)
            case "get_training_history":
                return training.overview(s, gid, day, args.days)
            case "get_daily_tasks":
                return [public(t) for t in between(s, gid, day, day)]
            case "get_recent_task_progress" | "get_user_progress":
                return statistics(s, gid, day, args.days)
            case "get_weekly_statistics":
                return statistics(s, gid, day, 7)
            case "get_milestone_progress":
                return statistics(s, gid, day)["stages"]
            case "get_review_history":
                return [r["report"] for r in s.rows(m.Review, m.Review.goal_id == gid, limit=args.k)]
            case "search_user_memory":
                return search(s, args.query or goal.title, args.k)
        raise ValueError("工具未注册")


def invoke(rid: int, name: Name, *, origin: str = "graph", parent: str = "", **kwargs) -> dict | list:
    if name not in DESCRIPTIONS:
        raise ValueError("工具未注册")
    args = Arguments.model_validate(kwargs)
    detail = {"origin": origin, "parent": parent, "phase": "tool"}
    start = monotonic()
    with SessionLocal() as db:
        run = db.get(m.Run, rid)
        uid, gid = run.user_id, run.goal_id
        if db.scalar(
            select(func.count())
            .select_from(m.Event)
            .where(m.Event.run_id == rid, m.Event.node.like("Tool.%"))
        ) >= run.runtime.get("policy", {}).get("max_tools", 36):
            raise ValueError("工具调用超限")

    @tool(name, description=DESCRIPTIONS[name], args_schema=Arguments)
    def bound(**params) -> dict:
        result = read(name, uid, gid, Arguments.model_validate(params), rid)
        return Result(name=name, data=result).model_dump()

    try:
        result = pool.submit(bound.invoke, args.model_dump()).result(timeout=10)
    except Exception:
        emit(
            rid,
            "Tool." + name,
            "查询失败",
            int((monotonic() - start) * 1000),
            detail | {"outcome": "failed"},
        )
        raise
    data = result["data"]
    detail.update(outcome="success", count=len(data) if isinstance(data, list) else 1)
    if name in CMS:
        detail["sources"] = [{k: r[k] for k in ("kind", "id", "revision")} for r in data]
    if name == "search_user_memory":
        detail["memory_ids"] = [r["id"] for r in data]
    emit(rid, "Tool." + name, DESCRIPTIONS[name], int((monotonic() - start) * 1000), detail)
    return data


def definition(name: Name) -> dict:
    if name in ("get_exercise_detail", "get_training_template", "get_tutorial_detail"):
        props = {"id": {"type": "integer", "minimum": 1}}
    elif name in CMS or name == "search_user_memory":
        props = {"query": {"type": "string", "maxLength": 200}}
    else:
        props = {}
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": DESCRIPTIONS[name],
            "parameters": {
                "type": "object",
                "properties": props,
                "additionalProperties": False,
                "required": list(props),
            },
        },
    }


def model_invoke(rid: int, parent: str, allowed: list[str], name: str, raw: dict) -> dict | list:
    if (
        name not in allowed
        or not isinstance(raw, dict)
        or set(raw) != set(definition(name)["function"]["parameters"]["properties"])
    ):
        raise ValueError("工具名或参数不在授权范围")
    args = Arguments.model_validate(raw, strict=True)
    return invoke(rid, name, origin="model", parent=parent, k=3, **args.model_dump(exclude_unset=True))
