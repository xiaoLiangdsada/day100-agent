from datetime import date, timedelta
import re
from typing import TypedDict
from fastapi import HTTPException
from langgraph.types import interrupt
from pydantic import ValidationError
from sqlalchemy import select
from app import models as m, schemas as s
from app.agents import tools, memory
from app import lessons
from app.core.config import settings as cfg
from app.core.db import SessionLocal
from app.llm import gateway, mock
from app.repository import Store, public
from app.services import plans
from app.fitness import program
from app.services.progress import statistics, between


class State(TypedDict, total=False):
    rid: int
    kind: str
    asof: str
    params: dict
    profile: dict
    goal: dict
    analysis: dict
    answer: str
    road: dict
    practices: list
    base: int
    window: dict
    tasks: list
    verdict: dict
    fixes: int
    approved: bool
    stats: dict
    memory: list
    history: list
    report: dict
    revision: dict
    target: int | None
    diff: dict
    result: dict
    previous: dict
    intent: dict
    digest: list
    has_goal: bool
    missing: bool
    context: dict
    invalid: str
    resources: list
    simulated: bool


def access(db, state: State) -> tuple[Store, m.Run]:
    run = db.get(m.Run, state["rid"])
    return Store(db, run.user_id), run


def load_user(x: State) -> dict:
    rid = x["rid"]
    goal = tools.invoke(rid, "get_active_goal")
    with SessionLocal() as db:
        simulated = db.get(m.Run, rid).mode == "mock"
    result = {"profile": tools.invoke(rid, "get_user_profile"), "goal": goal, "simulated": simulated}
    if x["kind"] in ("plan", "daily", "review"):
        resources = tools.invoke(rid, "get_goal_direction", query=goal["direction"], k=1)
        if goal.get("training"):
            resources += tools.invoke(
                rid, "search_training_templates", query=goal["training"]["focus"], k=2
            )
        if not x["params"].get("quick_plan"):
            resources += tools.invoke(rid, "search_tutorial_articles", query=goal["title"], k=2)
        result["resources"] = resources
        if x["kind"] == "plan":
            result["memory"] = tools.invoke(rid, "search_user_memory", query=goal["title"], k=3)
    return result


def analyze(x: State) -> dict:
    if x["params"].get("quick_plan"):
        goal = x["goal"]
        info = (
            program.analysis(goal, "")
            if goal.get("training")
            else dict(
                summary=goal["title"],
                ability=goal["level"],
                outcome=goal["outcome"],
                gap="用首日任务检验起点，再根据实际完成情况调整。",
                difficulty=f"每天最多 {goal['minutes']} 分钟",
                risks=goal["difficulties"] or "暂未填写困难",
                success=goal["outcome"],
                questions=[],
            )
        )
        return {"analysis": gateway.checked(s.Analysis, gateway.encode(info), {}, "Analysis"), "base": 0}
    info = gateway.generate(
        x["rid"],
        "Analysis",
        {
            "goal": x["goal"],
            "profile": x["profile"],
            "supplement": x.get("answer", ""),
            "references": x.get("resources", []),
            "memory": x.get("memory", []),
        },
        s.Analysis,
        lambda: mock.analysis(x["goal"], x.get("answer", "")),
    )
    # Require only the missing essentials on legacy drafts. The current wizard
    # collects both up front, so optional details never trigger repeated gates.
    goal = x["goal"]
    missing = []
    if not x.get("answer"):
        if not goal["level"].strip():
            missing.append("你现在的起点是什么？零基础也可以。")
        if not goal["outcome"].strip():
            missing.append("到第 100 天，你希望能做到什么？")
    info["questions"] = missing
    if goal["level"].strip():
        info["ability"] = goal["level"].strip()
    if goal["outcome"].strip():
        info["outcome"] = goal["outcome"].strip()
    return {"analysis": info, "base": 0}


def clarify(x: State) -> dict:
    decision = interrupt(
        {"type": "clarify", "analysis": x["analysis"], "questions": x["analysis"]["questions"]}
    )
    return {"answer": x.get("answer", "") + "\n补充：" + decision["answer"]}


def plan_window(x: State) -> dict:
    with SessionLocal() as db:
        store, run = access(db, x)
        return plans.window(
            store, store.goal(run.goal_id), x["kind"], date.fromisoformat(x["asof"]), x.get("target")
        )


