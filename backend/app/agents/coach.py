"""The LLM interprets and explains. The server resolves ownership, actions and progress."""

import re
from datetime import date, timedelta

from app import schemas as s, lessons
from app.agents import tools
from app.fitness.catalog import find_exercise
from app.core.db import SessionLocal
from app import content_repository as contents
from app.llm import gateway
from app.models import Run

SAFETY = re.compile(r"受伤|带伤|疼|痛|眩晕|头晕|晕倒|胸闷|呼吸困难|不舒服|不适|康复|扭伤")
REQUEST = re.compile(
    r"调整|重排|修改计划|重新规划|改计划|改成|改为|缩短到|减到|调到|调成|降低强度|减少训练量"
)
NEGATIVE = re.compile(
    r"不.{0,5}(调整|改|重排|规划|减|调)|别|不要|不用|无需|先不|取消|是否|要不要|应该|需要吗|怎么|如何|建议|如果|假如|能否|吗[？?]?$"
)
FOLLOWUP = re.compile("这个|它|上一个|刚才|那个|这动作")
GUIDE = re.compile(
    "怎么做|教程|示范|视频|动作要领|怎么练|姿势|注意什么|怎样做|讲解|注意事项|如何练|怎么学"
)
DAYS = {"yesterday": -1, "today": 0, "tomorrow": 1, "last_session": 0}


def parse(text: str) -> dict:
    topic = "progress"
    if SAFETY.search(text):
        topic = "safety"
    elif GUIDE.search(text):
        topic = "tutorial"
    elif re.search("周|七天|7天|趋势|下降|复盘|完成率", text):
        topic = "week"
    elif re.search("里程碑|阶段|路线|百日|目标|计划", text):
        topic = "plan"
    when = (
        "tomorrow"
        if re.search("明天|明日", text)
        else "yesterday"
        if re.search("昨天|昨日", text)
        else "today"
    )
    if re.search("上次|上一次|前一次|最近一次", text):
        when = "last_session"
    duration = re.search(r"(?<![\d.])(\d{1,3})\s*(?:分钟|分(?:钟)?\b|min)", text, re.I)
    minutes = (
        int(duration[1]) if duration and int(duration[1]) <= 720 else 30 if "半小时" in text else None
    )
    return dict(topic=topic, when=when, minutes=minutes, exercise="")


def period(stats: dict) -> dict:
    return {
        k: stats[k] for k in ("start", "end", "done", "planned", "rate", "checked", "actual", "minutes")
    }


