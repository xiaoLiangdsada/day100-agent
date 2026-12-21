"""Route first. Only an authorized plan branch can fetch an execution record."""

import re
from sqlalchemy.exc import SQLAlchemyError
from fastapi import HTTPException
from app import schemas as s, models as m
from app.core.db import SessionLocal
from app.agents import coach, tools
from app.services import dialogues
from app.services.events import emit, Stopped
from app.llm import gateway, policy
from app.repository import Store

BUSINESS = {"progress", "week", "plan", "history", "adjust", "review"}
LEARN = {"tutorial", "fitness", "video", "study"}


def load(x: dict) -> dict:
    with SessionLocal() as db:
        run = db.get(m.Run, x["rid"])
        history, summary = dialogues.context(Store(db, run.user_id), run)
        return dict(
            history=history,
            digest=summary,
            simulated=run.mode == "mock",
            has_goal=run.context.get("has_goal", bool(run.goal_id)),
        )


def classify(x: dict) -> dict:
    q = x["params"]["message"]
    parsed = coach.parse(q)
    # Keep deterministic demo policy separate. Safety constraints are independent of routing.
    if parsed["topic"] == "safety":
        intent = s.Intent(**parsed).model_dump()
    elif x["params"].get("lesson_context"):
        intent = s.Intent(topic="study", when="today").model_dump()
    else:
        intent = gateway.generate(
            x["rid"],
            "Select",
            dict(
                prior_user=[t["question"][:180] for t in x["history"]],
                previous_topic=x["history"][-1]["topic"] if x["history"] else "",
                recorded_turns=[t["question"][:100] for t in x["history"] if t.get("day")],
                question=q,
            ),
            s.Intent,
            lambda: parsed,
        )
    if intent["scope"] == "draft" and intent["topic"] in ("plan", "adjust", "progress", "week", "study"):
        intent["topic"] = "create"
        intent["also"] = [k for k in intent["also"] if k not in BUSINESS]
    if intent["topic"] in ("identity", "chat", "unsupported") and intent["scope"] != "account":
        intent["recall"] = False
    if intent["topic"] == "progress" and intent["scope"] == "account" and parsed["topic"] == "week":
        intent["topic"] = "week"
    if parsed["minutes"] is not None:
        intent["minutes"] = parsed["minutes"]
    if "safety" in intent["also"]:
        intent["topic"] = "safety"
    if intent["topic"] == "other":
        intent["topic"] = "chat"
    emit(
        x["rid"],
        "Route",
        "已选择回答方式",
        detail={"phase": "decision", "route": intent["topic"], "also": intent["also"]},
    )
    return {"intent": intent}


def scoped(x: dict) -> bool:
    i = x["intent"]
    if i["topic"] == "safety":
        return x["has_goal"]
    return bool(
        ({i["topic"], *i["also"]} & BUSINESS)
        or (
            i["topic"] in ("tutorial", "video", "fitness")
            and (not i["subject"] or i["exercise"] or x["simulated"])
        )
    )


def route(x: dict) -> str:
    return "ReadPlan" if x["has_goal"] and scoped(x) else "ConversationContext"


def plan(x: dict) -> dict:
    rid = x["rid"]
    try:
        goal = tools.invoke(rid, "get_active_goal")
        profile = tools.invoke(rid, "get_user_profile")
        i = x["intent"].copy()
        if i["topic"] not in BUSINESS | LEARN | {"safety"}:
            i["topic"] = next((t for t in i["also"] if t in BUSINESS), "progress")
        if i["topic"] in LEARN:
            i["topic"] = "tutorial"
        if i["topic"] == "history":
            i["topic"] = "progress"
        resolved = dict(goal=goal, profile=profile, intent=i)
        result = coach.read_plan(x | resolved)
        if i["topic"] == "review":
            result["context"]["reviews"] = tools.invoke(rid, "get_review_history", k=3)
        return resolved | result
    except Stopped:
        raise
    except (HTTPException, SQLAlchemyError, ValueError, KeyError, TimeoutError, RuntimeError, OSError):
        return {"missing": True}


