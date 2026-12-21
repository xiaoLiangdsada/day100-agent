"""Versioned first-party lessons and trusted clip IDs; never accept a model URL."""

import json
import re
from pathlib import Path

HERE = Path(__file__).parent
LESSONS = {item["key"]: item for item in json.loads((HERE / "video_lessons.json").read_text("utf8"))}
MOVES = {
    item["key"]: item
    for item in json.loads((HERE / "content_seed.json").read_text("utf8"))
    if item["kind"] == "exercise"
}
MOTION = {"push-up", "dead-bug", "glute-bridge", "goblet-squat"}


def clip_for(key: str, title: str, data: dict) -> str:
    chosen = data.get("clip", "")
    if chosen:
        return chosen if chosen in MOVES else ""
    original = MOVES.get(key)
    if (
        original
        and title == original["title"]
        and all(data.get(k) == original["payload"].get(k) for k in ("steps", "gear", "caution"))
    ):
        return key
    return ""


def course_rows() -> list[dict]:
    rows = []
    for rank, info in enumerate(LESSONS.values(), 50):
        body = "\n\n".join(
            label + "\n" + word.replace("\\n", " ") + "\n" + explanation
            for label, word, explanation in info["steps"]
        )
        rows.append(
            dict(
                kind="article",
                key="lesson-" + info["key"],
                title=info["title"],
                rank=rank,
                payload=dict(
                    lesson=info["key"], category=info["category"], body=body, cover="", link=""
                ),
            )
        )
    return rows


def specific_request(question: str) -> bool:
    return any(
        term in question.lower() for item in LESSONS.values() for term in item["tags"].lower().split()
    )


def subject(text: str) -> str:
    if re.search(r"日语|韩语|法语|西班牙语|俄语|德语|日文|韩文", text):
        return "其他"
    if re.search(r"英语|英文|口语|雅思|托福|单词|拼读|音标|字母|english|phonics|[四六]级", text, re.I):
        return "英语"
    if re.search(r"python|派森", text, re.I):
        return "编程"
    if re.search(r"写作|文案|作文|写文章|小说", text):
        return "写作"
    return ""


def published_courses(db) -> list[dict]:
    from app.content_repository import live

    return [
        dict(
            id=r.id,
            revision=r.revision,
            title=r.title,
            key=r.key,
            lesson=r.payload["lesson"],
            summary=r.payload["body"][:180],
        )
        for r in live(db, "article")
        if r.payload.get("lesson") in LESSONS
    ]


def task_lesson(
    courses: list[dict], goal: dict, name: str, first: str, phase: dict | None, sources: list
) -> dict | None:
    if goal.get("training"):
        return None
    pinned = {(s["id"], s["revision"]) for s in sources if s["kind"] == "article"}
    candidates = rank_lessons(courses, "", goal, {"next": {"name": name + " " + first}, "phase": phase})
    return next(
        (r for r in candidates if (r["id"], r["revision"]) in pinned),
        candidates[0] if candidates else None,
    )


def rank_lessons(candidates: list[dict], question: str, goal: dict, brief: dict) -> list[dict]:
    """Prefer explicit skill requests, then today's task, then the relevant phase."""
    row = brief.get("next") or {}
    current = row.get("name", "") + " " + row.get("first", "")
    phase = (brief.get("phase") or {}).get("title", "")
    focus = goal["title"] + " " + goal.get("outcome", "")
    track = (
        subject(question) or subject(goal["title"]) or subject(focus) or subject(current + " " + phase)
    )
    if track == "其他":
        return []

    def score(item):
        terms = item["tags"].lower().split()
        return sum(
            weight
            for text, weight in [(question, 100), (current, 15), (phase, 5), (focus, 1)]
            for term in terms
            if term in text.lower()
        )

    results = []
    for item in candidates:
        lesson = LESSONS.get(item.get("lesson"))
        if lesson and lesson["category"] == track:
            results.append((score(lesson), item))
    return [item for _, item in sorted(results, key=lambda pair: -pair[0])][:2]