def read_plan(x: dict) -> dict:
    rid = x["rid"]
    intent = x["intent"]
    question = x["params"]["message"]
    today = date.fromisoformat(x["asof"])
    day = today + timedelta(DAYS[intent["when"]])
    fitness = bool(x["goal"].get("training"))
    with SessionLocal() as db:
        catalog = contents.catalog(db) if fitness else {}
        courses = [] if fitness else lessons.published_courses(db)
    plan = tools.invoke(rid, "get_current_plan") if intent["topic"] == "plan" else {"phases": []}
    brief = tools.invoke(rid, "get_day_brief", day=day)
    previous_missing = False
    if intent["when"] == "last_session":
        previous_session = tools.invoke(
            rid, "get_last_session", day=day, query=find_exercise(question, [], catalog) or ""
        )
        previous_missing = not previous_session
        brief = previous_session or brief
    recent = tools.invoke(rid, "get_weekly_statistics", day=today)
    previous = (
        tools.invoke(rid, "get_weekly_statistics", day=today - timedelta(7))
        if intent["topic"] == "week"
        else None
    )
    ordered = [r["exercise_id"] for r in brief["rows"] if r.get("exercise_id")]
    key = find_exercise(question, ordered, catalog)
    if intent["topic"] == "tutorial" and not key:
        last = x["history"][-1] if x["history"] else {}
        if FOLLOWUP.search(question) and last.get("exercise_id") in catalog:
            key = last["exercise_id"]
        elif intent.get("exercise"):
            key = find_exercise(intent["exercise"], ordered, catalog)
        elif (
            not re.search("下一个|接下来|下一项|下一组", question)
            and x["goal"].get("training")
            and re.search(r"^(怎么做|怎么练|有视频吗|动作要领)[？?]?$", question)
        ):
            key = last.get("exercise_id")
    generic = re.fullmatch(
        r"(?:请|帮我|给我|给个|我想|想看|推荐|来|看|找|有|一段|一个|个|一下|具体|教学|动作|训练|今天|今日|计划|"
        r"下一项|下一个|的|这个|当前|怎么做|如何练|怎么练|视频|教程|示范|讲解|要领|和|注意事项|吗|吧|[，。！？?!\s])+",
        question,
    )
    if fitness and intent["topic"] == "tutorial" and generic and not FOLLOWUP.search(question):
        key = (brief["next"] or {}).get("exercise_id") or key
    if not key and intent["topic"] != "tutorial":
        key = (brief["next"] or {}).get("exercise_id")
    elif not key and (re.search("下一|接下来|今天|当前|第一个|这个|它", question) or len(question) <= 5):
        key = (brief["next"] or {}).get("exercise_id")
    context = dict(
        brief=brief,
        previous_missing=previous_missing,
        week=period(recent),
        previous=period(previous) if previous else None,
        recent_difficulties=[d[:180] for d in recent["difficulties"][-3:]],
        milestones=[
            dict(title=p["title"][:100], reached=p["reached"], last=p["last"]) for p in plan["phases"]
        ],
        exercise_id=key if key in catalog and intent["topic"] != "safety" else None,
    )
    if courses and intent["topic"] in ("tutorial", "progress", "other"):
        today_unit = (brief.get("next") or {}).get("lesson")
        ranked = lessons.rank_lessons(courses, question, x["goal"], brief)
        if ranked and (brief["rows"] or intent["topic"] == "tutorial"):
            unit = ranked[0] if not today_unit or lessons.specific_request(question) else today_unit
            context["lesson"] = unit
    if brief["fitness"]:
        context["training"] = tools.invoke(rid, "get_training_history", day=today)
    context["memory"] = []
    if intent["topic"] != "safety" and (
        intent.get("recall") or intent["topic"] in ("tutorial", "adjust")
    ):
        context["memory"] = [
            r["content"][:240]
            for r in tools.invoke(rid, "search_user_memory", query=question[:200], k=3)
        ]
    return {"context": context}


def describe(b: dict, when: str) -> str:
    label = {
        "tomorrow": "明天",
        "today": "今天",
        "yesterday": "昨天",
        "last_session": "上次有记录的训练（" + b["day"] + "）",
    }[when]
    if b["index"] < 1:
        return f"{label}计划还没开始，距第 1 天还有 {1 - b['index']} 天。"
    if b["index"] > 100:
        return f"{label}已超出百日计划，可回看总结和执行记录。"
    start = f"{label}是「{b['title']}」第 {b['index']} 天。"
    if not b["rows"]:
        return start + (
            "可用时间为零，未安排任务。"
            if not b["budget"]
            else "还没有这一天的行动记录，请查看计划日历。"
        )
    if b["recovery"]:
        return start + "这是恢复日，按体感休息，记录上次训练感受即可。"
    if b["total_sets"]:
        return (
            start
            + f"实记 {b['sets']}/{b['total_sets']} 组，完成 {b['done']}/{len(b['rows'])} 个动作（含热身和放松）。"
        )
    return start + f"完成 {b['done']}/{len(b['rows'])} 项，实际投入 {b['actual']} 分钟。"


