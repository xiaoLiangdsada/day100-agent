"""Deterministic training templates for both providers. Never take exercise IDs from LLM output."""

from datetime import date
from sqlalchemy.orm import Session
from app import content_repository as contents

PHASES = [
    (1, 14, "动作入门", "找到舒适的动作幅度，按实填写每组和体感", "能独立完成一次热身、练习和放松"),
    (15, 42, "建立节奏", "按周轮换动作，记录跳过和休息的原因", "能对照连续两周的训练记录"),
    (43, 77, "稳定练习", "观察相同动作的体感变化，动作稳定优先", "找到能持续的练习节奏"),
    (78, 100, "复盘与保持", "用熟悉的动作比较前后记录，避免冲极限", "总结长期可执行的训练安排"),
]


def roadmap(goal: dict) -> dict:
    pref = goal["training"]
    weeks = []
    for i in range(15):
        phase = next(p for p in PHASES if p[0] <= i * 7 + 1 <= p[1])
        weeks.append(
            f"{phase[2]} · {pref['focus']}，每周最多 {pref['frequency']} 次，{phase[3]}"
            if i < 14
            else "回看记录，选择下一阶段愿意坚持的动作"
        )
    return dict(
        phases=[dict(first=a, last=b, title=t, criteria=c, milestone=m) for a, b, t, c, m in PHASES],
        weeks=weeks,
    )


def analysis(goal: dict, extra: str) -> dict:
    pref = goal["training"]
    return dict(
        summary=f"{goal['title']} · {pref['focus']}，{pref['gear']}，每周最多 {pref['frequency']} 次",
        ability=goal["level"] or extra[:500] or "从轻量动作开始",
        gap="先了解动作和身体反馈，再比较不同周的实际记录。",
        difficulty="按可用时长选择动作，训练日之间安排恢复日。",
        risks=goal["difficulties"] or "如有伤病或健康顾虑，先咨询专业人士。疼痛或不适请停止。",
        success="按实记录每组、体感与休息，周复盘时对比训练次数。",
        outcome=goal["outcome"] or "建立可持续的训练习惯",
        questions=[],
    )


def available(db: Session) -> tuple[dict, dict]:
    exercises = contents.catalog(db)
    choices = {}
    for entry in contents.live(db, "routine"):
        plan = entry.payload
        slot = (plan["focus"], plan["gear"], plan["standing_only"], plan["variant"])
        if slot in choices:
            continue
        # Never substitute an arbitrary exercise for a retired main movement.
        keys = [
            k
            for k in plan["moves"]
            if k in exercises and not contents.invalid_slot(k, plan, exercises[k])
        ]
        if keys and not contents.issues(plan | {"moves": keys}, exercises):
            choices[slot] = (entry, keys)
    return exercises, choices


def options(db: Session) -> list[dict]:
    _, choices = available(db)
    return [
        dict(focus=f, gear=g, standing_only=s, variant=v, title=entry.title)
        for (f, g, s, v), (entry, _) in choices.items()
    ]


def tasks(goal: dict, limits: dict[str, int], light: bool = False, *, db: Session) -> list[dict]:
    pref = goal["training"]
    exercises, choices = available(db)
    slots = (0, 3) if pref["frequency"] == 2 else (0, 2, 4)
    result = []
    for day, budget in limits.items():
        if not budget:
            continue
        offset = (date.fromisoformat(day) - date.fromisoformat(goal["start"])).days
        weekday = offset % 7
        alternate = weekday in slots and (offset // 7 + slots.index(weekday)) % 2 == 1
        slot = (pref["focus"], pref["gear"], pref["standing_only"], "B" if alternate else "A")
        entry, keys = choices.get(slot, (None, []))
        if weekday not in slots or budget < 10 or entry is None:
            reason = (
                "今天是恢复日"
                if weekday not in slots
                else "今天可用时间不足 10 分钟"
                if budget < 10
                else "暂无符合器械和姿势要求的上架训练模板"
            )
            result.append(
                dict(
                    day=day,
                    title="恢复与体感记录",
                    kind="恢复",
                    priority="低",
                    minutes=min(budget, 3),
                    description=reason + "，不安排力量组。",
                    steps=["回顾上一次训练的体感，记录需要调整的地方。", "核对明天的可用时间。"],
                    criteria="记录体感或确认休息安排",
                    workout=[],
                )
            )
            continue

        def prescription(key: str, sets: int, target: int, rest: int) -> dict:
            return dict(
                exercise_id=key,
                sets=sets,
                target=target,
                rest=rest,
                exercise_revision=exercises[key].version,
                routine_key=entry.key,
                routine_revision=entry.revision,
            )

        count = min(len(keys), (budget - 8) // 2, 2 if light else 4)
        volume = min(1 if light else 2, (budget - 8) // (count * 2))
        first, second = entry.payload["warmups"]
        workout = [prescription(first, 1, 240, 0), prescription(second, 1, 60, 0)]
        for key in keys[:count]:
            target = 10 if exercises[key].unit == "秒" else 6 if light or offset < 14 else 8
            workout.append(prescription(key, volume, target, 60))
        workout.append(prescription(entry.payload["cooldown"], 1, 30, 0))
        steps = [
            f"{exercises[p['exercise_id']].name} · {p['sets']} 组 × {p['target']} {exercises[p['exercise_id']].unit}"
            for p in workout
        ]
        result.append(
            dict(
                day=day,
                title=entry.title + (" · 轻量训练" if light else ""),
                description="从轻松热身开始，交替动作两侧合计。组间充分休息，按实际完成量记录，有不适立即停止。",
                kind="训练",
                priority="高",
                minutes=8 + count * volume * 2,
                steps=steps,
                criteria="逐组记录实绩和体感，含热身与放松。提前结束保留已有记录。",
                workout=workout,
            )
        )
    return result