def initial_plan(x: State) -> dict:
    w = plan_window(x)
    times = [] if x["goal"].get("training") else [v for _, v in sorted(w["limits"].items()) if v]
    # Only generate the creative parts. IDs, dates, doses and the actual time limits
    # always come from this user's records when materialising the approval draft.
    context = {k: x.get(k) for k in ("goal", "profile", "memory", "verdict")}
    context["first_week"] = times
    if times:
        with SessionLocal() as db:
            courses = lessons.published_courses(db)
        track = lessons.subject(x["goal"]["title"] + " " + x["goal"]["outcome"])
        context["available_topics"] = [
            v["title"] for v in courses if lessons.LESSONS[v["lesson"]]["category"] == track
        ]
    shape = s.FirstWeek if times else s.Outline
    result = gateway.generate(x["rid"], "Planning", context, shape, lambda: {})
    outline = shape.model_validate(result)
    if len(result.get("days", [])) != len(times):
        return {"invalid": "每日练习数量应与可用天数一致", "road": {}}
    return {
        "road": outline.roadmap().model_dump(),
        "window": w,
        "practices": result.get("days", []),
        "invalid": "",
    }


def planning(x: State) -> dict:
    try:
        if x["params"].get("quick_plan"):
            return initial_plan(x)
        road = gateway.generate(
            x["rid"],
            "Planning",
            {
                k: x.get(k)
                for k in ("analysis", "profile", "goal", "verdict", "answer", "resources", "memory")
            },
            s.Roadmap,
            lambda: mock.roadmap(x["goal"]),
        )
        return {"road": road, "invalid": ""}
    except ValidationError:
        return {"invalid": "阶段必须连续覆盖 100 天，且需列出 15 项周目标", "road": {}}


def load_plan(x: State) -> dict:
    plan = tools.invoke(x["rid"], "get_current_plan")
    road = {
        "phases": [{k: p[k] for k in s.Stage.model_fields} for p in plan["phases"]],
        "weeks": plan["weeks"],
    }
    return {"road": road, "base": plan["number"], "target": plan.get("target")}


def load_recent(x: State) -> dict:
    return {"stats": tools.invoke(x["rid"], "get_recent_task_progress", day=x["asof"])}


def attach_sources(x: State, tasks: list[dict]) -> list[dict]:
    # Persist evidence from the scoped lookups. Model output may never supply these IDs.
    common = {
        r["id"]: r
        for r in x.get("resources", [])
        if r["kind"] == "direction" or (r["kind"] == "article" and not r["key"].startswith("lesson-"))
    }
    keys = {
        key
        for t in tasks
        for p in t.get("workout", [])
        for key in (p["exercise_id"], p.get("routine_key"))
        if key
    }
    with SessionLocal() as db:
        courses = lessons.published_courses(db) if not x["goal"].get("training") else []
        e = m.Event
        origins = db.scalars(
            select(e.detail).where(e.run_id == x["rid"], e.node.like("Tool.%")).order_by(e.id)
        )
        seen = {
            (r["id"], r["revision"])
            for event in origins
            if event.get("origin") == "model"
            for r in event.get("sources", [])
            if r["kind"] in ("direction", "article")
        }
        c = m.Content
        records = db.scalars(
            select(c)
            .where(c.state == "published", (c.id.in_([i for i, _ in seen]) | c.key.in_(keys)))
            .order_by(c.id)
        )
        workout = {}
        for row in records:
            ref = dict(
                id=row.id,
                key=row.key,
                kind=row.kind,
                title=row.title,
                revision=row.revision,
                summary=memory.passage(row)[:205],
            )
            if row.key in keys:
                workout[row.key] = ref
            elif (row.id, row.revision) in seen and not row.payload.get("lesson"):
                common.setdefault(row.id, ref)
    for task in tasks:
        chosen = {}
        for p in task.get("workout", []):
            for key in (p["exercise_id"], p.get("routine_key")):
                if key in workout:
                    chosen[key] = workout[key]
        if courses:
            index = (
                date.fromisoformat(str(task["day"])) - date.fromisoformat(x["goal"]["start"])
            ).days + 1
            phase = next((p for p in x["road"]["phases"] if p["first"] <= index <= p["last"]), None)
            unit = lessons.task_lesson(courses, x["goal"], task["title"], task["steps"][0], phase, [])
            if unit:
                chosen[unit["key"]] = {k: v for k, v in unit.items() if k != "lesson"} | {
                    "kind": "article"
                }
        task["sources"] = (list(chosen.values()) + list(common.values()))[:16]
    return tasks