def next_step(b: dict, when: str, minutes: int | None) -> str:
    if when in ("yesterday", "last_session"):
        return "这是历史记录。漏练的组不用集中补做。" if b["fitness"] else "可对照当天打卡复盘。"
    if not b["rows"]:
        return ""
    if b["recovery"] and b["upcoming"]:
        return f"下一次训练安排在 {b['upcoming']['day']}，内容是「{b['upcoming']['title']}」。"
    row = b["next"]
    if not row:
        if b["stopped"]:
            return "今天有提前结束或跳过的项目，已有记录已保留。" + (
                "" if b["checked"] else "可以在打卡中记录原因。"
            )
        if any(r["status"] == "DEFERRED" for r in b["rows"]):
            return "其余行动已延期，可在日历查看新日期。"
        return "全部完成，已打卡。" if b["checked"] else "全部完成，接下来可以打卡记录体感与实际时长。"
    if minutes == 0:
        return "今天可用时间为零，先保留进度。"
    if row.get("exercise_id"):
        if b["effort"] == "吃力":
            return (
                "上一组感觉吃力，先充分休息，仍有不适就结束。状态恢复后再决定是否继续「"
                + row["name"]
                + "」。"
            )
        if minutes is not None and minutes < b["minutes"] and not b["sets"]:
            return f"完整训练预计 {b['minutes']} 分钟。你提到只有 {minutes} 分钟，可缩小主练范围，别压缩热身和放松。时间不足可改为休息。"
        action = "先做" if not b["sets"] else "接着做"
        reason = (
            "先用轻松的节奏活动身体。"
            if row["group"] == "热身"
            else "收尾时保持自然呼吸。"
            if row["group"] == "拉伸"
            else "组间充分休息，动作稳定后再继续。"
        )
        return (
            f"{action}「{row['name']}」第 {row['done'] + 1}/{row['sets']} 组，目标 {row['target']} {row['unit']}。"
            + reason
        )
    priority = "已开始，先把这项做完" if row["status"] == "IN_PROGRESS" else f"{row['priority']}优先级"
    return f"建议先做「{row['name']}」（{priority}），预计 {row['minutes']} 分钟。{row['first']}"


