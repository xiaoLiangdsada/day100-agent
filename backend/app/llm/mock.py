"""Deterministic, explicitly labelled demo provider. No token estimates."""

from datetime import date
from app.fitness import program
import re


def analysis(goal: dict, extra: str) -> dict:
    if goal.get("training"):
        return program.analysis(goal, extra)
    questions = []
    if not extra and not goal["outcome"]:
        questions.append("第 100 天，你想交付什么可检查的成果？")
    if not extra and not goal["level"]:
        questions.append("你现在能独立完成哪些相关工作？")
    if not extra and not (goal["description"] or goal["resources"]):
        questions.append("你有哪些可利用的资料、项目经验或练习环境？")
    outcome = goal["outcome"] or extra or "待明确交付成果"
    return dict(
        summary=goal["title"],
        ability=goal["level"] or extra or "待补充",
        gap="先完成一次基线练习，再用独立交付验证差距",
        difficulty="进阶" if goal["minutes"] >= 60 else "需要聚焦一个核心成果",
        risks=goal["difficulties"] or "时间碎片化，缺少阶段交付验证",
        success="可独立展示并解释：" + outcome[:450],
        outcome=outcome[:1000],
        questions=questions,
    )


def roadmap(goal: dict) -> dict:
    if goal.get("training"):
        return program.roadmap(goal)
    title = goal["title"]
    if re.search("Java|Python|开发|编程|Agent", title, re.I):
        topics = [
            "Python 工程环境",
            "类型标注与异步 IO",
            "FastAPI 接口",
            "数据库与迁移",
            "模型网关",
            "结构化输出",
            "工具调用",
            "LangGraph 状态图",
            "人工审批",
            "向量检索",
            "记忆与召回",
            "异步执行",
            "评测与追踪",
            "容器部署",
            "作品演示",
        ]
        labels = ["Python 与接口基础", "大模型应用开发", "智能体与检索实践", "工程交付与展示"]
        outcomes = [
            "可测试的 FastAPI 服务",
            "具备工具调用的模型网关",
            "可恢复、可检索的 Agent",
            "在线演示与项目说明",
        ]
    elif re.search("视频|创作|内容|小红书", title):
        topics = [
            "读者画像",
            "选题库",
            "内容拆解",
            "结构草稿",
            "标题实验",
            "表达节奏",
            "素材制作",
            "首轮发布",
            "反馈归类",
            "选题迭代",
            "系列制作",
            "稳定更新",
            "数据比较",
            "作品整理",
            "创作复盘",
        ]
        labels = ["明确受众与选题", "打磨内容样稿", "发布与迭代", "建立更新机制"]
        outcomes = ["十个相关选题", "完成样稿", "带反馈的发布记录", "可复用的创作流程"]
    else:
        topics = [
            title[:18] + " · " + x
            for x in [
                "基线记录",
                "资料筛选",
                "入门练习",
                "错误分析",
                "重点巩固",
                "专项实践",
                "阶段检验",
                "独立应用",
                "反馈修正",
                "综合练习",
                "难点突破",
                "成果初稿",
                "交叉验证",
                "成果展示",
                "复盘",
            ]
        ]
        labels = ["建立基线", "刻意练习", "独立应用", "验证成果"]
        outcomes = ["基线样本", "七次有记录的练习", "完整的个人作品或记录", "对照原目标的成果清单"]
    ends = [21, 49, 77, 100] if goal["minutes"] >= 45 else [28, 56, 84, 100]
    phases = [
        dict(
            title=label,
            first=([0] + ends)[i] + 1,
            last=ends[i],
            milestone=outcomes[i],
            criteria="提交" + outcomes[i] + "，对照起点说明一个可验证的变化",
        )
        for i, label in enumerate(labels)
    ]
    return {"phases": phases, "weeks": ["完成" + topic + "的练习与验收" for topic in topics]}


def tasks(goal: dict, road: dict, limits: dict, revision: dict | None) -> dict:
    rows = []
    for day, limit in limits.items():
        if limit <= 0:
            continue
        n = (date.fromisoformat(day) - date.fromisoformat(goal["start"])).days
        topic = road["weeks"][n // 7].removeprefix("完成").removesuffix("的练习与验收")
        verb = ["搭建", "拆解", "验证", "实现", "调试", "完善", "验收"][n % 7]
        primary = [
            "整理起点与工具",
            "拆解一个完整样例",
            "复现最小实例",
            "独立完成核心练习",
            "排查一个常见问题",
            "对照标准改进作品",
            "整理一周交付物",
        ][n % 7]
        if topic == "Python 工程环境":
            primary = [
                "用 uv 创建第一个 Python 项目",
                "对照 Java 编写 Python 函数",
                "用 pytest 验证输入边界",
                "实现命令行待办清单",
                "调试虚拟环境与依赖冲突",
                "为待办清单添加文件存储",
                "交付可复现的 Python 工程",
            ][n % 7]
        second = min(15, limit // 4) if limit >= 30 else 0
        prefix = "聚焦实践 · " if revision else ""
        desc = (
            revision["strategy"]
            if revision
            else "围绕" + topic + "完成一项可复查的练习，保留过程与结果。"
        )
        rows.append(
            dict(
                day=day,
                title=prefix + primary,
                description=desc,
                priority="高",
                kind="实践",
                minutes=limit - second,
                steps=[
                    "确认本周重点：" + topic,
                    verb + "练习，独立记录关键步骤",
                    "对照结果，标出一处待改进点",
                ],
                criteria="留下「" + primary + "」的可复查成果和验证记录",
            )
        )
        if second:
            rows.append(
                dict(
                    day=day,
                    title="记录" + topic + "的实践笔记",
                    description="提炼关键做法，关联今天的成果。",
                    priority="中",
                    kind="总结",
                    minutes=second,
                    steps=["回顾实践记录", "写下一个问题与解决方法"],
                    criteria="保留一份可复用的笔记",
                )
            )
    return {"tasks": rows}


def report(stats: dict) -> dict:
    done = stats["done"]
    return dict(
        achievements="完成 " + str(done) + " 项行动。" + "、".join(stats["achievements"][:3]),
        problems="；".join(stats["difficulties"][:3])
        or ("仍有未结算的行动" if done < stats["planned"] else "没有记录具体阻碍"),
        causes=f"实际投入与预计相差 {stats['delta']} 分钟，请核对可用时间及任务拆分。",
        growth="已留下可回看的执行记录，下一步独立复现" if done else "目前缺少验证能力变化的成果",
        focus="先完成当前里程碑的核心产出，保留验收记录",
        adjust=False,
        suggestion="按实际可用时间分配练习和总结，保留原验收标准。",
    )


def feedback(tasks: list, entry: dict) -> dict:
    left = [t["title"] for t in tasks if t["status"] != "COMPLETED"]
    return dict(
        achievements=entry["achievement"] or entry["completed"],
        unfinished="、".join(left)[:800] or "当天行动已全部完成",
        problem=entry["difficulty"] or "未记录具体困难",
        suggestion=f"明天可用 {entry['available']} 分钟。"
        + ("优先处理「" + left[0] + "」的阻碍。" if left else "先验收今天的产出，再进入下一项行动。"),
    )
