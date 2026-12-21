"""Bound history by complete turns and keep data separate from instructions."""

import json
from app.services.events import emit

BUDGETS = {"history": 2400, "summary": 1150, "memory": 720, "tools": 3100, "knowledge": 1000}
GROUP = {
    "conversation": "history",
    "summary": "summary",
    "memory": "memory",
    "facts": "tools",
    "knowledge": "knowledge",
}


def size(x) -> int:
    # Conservative UTF-8 byte upper bound for byte-fallback tokenizers.
    return len(json.dumps(x, ensure_ascii=False, default=str, separators=(",", ":")).encode())


def fit(context: dict, policy: dict) -> dict:
    result = dict(context)
    for key, group in GROUP.items():
        val = context.get(key)
        cap = max(128, min(12000, policy.get("context_budgets", {}).get(group, BUDGETS[group])))
        if isinstance(val, list):
            kept = []
            for t in reversed(val):
                if size([t] + kept) <= cap:
                    kept.insert(0, t)
                elif key == "conversation":
                    break
            if key == "summary" and val and val[0] not in kept:
                while kept and size([val[0]] + kept) > cap:
                    kept.pop(0)
                if size([val[0]] + kept) <= cap:
                    kept.insert(0, val[0])
            result[key] = kept
        elif key == "facts" and isinstance(val, dict) and size(val) > cap:
            f = dict(val)
            if "brief" in f:
                b = dict(f["brief"])
                b["rows"] = [
                    {
                        k: r.get(k)
                        for k in (
                            "name",
                            "status",
                            "minutes",
                            "sets",
                            "done",
                            "target",
                            "unit",
                            "records",
                            "actual",
                        )
                        if k in r
                    }
                    for r in b["rows"][:8]
                ]
                if b.get("next"):
                    b["next"] = {k: v for k, v in b["next"].items() if k not in ("lesson", "sources")}
                    if "records" in b["next"]:
                        b["next"]["records"] = b["next"]["records"][-2:]
                f["brief"] = b
            for k in ("lesson", "milestones", "recent_difficulties", "previous", "training"):
                if size(f) > cap and not (
                    k == "previous" and context.get("intent", {}).get("topic") == "week"
                ):
                    f.pop(k, None)
            result[key] = f
    return result


def record(rid: int, node: str, context: dict, window: int, cap: int):
    weights = {group: size(context[k]) if context.get(k) else 0 for k, group in GROUP.items()}
    weights["input"] = size({k: v for k, v in context.items() if k not in GROUP})
    emit(
        rid,
        "Context",
        "已按需组装上下文",
        detail={
            "phase": "context",
            "parent": node,
            "token_upper_bounds": weights,
            "window": window,
            "max_output": cap,
        },
    )


def window(spec: dict) -> int:
    configured = spec.get("context_window", 12288)
    return min(
        configured, {"local-qwen": 12288, "local-deepseek": 4096}.get(spec["provider"], configured)
    )