def extra(x: dict) -> dict:
    i = x["intent"]
    rid = x["rid"]
    data = {}
    if x["params"].get("lesson_context") and i["topic"] == "study":
        return {"context": {"lesson_context": x["params"]["lesson_context"]}}
    try:
        query = (
            x["params"]["message"][:180]
            if i["topic"] in ("memory", "profile")
            else i["subject"] or x["params"]["message"][:180]
        )
        if i["topic"] == "profile":
            data["profile"] = tools.invoke(rid, "get_user_profile")
        if i["recall"] or i["topic"] in ("memory", "profile"):
            data["memory"] = [
                dict(id=r["id"], content=r["content"], source=r["source"])
                for r in tools.invoke(rid, "search_user_memory", query=query, k=4)
            ]
        if i["topic"] in LEARN and i["subject"]:
            data["knowledge"] = tools.invoke(rid, "search_tutorial_articles", query=query, k=2)
    except Stopped:
        raise
    except (HTTPException, SQLAlchemyError, ValueError, KeyError, TimeoutError, RuntimeError, OSError):
        return {"missing": True}
    return {"context": data}


def respond(x: dict) -> dict:
    i = x["intent"]
    q = x["params"]["message"]
    topic = i["topic"]
    basic = dict(question=q, topic=topic, also=i["also"], propose=False, exercise_id=None, lesson=None)
    if x.get("missing"):
        return {
            "result": basic | dict(answer="暂时无法获取所需数据，请稍后再试。", source="工具查询失败")
        }
    if "brief" in x.get("context", {}):
        out = coach.respond(x)["result"]
        return {"result": out | {"source": "当前目标与执行记录", "also": i["also"]}}
    if topic == "safety":
        return {"result": basic | dict(answer="请暂停引起不适的活动，向合格的医疗专业人士咨询。")}
    if scoped(x) and not x["has_goal"] and topic in BUSINESS:
        return {
            "result": basic
            | dict(answer="当前没有已确认的计划，无法查询对应记录。可以先新建目标或确认草案。")
        }
    with SessionLocal() as db:
        r = db.get(m.Run, x["rid"])
        model = "Mock" if x["simulated"] else policy.route(r.runtime, "Chat")["model"]
    # A prior assistant answer is neither a new instruction nor up-to-date evidence.
    recall = topic == "memory" or i["recall"]
    private = BUSINESS | {"tutorial", "video", "fitness", "safety"}
    history = [
        turn if turn.get("topic") not in private else {k: turn[k] for k in ("question", "message_id")}
        for turn in x["history"]
        if recall or turn.get("topic") not in private
    ]
    digest = [d for d in x["digest"] if recall or d["topic"] not in private]
    if topic == "memory":
        # Recall uses original user evidence exclusively, never a generated proposal.
        history = []
        digest = [{k: d[k] for k in ("message_id", "user_quote")} for d in digest]
    if topic in ("identity", "unsupported"):
        history, digest = [], []
    if (
        not x["history"]
        and not digest
        and not x.get("context", {}).get("memory")
        and topic in ("profile", "memory")
        and not i.get("subject")
        and not x.get("context", {}).get("profile")
    ):
        return {"result": basic | dict(answer="还没有找到相关的已确认记忆，可以在设置中添加或更正。")}
    quotes = [t["question"][:190] for t in x["history"]]
    if topic == "memory":
        quotes = [d["user_quote"] for d in digest[:3]] + quotes
    ctx = dict(
        prior_user=quotes
        if topic in ("memory", "clarify", "create", "profile", "study") or recall
        else [],
        question=q,
        intent=i,
        conversation=history,
        summary=digest,
        model=model,
        **x.get("context", {}),
    )
    reply = gateway.generate(
        x["rid"], "Chat", ctx, s.Answer, lambda: dict(answer="当前是演示模式，通用问答需要真实模型。")
    )
    if topic == "profile" and not ctx.get("memory") and not ctx.get("prior_user"):
        pref = ctx.get("profile", {})
        reply = {
            "answer": "个人资料中的偏好为"
            + (pref.get("preference") or "尚未填写")
            + f"。工作日可用 {pref.get('minutes', 0)} 分钟，休息日 {pref.get('weekend', 0)} 分钟。没有更多已确认的个人记录。"
        }
    refs = [{k: r[k] for k in ("id", "revision", "title")} for r in ctx.get("knowledge", [])]
    return {
        "result": basic
        | reply
        | dict(
            source="当前课程与播放位置"
            if ctx.get("lesson_context")
            else "站内资料"
            if refs
            else "会话与记忆"
            if topic == "memory"
            else "模型回答",
            references=refs,
        )
    }


