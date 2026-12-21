"""Independent, deterministic checks for proposed or persisted plans.

No model grading and no storage of member content. A matching keyword only
signals topical overlap. Human reviewers assess actual relevance and difficulty.
"""

from collections import Counter
from pydantic import ValidationError
from app.schemas import Roadmap, Batch
from app.services.plans import validate


def measure(
    road: dict,
    tasks: list[dict],
    limits: dict[str, int],
    known: dict[int, tuple[str, int, str]],
    keywords: list[str],
    trace: dict,
) -> dict:
    result = dict(
        schema=False,
        continuous=False,
        within_limits=False,
        actionable=False,
        references=False,
        unique=False,
        topics=[],
        review="pending",
        tokens=trace["tokens"],
        active_ms=trace["active_ms"],
        mode=trace["mode"],
    )
    try:
        items = Batch.model_validate({"tasks": tasks}).tasks
        phases = Roadmap.model_validate(road)
    except ValidationError:
        return result
    result["schema"] = True
    result["continuous"] = phases.phases[0].first == 1 and phases.phases[-1].last == 100
    result["actionable"] = bool(items) and all(t.criteria and t.steps and t.description for t in items)
    counts = Counter((t.day, t.title.casefold()) for t in items)
    result["unique"] = all(n == 1 for n in counts.values())
    result["duplicate_titles"] = len(items) - len({t.title.casefold() for t in items})
    result["actions"] = len(items)
    result["days"] = len({t.day for t in items})
    result["minutes"] = sum(t.minutes for t in items)
    result["reference_count"] = sum(len(t.sources) for t in items)
    result["references"] = all(
        all(known.get(r.id) == (r.key, r.revision, r.title) and r.summary for r in t.sources)
        and all(
            any((r.key, r.revision) == (p.exercise_id, p.exercise_revision) for r in t.sources)
            and (
                not p.routine_key
                or any((r.key, r.revision) == (p.routine_key, p.routine_revision) for r in t.sources)
            )
            for p in t.workout
        )
        for t in items
    )
    topic = " ".join(
        [
            *phases.weeks,
            *(p.title for p in phases.phases),
            *(t.title + " " + t.description for t in items),
        ]
    ).casefold()
    result["topics"] = [kw for kw in keywords if kw.casefold() in topic]
    try:
        validate(tasks, limits)
    except ValueError:
        return result
    result["within_limits"] = True
    return result