def task_generation(x: State) -> dict:
    if x.get("invalid"):
        return {"tasks": []}
    w = x["window"] if x["params"].get("quick_plan") else plan_window(x)
    if x["goal"].get("training"):
        history = tools.invoke(x["rid"], "get_training_history", day=x["asof"])
        light = history["hard"] >= 2 or bool(
            re.search("降低强度|减少训练量|轻量|减量|太累|太难", x["params"].get("message", ""))
        )
        with SessionLocal() as db:
            tasks = program.tasks(x["goal"], w["limits"], light, db=db)
        return {"window": w, "tasks": attach_sources(x, tasks), "invalid": ""}
    if x["params"].get("quick_plan"):
        dates = [(d, v) for d, v in sorted(w["limits"].items()) if v]
        tasks = [
            s.Item(
                day=d,
                minutes=limit,
                title=p["title"],
                description=x["road"]["weeks"][0],
                steps=[p["drill"], p["check"]],
                criteria=p["check"],
                kind="练习",
                priority="高",
            ).model_dump(mode="json")
            for (d, limit), p in zip(dates, x["practices"], strict=True)
        ]
        return {"window": w, "tasks": attach_sources(x, tasks), "invalid": ""}
    context = {
        k: x.get(k)
        for k in (
            "goal",
            "road",
            "analysis",
            "revision",
            "stats",
            "verdict",
            "profile",
            "resources",
            "memory",
        )
    }
    try:
        tasks = (
            gateway.generate(
                x["rid"],
                "Tasks",
                context | {"limits": w["limits"]},
                s.Batch,
                lambda: mock.tasks(x["goal"], x["road"], w["limits"], x.get("revision")),
            )["tasks"]
            if any(w["limits"].values())
            else []
        )
        if any(t.get("workout") or t.get("sources") for t in tasks):
            return {"window": w, "tasks": [], "invalid": "普通目标不能包含训练组"}
        return {"window": w, "tasks": attach_sources(x, tasks), "invalid": ""}
    except ValidationError:
        return {"window": w, "tasks": [], "invalid": "每日行动格式错误"}


def validate_tasks(x: State) -> dict:
    if x.get("invalid"):
        raise gateway.ModelError(x["invalid"])
    plans.validate(x["tasks"], x["window"]["limits"])
    return {}


def evaluate(x: State) -> dict:
    try:
        validate_tasks(x)
        if x["params"].get("quick_plan"):
            # The model's roadmap has already gone through Roadmap's validators.
            s.Roadmap.model_validate(x["road"])
            return {
                "verdict": {
                    "passed": True,
                    "blocked": False,
                    "reason": "已校验百日阶段、周目标、行动日期和时间预算。",
                },
                "fixes": x.get("fixes", 0),
            }
        verdict = gateway.generate(
            x["rid"],
            "Evaluation",
            {k: x[k] for k in ("goal", "road", "tasks", "analysis")},
            s.Verdict,
            lambda: {"passed": True, "reason": "阶段覆盖 100 天，首周行动符合可用时间与验收规则。"},
        )
        hard = False
    except (ValueError, gateway.ModelError) as exc:
        if isinstance(exc, gateway.ModelError) and not x.get("invalid"):
            raise
        verdict = {
            "passed": False,
            "reason": x.get("invalid") or "请核对任务日期、数量、验收标准与时间上限",
        }
        hard = True
    return {
        "verdict": verdict | {"blocked": hard},
        "fixes": x.get("fixes", 0) + int(not verdict["passed"]),
    }


def approve(x: State) -> dict:
    proposal = {
        k: x[k]
        for k in ("base", "analysis", "verdict", "road", "tasks", "report", "revision", "diff", "window")
        if k in x
    }
    decision = interrupt({"type": "approve", **proposal})
    if decision["version"] != x["base"]:
        raise HTTPException(409, "版本已变化")
    if not decision["accept"]:
        with SessionLocal() as db:
            store, run = access(db, x)
            if run.kind == "review":
                store.one(m.Adjustment, m.Adjustment.run_id == run.id).status = "rejected"
            else:
                store.goal(run.goal_id).status = "rejected"
            db.commit()
        return {"approved": False, "result": {"rejected": True}}
    if x.get("verdict", {}).get("blocked"):
        raise gateway.ModelError("强制校验未通过，请重新生成")
    return {"approved": True}