def respond(x: dict) -> dict:
    question = x["params"]["message"]
    intent = x["intent"]
    c = x["context"]
    b = c["brief"]
    safety = intent["topic"] == "safety"
    propose = bool(
        not safety
        and (intent["topic"] == "adjust" or REQUEST.search(question))
        and not NEGATIVE.search(question)
        and intent["when"] not in ("last_session", "yesterday")
        and 1 <= (date.fromisoformat(x["asof"]) - date.fromisoformat(x["goal"]["start"])).days + 1 < 100
    )
    current = c["week"]
    previous = c["previous"]
    week = f"最近七天完成 {current['done']}/{current['planned']} 项，实际投入 {current['actual']} 分钟。"
    if "training" in c:
        tr = c["training"]
        week += f"完成 {tr['sessions']} 次训练，实记 {tr['sets']} 组，{tr['hard']} 组感觉吃力。"
    if intent["topic"] == "week":
        if previous["planned"] and current["planned"]:
            week += f"本期完成率 {current['rate']}%，前七天 {previous['rate']}%。"
        else:
            week += "两期记录不足，暂不能判断趋势。"
        if c["recent_difficulties"]:
            week += "最近记录的困难是「" + c["recent_difficulties"][-1] + "」。"
    with SessionLocal() as db:
        simulated = db.get(Run, x["rid"]).mode == "mock"
        guide = contents.catalog(db).get(c["exercise_id"]) if c["exercise_id"] else None
        scope = "fitness" if b["fitness"] else "general"
        suggestions = [
            p.title for p in contents.live(db, "prompt") if p.payload["scope"] in (scope, "all")
        ]
    action = next_step(b, intent["when"], intent["minutes"])
    lesson = c.get("lesson")
    teaching = None
    if lesson:
        teaching = {"title": lesson["title"], "outline": lesson["summary"], "type": "应用内微课"}
    elif guide:
        teaching = {
            "title": guide.name,
            "steps": guide.steps,
            "caution": guide.caution,
            "type": "动作视频" if guide.clip else "动作图解",
        }

    text = describe(b, intent["when"])
    if safety:
        text = "如果训练中疼痛或不适，请先停止练习，别勉强完成剩余组数。请咨询合格的医疗专业人士，再决定能否恢复。"
        action = ""
        suggestions = ["查看最近一周记录", "我昨天完成了什么？"]
    else:
        if intent["topic"] == "tutorial" and guide:
            action = (
                f"{guide.name} · {guide.gear}。" + "。".join(guide.steps) + "。" + guide.caution + "。"
            )
        elif intent["topic"] == "tutorial" and lesson:
            action = "跟着《" + lesson["title"] + "》练一遍，然后不看提示独立完成今天的任务。"
        elif intent["topic"] == "tutorial" and b["fitness"]:
            action = "暂时没有匹配到这个动作的教程，请告诉我具体的动作名称。"
        elif intent["topic"] == "tutorial":
            action = "这项任务暂时没有匹配的站内视频。" + action
        elif intent["topic"] == "plan" and b["phase"]:
            text += f"当前阶段是「{b['phase']['title']}」，本周目标为{b['objective']}。"
        if c["previous_missing"]:
            text = "今天之前没有找到符合条件的已记录训练。表格展示今天的安排。"
            action = ""
        elif intent["when"] == "last_session" and guide:
            movement = next((r for r in b["rows"] if r.get("exercise_id") == guide.id), None)
            if movement and movement["records"]:
                text += f"{guide.name}实记 {movement['done']} 组，共 {sum(r['value'] for r in movement['records'])} {guide.unit}。"
        elif intent["topic"] == "progress" and b["next"] and b["next"].get("records"):
            row = b["next"]
            last = row["records"][-1]
            text += f"{row['name']}上一组做了 {last['value']} {row['unit']}，体感{last['effort']}。"
        if propose:
            action = "会生成后续计划的调整提案，等你确认才生效。"
        if simulated:
            if lesson and intent["topic"] == "tutorial":
                text += " 今日可看《" + lesson["title"] + "》。" + lesson["summary"]
            else:
                text += week if intent["topic"] == "week" or not b["fitness"] else ""
        else:
            context = {
                "question": question,
                "teaching": teaching,
                "intent": intent,
                "facts": {k: v for k, v in c.items() if k != "memory"},
                "next_step": action,
                "proposal_requested": propose,
                "today": x["asof"],
                "exercise": guide.model_dump(include={"name", "steps", "caution", "gear"})
                if guide
                else None,
                "profile": {
                    k: x["profile"][k] for k in ("level", "preference", "minutes", "weekend", "timezone")
                },
                "goal": {
                    k: x["goal"][k] for k in ("title", "level", "outcome", "training", "difficulties")
                },
                "conversation": x["history"],
                "summary": x.get("digest", []),
                "memory": c["memory"],
            }
            result = gateway.generate(x["rid"], "Assistant", context, s.Answer, lambda: {"answer": text})
            text = result["answer"]
            if (
                not b["fitness"]
                and intent["topic"] == "tutorial"
                and re.search(r"动作库|训练中心|健身动作|分解图|训练模块|力量训练", text)
            ):
                text = describe(b, intent["when"]) + (
                    " " + lesson["summary"] if lesson else " 暂无匹配的站内视频。"
                )
            if (
                teaching
                and intent["topic"] == "tutorial"
                and re.search(r"暂无|没有.*视频|不提供视频|未能.*视频|无法.*视频", text)
            ):
                text = describe(b, intent["when"]) + " " + (lesson["summary"] if lesson else action)
    return {
        "result": dict(
            question=question,
            answer=text,
            action=action,
            brief=b,
            week=current,
            previous=previous,
            training=c.get("training"),
            exercise_id=guide.id if guide else None,
            lesson=lesson,
            topic=intent["topic"],
            suggestions=[s for s in suggestions if s != question][:3],
            propose=propose,
            minutes=intent["minutes"] if propose else None,
        )
    }