def verify(x: dict) -> dict:
    out = x["result"].copy()
    answer = out["answer"]
    # No chat turn writes a plan. Preserve useful suggestions, remove invented confirmations.
    if not out.get("proposal_id"):
        statements = re.split(r"(?<=[。！？\n])", answer)
        answer = "".join(
            line
            for line in statements
            if not re.search(
                r"已(?:经)?(?:生效|确认执行|保存到计划|安排好|更新日程|将.{0,42}(?:改为|调整|改成|修改))|调整成功|无需确认即可执行",
                line,
            )
        ).strip()
        if not answer:
            answer = "本轮没有更改计划。调整建议需要先提交，再由你确认。"
    if re.search(r"https?://|www\.", answer, re.I):
        clean = "\n".join(
            line for line in answer.splitlines() if not re.search(r"https?://|www\.", line, re.I)
        ).strip()
        if len(clean) > 30:
            answer = clean + "\n外部链接未核实，已略去。"
    if re.search(
        r"https?://|www\.|sk-[\w-]{15,}|<\|im_start|<think>|(?:已|刚刚)(?:为你|帮你)?(?:联网|搜索网络|修改了?计划|完成打卡|删除了?记忆|生成了?视频)",
        answer,
        re.I,
    ):
        answer = "无法核实这项操作或引用。可以换个角度继续提问。"
    b = out.get("brief")
    if (
        out["topic"] in LEARN | {"knowledge"}
        and not x["params"].get("lesson_context")
        and not x.get("missing")
    ):
        out["teaching_topic"] = x["intent"].get("subject") or ("" if b else out["question"][:90])
    if x["params"].get("lesson_context", {}).get("verified", {}).get("closure") and re.search(
        "闭包.{0,15}(副本|快照|变量的值|不是函数)", answer
    ):
        answer = (
            x["params"]["lesson_context"]["verified"]["closure"]
            + " 所以调用包装后的函数时，可以先打印日志，再通过 fn(name) 调用原函数并把结果返回。"
        )
    if out["topic"] == "create":
        answer = "讨论稿 · 未改动已生效计划\n" + re.sub(r"^已(?:为你|帮你)?将", "建议将", answer)
    if b and out["topic"] not in ("tutorial", "safety"):
        # Discard unsupported time/count/version claims; the UI always uses the original records.
        facts = gateway.encode(
            [
                b,
                out.get("week"),
                out.get("previous"),
                out.get("training"),
                out.get("action"),
                out["question"],
            ]
        )
        claims = re.findall(r"(?<!\d)\d+(?:\.\d+)?(?=\s*(?:分[钟]?|秒|项|组|天|次|%|小时))", answer)
        unsupported = any(not re.search(r"(?<!\d)" + re.escape(v) + r"(?!\d)", facts) for v in claims)
        seconds = {
            str(value)
            for row in b["rows"]
            if row.get("unit") == "秒"
            for value in [row["target"], *(rec["value"] for rec in row["records"])]
        }
        unsupported |= any(v not in seconds for v in re.findall(r"(?<!\d)(\d+)\s*秒", answer))
        if out["topic"] == "week":
            periods = [p for p in (out.get("week"), out.get("previous")) if p]
            unsupported |= any(
                not any(float(v) == p["rate"] for p in periods)
                for v in re.findall(r"(\d+(?:\.\d+)?)%", answer)
            )
        dates = re.findall(r"\d{4}-\d{2}-\d{2}", answer)
        versions = re.findall(r"\b[Vv](\d+)\b", answer)
        if (
            unsupported
            or any(d not in facts for d in dates)
            or any(int(v) != b["version"] for v in versions)
        ):
            if out["topic"] == "week":
                stats = out["week"]
                answer = f"最近七天完成 {stats['done']}/{stats['planned']} 项，打卡 {stats['checked']} 天，实际 {stats['actual']} 分钟。"
            else:
                answer = coach.describe(b, x["intent"]["when"]) + " " + out.get("action", "")
    if out["topic"] == "week" and out.get("week"):
        w = out["week"]
        measured = f"最近七天完成 {w['done']}/{w['planned']} 项任务，实际 {w['actual']} 分钟。"
        counts = re.findall(r"(?:完成了?|完成数为?)\s*(\d+)\s*项", answer)
        if any(int(v) != w["done"] for v in counts):
            answer = measured
        elif measured not in answer:
            answer = measured + "\n" + answer
    return {
        "result": out
        | dict(answer=answer, message_id=x["rid"], conversation_id=x["params"].get("conversation_id"))
    }
