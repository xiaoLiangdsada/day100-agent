"""Read-only scoring of the two synthetic QA accounts. No model requests."""

from datetime import date, timedelta
import json
from pathlib import Path
import sys

import verify_local_agent as v
import verify_phone_agent as phone

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.agents.evaluation import measure


def score():
    v.local_only(v.console())
    v.user()
    live = json.loads((v.out / "live.json").read_text("utf-8"))
    gid = live["goal_id"]
    goal = v.api(v.app, f"goals/{gid}")["goal"]
    fitness = bool(goal.get("training"))
    catalog = {}
    # Check the currently available release, intentionally flagging later withdrawals.
    for kind in ["direction", "article"] + (["exercise", "routine"] if fitness else []):
        page = 1
        while True:
            data = v.api(v.admin, f"content/{kind}?size=50&page={page}")
            for row in data["items"]:
                if row["state"] == "published":
                    catalog[row["id"]] = (row["key"], row["revision"], row["title"])
            if data["total"] <= page * 50:
                break
            page += 1
    cases = json.loads(
        (Path(__file__).resolve().parents[1] / "backend/evaluations/cases.json").read_text("utf8")
    )
    topics = next(case["keywords"] for case in cases if case["id"] == ("fitness" if fitness else "java"))
    results = []
    for run in live["traces"]:
        if run["kind"] not in ("plan", "review") or not run["summary"].get("version"):
            continue
        number = run["summary"]["version"]
        doc = v.api(v.app, f"goals/{gid}/versions/{number}")["document"]
        first = date.fromisoformat(goal["start"])
        if number == 2:
            first += timedelta(days=3)
        limits = {
            str(first + timedelta(days=i)): 15 if number == 2 else goal["minutes"] for i in range(7)
        }
        metrics = measure(
            {k: doc[k] for k in ("phases", "weeks")}, doc["tasks"], limits, catalog, topics, run
        )
        results.append(dict(run_id=run["id"], version=number, **metrics))
        print("fitness" if fitness else "java", run["id"], metrics)
        assert all(
            metrics[k]
            for k in (
                "schema",
                "continuous",
                "within_limits",
                "actionable",
                "references",
                "unique",
                "topics",
                "reference_count",
            )
        )
        assert metrics["days"] == 7 and metrics["mode"] == "openai"
    assert len(results) == (1 if fitness else 2)
    (v.out / "evaluation.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), "utf-8")


if __name__ == "__main__":
    score()
    if (v.root / "phone/ai/live.json").exists():
        phone.connect()
        score()