def persist(x: State) -> dict:
    with SessionLocal() as db:
        store, run = access(db, x)
        locked = store.one(m.Run, m.Run.id == run.id, lock=True)
        if locked.status != "RUNNING":
            raise HTTPException(409, "流程已取消")
        return {"result": plans.persist(store, run, x)}


def load_stats(x: State) -> dict:
    rid = x["rid"]
    previous = date.fromisoformat(x["asof"]) - timedelta(7)
    return {
        "stats": tools.invoke(rid, "get_weekly_statistics", day=x["asof"]),
        "previous": tools.invoke(rid, "get_weekly_statistics", day=previous),
        "history": tools.invoke(rid, "get_review_history"),
        "context": {"milestones": tools.invoke(rid, "get_milestone_progress")},
    }


def retrieve(x: State) -> dict:
    return {"memory": tools.invoke(x["rid"], "search_user_memory", query=x["goal"]["title"])}


def review(x: State) -> dict:
    stats = x["stats"]
    with SessionLocal() as db:
        store, run = access(db, x)
        date_of_review = date.fromisoformat(x["asof"])
        remainder = plans.capacity(
            store,
            store.goal(run.goal_id),
            date_of_review + timedelta(1),
            date.fromisoformat(x["goal"]["start"]) + timedelta(99),
        )
    x["context"]["remaining_minutes"] = sum(remainder.values())
    if x["goal"].get("training"):
        stats["training"] = tools.invoke(x["rid"], "get_training_history", day=x["asof"])
    report = gateway.generate(
        x["rid"],
        "Review",
        {
            k: x[k]
            for k in (
                "stats",
                "previous",
                "history",
                "memory",
                "context",
                "goal",
                "params",
                "profile",
                "resources",
            )
        },
        s.Report,
        lambda: mock.report(stats),
    )
    reasons = []
    if summary := stats.get("training"):
        if summary["hard"] >= 2:
            reasons.append("近七天多组体感吃力，先减少主练组数")
        report["achievements"] = (
            f"完成 {summary['sessions']}/{summary['planned']} 次训练，实记 {summary['sets']} 组，吃力 {summary['hard']} 组。"
            + report["achievements"][:1000]
        )
        if x.get("simulated", True):
            report.update(
                focus="保持动作稳定，按体感记录每组",
                growth="对比同一动作的实际完成量和主观体感。",
                suggestion="保留热身与恢复，吃力时减少练习量。",
            )
    if stats["planned"] and stats["rate"] < cfg.completion_threshold * 100:
        reasons.append("七日任务完成率低于阈值")
    if stats["minutes"] and stats["actual"] < cfg.effort_threshold * stats["minutes"]:
        reasons.append("实际投入低于预计")
    if stats["streak_missed"] >= cfg.inactive_days:
        reasons.append("连续多日未完成全部任务")
    if x["params"].get("availability_only"):
        reasons.append("可用时间发生变化")
    elif x["params"].get("message") or x["params"].get("minutes") is not None:
        reasons.append("用户要求修改后续安排")
    if (
        not x["params"].get("availability_only")
        and stats["available"] is not None
        and stats["available"] != x["goal"]["minutes"]
    ):
        reasons.append("明日可投入时间变化")
    if any(p["reached"] and p["last"] > stats["day"] for p in stats["stages"]):
        reasons.append("提前达成里程碑")
    report["adjust"] = bool(report["adjust"] or reasons) and stats["day"] < 100
    report["reasons"] = reasons
    with SessionLocal() as db:
        store, run = access(db, x)
        if not db.scalar(store.query(m.Review, m.Review.run_id == run.id)):
            store.add(
                m.Review,
                goal_id=run.goal_id,
                run_id=run.id,
                end=date.fromisoformat(x["asof"]),
                stats=stats,
                report=report,
            )
            db.commit()
    return {"report": report, "context": x["context"], "result": {"report": report}}


def adjustment(x: State) -> dict:
    stats = x["stats"]
    average = round(stats["actual"] / max(len(stats["series"]), 1))
    suggested = average if average > 0 else x["goal"]["minutes"]
    override = x["params"].get("minutes")
    strategy = "优先保留核心成果，缩小单次练习范围，按原标准验收。"
    if x["goal"].get("training"):
        strategy = "保留恢复日和热身，按可用时间安排主练，近七天有两组或以上吃力时切换轻量练习。"
        suggested = x["goal"]["minutes"]
    revision = gateway.generate(
        x["rid"],
        "Adjustment",
        {k: x[k] for k in ("stats", "report", "params", "goal", "road", "memory", "context")},
        s.Revision,
        lambda: dict(
            reason="、".join(x["report"]["reasons"]) or x["report"]["suggestion"],
            strategy=strategy,
            minutes=min(720, max(5, suggested)),
        ),
    )
    target = override if override is not None else revision["minutes"]
    if x["params"].get("availability_only"):
        target = x.get("target")
    return {"revision": revision, "target": target}


