from time import monotonic
from collections.abc import Callable
from langgraph.graph import StateGraph, START, END
from langgraph.types import Command
from langgraph.errors import GraphInterrupt
from app.llm.gateway import remaining, ModelError
from app.core.db import SessionLocal
from app.agents import nodes as n, orchestrator
from app.services.events import emit
from app.models import Run
from app.setup import checkpointer


def teaching_node(x: dict) -> dict:
    from app.teaching.service import produce

    with SessionLocal() as db:
        row = db.get(Run, x["rid"])
        db.expunge(row)
    return {"result": produce(row)}


NODES = {
    "LoadUserContext": (n.load_user, "读取目标和个人偏好"),
    "GoalAnalysis": (n.analyze, "正在分析目标"),
    "Clarify": (n.clarify, "等待补充信息"),
    "Planning": (n.planning, "正在拆解阶段与每周目标"),
    "TaskGeneration": (n.task_generation, "正在生成行动任务"),
    "Evaluation": (n.evaluate, "正在评估计划"),
    "HumanApproval": (n.approve, "核对计划与变更"),
    "Persist": (n.persist, "保存已校验的行动"),
    "LoadPlan": (n.load_plan, "读取当前计划"),
    "LoadRecentProgress": (n.load_recent, "读取最近执行情况"),
    "ValidateTasks": (n.validate_tasks, "校验时间与任务数量"),
    "LoadStatistics": (n.load_stats, "统计本周完成与耗时"),
    "RetrieveMemory": (n.retrieve, "检索相关记忆"),
    "Review": (n.review, "分析执行偏差"),
    "Adjustment": (n.adjustment, "制定调整方案"),
    "Compare": (n.proposal, "比较调整前后的任务"),
    "Feedback": (n.feedback, "核对打卡与行动记录"),
    "Teaching": (teaching_node, "教学脚本与分镜"),
    "Session": (orchestrator.load, "读取本次对话"),
    "UnderstandQuestion": (orchestrator.classify, "理解问题与意图"),
    "ConversationContext": (orchestrator.extra, "核对相关信息"),
    "ValidateAnswer": (orchestrator.verify, "校验回答与引用"),
    "ReadPlan": (orchestrator.plan, "核对计划、实绩与打卡"),
    "Assistant": (orchestrator.respond, "撰写回答"),
    "Extract": (n.extract, "提取长期记忆"),
    "Summary": (n.summary, "汇总目标成果"),
}


def observed(name: str) -> Callable:
    fn, label = NODES[name]

    def call(x: n.State) -> dict:
        rid = x["rid"]
        remaining()
        with SessionLocal() as db:
            run = db.get(Run, rid)
            if run.steps >= run.runtime.get("policy", {}).get("max_steps", 40):
                raise ModelError("已达到工作流步数上限")
            run.steps += 1
            db.commit()
        emit(rid, name, label, detail={"phase": "start"})
        start = monotonic()
        try:
            result = fn(x)
        except GraphInterrupt:
            emit(rid, name, "等待用户操作", round(1000 * (monotonic() - start)), {"phase": "interrupt"})
            raise
        except Exception:
            emit(rid, name, "节点执行失败", round(1000 * (monotonic() - start)), {"phase": "failed"})
            raise
        route = ""
        if name == "GoalAnalysis":
            route = "Clarify" if result["analysis"]["questions"] else "Planning"
        if name == "Review":
            route = "Adjustment" if result["report"]["adjust"] else "END"
        if name == "Evaluation":
            route = evaluate_route(x | result)
        if name == "HumanApproval":
            route = "Persist" if result["approved"] else "END"
        emit(
            rid,
            name,
            label + " · 完成",
            round(1000 * (monotonic() - start)),
            {"phase": "complete", "route": route},
        )
        return result

    return call


def evaluate_route(x: n.State) -> str:
    return "Planning" if not x["verdict"]["passed"] and x["fixes"] <= 2 else "HumanApproval"


def supervisor(kind: str, cp):
    graph = StateGraph(n.State)

    def chain(*names: str) -> None:
        for name in names:
            if name not in (START, END) and name not in graph.nodes:
                graph.add_node(name, observed(name))
        for a, b in zip(names, names[1:]):
            graph.add_edge(a, b)

    if kind == "plan":
        chain(START, "LoadUserContext", "GoalAnalysis")
        chain("Clarify", "GoalAnalysis")
        chain("Planning", "TaskGeneration", "Evaluation")
        graph.add_conditional_edges(
            "GoalAnalysis", lambda x: "Clarify" if x["analysis"]["questions"] else "Planning"
        )
        graph.add_conditional_edges("Evaluation", evaluate_route)
    elif kind == "daily":
        chain(
            START,
            "LoadUserContext",
            "LoadPlan",
            "LoadRecentProgress",
            "TaskGeneration",
            "ValidateTasks",
            "Persist",
            END,
        )
    elif kind == "assistant":
        chain(START, "Session", "UnderstandQuestion")
        chain("ReadPlan", "Assistant", "ValidateAnswer", END)
        chain("ConversationContext", "Assistant")
        graph.add_conditional_edges("UnderstandQuestion", orchestrator.route)
    elif kind == "review":
        chain(START, "LoadUserContext", "LoadPlan", "LoadStatistics", "RetrieveMemory", "Review")
        chain("Adjustment", "TaskGeneration", "ValidateTasks", "Compare", "HumanApproval")
        graph.add_conditional_edges("Review", lambda x: "Adjustment" if x["report"]["adjust"] else END)
    else:
        node = {
            "checkin": "Feedback",
            "memory": "Extract",
            "summary": "Summary",
        }[kind]
        chain(START, "LoadUserContext", node, END)
    if kind in ("plan", "review"):
        chain("HumanApproval")
        chain("Persist", END)
        graph.add_conditional_edges("HumanApproval", lambda x: "Persist" if x["approved"] else END)
    return graph.compile(checkpointer=cp)


def pause(snapshot) -> tuple[str, dict]:
    gate = snapshot.interrupts[0]
    return "WAITING_CONFIRMATION", gate.value | {"gate": gate.id}


def execute(run: Run) -> tuple[str, dict]:
    if run.kind == "teaching":
        return "SUCCESS", teaching_node({"rid": run.id})["result"]
    key = run.workflow_id + (
        "-refresh-" + str(run.context["regenerate"]) if run.context.get("regenerate") else ""
    )
    if run.context.get("thread_id"):
        key = run.context["thread_id"] + "-" + key
    config = {
        "configurable": {"thread_id": key},
        "recursion_limit": run.runtime.get("policy", {}).get("max_steps", 40),
    }
    with checkpointer() as cp:
        graph = supervisor(run.kind, cp)
        snap = graph.get_state(config)
        if not snap.values:
            value = {
                "rid": run.id,
                "kind": run.kind,
                "asof": run.context["asof"],
                "params": run.context,
                "fixes": 0,
            }
        elif snap.interrupts and run.decision.get("gate") == snap.interrupts[0].id:
            value = Command(resume=run.decision)
        elif snap.interrupts:
            return pause(snap)
        elif not snap.next:
            return "SUCCESS", snap.values.get("result", {})
        else:
            value = None
        graph.invoke(value, config)
        final = graph.get_state(config)
        if final.interrupts:
            return pause(final)
        return "SUCCESS", final.values.get("result", {})