def proposal(x: State) -> dict:
    diff = plans.difference(x["window"]["before"], x["tasks"])
    diff["reason"] = x["revision"]["reason"]
    diff["strategy"] = x["revision"]["strategy"]
    with SessionLocal() as db:
        store, run = access(db, x)
        previous = db.scalar(store.query(m.Adjustment, m.Adjustment.run_id == run.id))
        if previous and previous.status == "regenerating":
            previous.diff, previous.base, previous.status = diff, x["base"], "pending"
            db.commit()
        if not previous:
            store.add(m.Adjustment, run_id=run.id, goal_id=run.goal_id, base=x["base"], diff=diff)
            db.commit()
    return {"diff": diff}


def feedback(x: State) -> dict:
    tasks = tools.invoke(x["rid"], "get_daily_tasks", day=x["asof"])
    with SessionLocal() as db:
        store, run = access(db, x)
        entry = public(store.one(m.Checkin, m.Checkin.id == run.context["entry"]))
    today = tools.invoke(x["rid"], "get_day_brief", day=x["asof"]) if x["goal"].get("training") else None
    result = gateway.generate(
        x["rid"],
        "Feedback",
        {"tasks": tasks, "entry": entry, "brief": today},
        s.Feedback,
        lambda: mock.feedback(tasks, entry),
    )
    if today and x.get("simulated", True):
        result["achievements"] = (
            f"今天实记 {today['sets']}/{today['total_sets']} 组。"
            if today["total_sets"]
            else "今天没有力量组。"
        ) + result["achievements"][:900]
        result["suggestion"] = "按计划保留恢复时间，无需补量。" + (
            "下次可减少组数，必要时提前结束。"
            if today["effort"] == "吃力"
            else "下次先热身，保持动作平稳。"
        )
    with SessionLocal() as db:
        store, run = access(db, x)
        store.one(m.Checkin, m.Checkin.id == run.context["entry"]).feedback = result
        for task in between(
            store, run.goal_id, date.fromisoformat(x["asof"]), date.fromisoformat(x["asof"])
        ):
            task.feedback = result["achievements" if task.status == "COMPLETED" else "suggestion"]
        db.commit()
    return {"result": result}


def extract(x: State) -> dict:
    source = x["params"]["source"]
    data = x["params"]["data"]

    def mock_facts() -> dict:
        fields = ("achievement", "difficulty", "growth", "focus", "preference", "ability")
        facts = [str(data[k])[:500] for k in fields if data.get(k)]
        if "actual" in data:
            facts.append(
                f"{data.get('day') or data.get('period_end')} {'当日' if 'day' in data else '近七日'}实际投入 {data['actual']} 分钟"
            )
        return {"facts": facts[:5]}

    facts = gateway.generate(x["rid"], "Extract", data, s.Extract, mock_facts)
    with SessionLocal() as db:
        store, run = access(db, x)
        for fact in facts["facts"]:
            memory.save(
                store,
                fact,
                source,
                rid=x["rid"],
                category={"plan": "goal", "review": "decision", "checkin": "achievement"}.get(
                    source.split()[0], "fact"
                ),
            )
        db.commit()
    return {"result": {"saved": len(facts["facts"])}}


def summary(x: State) -> dict:
    with SessionLocal() as db:
        store, run = access(db, x)
        stats = statistics(store, run.goal_id)
    result = gateway.generate(
        x["rid"],
        "Summary",
        {"stats": stats, "goal": x["goal"]},
        s.Summary,
        lambda: dict(
            result=f"累计完成 {stats['done']} 项，打卡 {stats['checked']} 天。",
            evidence="、".join(stats["achievements"])[:950] or "暂无已完成记录",
            next_step="对照验收标准，整理成果和下一阶段的改进重点。",
        ),
    )
    with SessionLocal() as db:
        store, run = access(db, x)
        goal = store.goal(run.goal_id)
        goal.summary = result
        if (store.today() - goal.start).days >= 100:
            goal.status = "completed"
        db.commit()
    return {"result": result}
