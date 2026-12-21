"""Opt-in acceptance run against Day100's loopback gateways and local models only.

Run from backend via uv run python ../scripts/verify_local_agent.py <step>.
setup registers + probes, activate updates the global routing policy, plan creates
an isolated synthetic account, finish accepts its plan and tests the review cycle.
No service secrets are printed. Credentials and trace samples stay in .local.
"""

import argparse
import json
import secrets
from datetime import date, timedelta
from pathlib import Path
from time import monotonic, sleep

import httpx

root = Path(__file__).resolve().parents[1] / ".local"
out = root / "ai"
out.mkdir(exist_ok=True)
admin = httpx.Client(base_url="http://127.0.0.1:8100/api/v1/admin/", timeout=200, trust_env=False)
app = httpx.Client(base_url="http://127.0.0.1:8102/api/v1/", timeout=40, trust_env=False)


def api(client, path, body=None, method=None):
    r = client.request(method or ("GET" if body is None else "POST"), path, json=body)
    if r.is_error:
        raise RuntimeError(f"{path} HTTP {r.status_code} [{r.headers.get('x-request-id', '')}]")
    return r.json()["data"]


def console():
    email, password = (root / "console.txt").read_text("utf-8-sig").splitlines()[:2]
    api(admin, "login", dict(email=email, password=password))
    return api(admin, "ai/config")


models = {
    "local-qwen": ("千问 3 · 4B", "qwen3-4b-instruct"),
    "local-deepseek": ("DeepSeek R1 · 1.5B", "deepseek-r1-1.5b"),
    "local-embedding": ("千问 Embedding · 0.6B", "qwen3-embedding"),
}


def registry(config):
    return {
        r["provider"]: r
        for r in config["models"]
        if r["provider"] in models and r["model"] == models[r["provider"]][1]
    }


def setup(cfg):
    for provider, (label, name) in models.items():
        emb = provider == "local-embedding"
        spec = dict(
            provider=provider,
            label=label,
            model=name,
            use="embedding" if emb else "chat",
            format="json_schema",
            timeout=165,
            max_tokens=2500,
            concurrency=2,
            temperature=0.1,
            input_price=0,
            output_price=0,
        )
        row = registry(cfg).get(provider) or api(admin, "ai/models", spec)
        for test in ["embedding"] if emb else ["connection", "structured", "tools"]:
            result = api(admin, f"ai/models/{row['id']}/test", dict(test=test, revision=row["revision"]))
            print(name, test, result["ok"], result["ms"], result["error"], flush=True)


def activate(cfg):
    selected = registry(cfg)
    chat, vec = selected["local-qwen"], selected["local-embedding"]
    assert all(chat["capabilities"].get(a) for a in ("connection", "structured", "tools"))
    assert vec["capabilities"]["embedding"]
    prior = cfg["policy"]
    if prior["routes"] or (prior["mode"] != "mock" and prior["default"] != chat["id"]):
        raise RuntimeError("已有其它路由，请在后台手动选择本机模型")
    data = prior | dict(
        mode="openai",
        default=chat["id"],
        embedding=vec["id"],
        context_chars=30000,
        timeout=810,
        token_budget=90000,
        daily_tokens=230000,
    )
    if prior != data:
        api(admin, "ai/routing", data, "PUT")
    print("selected", chat["model"], vec["model"])


def local_only(cfg):
    policy = cfg["policy"]
    assert policy["mode"] == "openai" and not policy["routes"]
    assert policy["default"] == registry(cfg)["local-qwen"]["id"]
    assert policy["embedding"] == registry(cfg)["local-embedding"]["id"]


def user(create=False):
    path = out / "login.txt"
    if create:
        if path.exists():
            raise RuntimeError("保留现有验收账号。使用 finish 继续该账号的流程。")
        email = "qa-local-" + secrets.token_hex(5) + "@example.com"
        password = secrets.token_urlsafe(20)
        auth = api(app, "auth/register", dict(email=email, password=password, name="本地模型验收"))
        path.write_text(email + "\n" + password + "\n", "utf-8")
    else:
        email, password = path.read_text("utf-8").splitlines()[:2]
        assert email.startswith("qa-local-") and email.endswith("@example.com")
        auth = api(app, "auth/login", dict(email=email, password=password))
    app.headers["Authorization"] = "Bearer " + auth["token"]
    profile = api(app, "me")
    assert not profile["demo"] and profile["mode"] == "openai"
    return date.fromisoformat(profile["today"])


def wait(run):
    until = monotonic() + 930
    seen = None
    while monotonic() < until:
        r = api(app, f"runs/{run['id']}")
        assert r["mode"] == "openai"
        mark = (r["id"], r["kind"], r["status"], r["node"], r["tokens"])
        if mark != seen:
            print(*mark, flush=True)
            seen = mark
        if r["status"] in ("WAITING_CONFIRMATION", "SUCCESS"):
            return r
        if r["status"] not in ("PENDING", "RUNNING"):
            raise RuntimeError(f"Check admin trace #{r['id']}")
        sleep(2)
    raise TimeoutError(run["id"])


def resume(r, answer=""):
    o = r["output"]
    assert r["status"] == "WAITING_CONFIRMATION" and o["gate"]
    assert not o.get("verdict", {}).get("blocked")
    assert o["type"] == ("clarify" if answer else "approve")
    return wait(
        api(
            app,
            f"runs/{r['id']}/resume",
            dict(answer=answer, version=o.get("base", 0), gate=o["gate"], accept=True),
        )
    )


def plan():
    today = user(create=True)
    goal = dict(
        start=str(today - timedelta(days=2)),
        title="Java 转型 AI 应用开发",
        level="三年 Java 开发经验",
        minutes=30,
        direction="编程开发",
        description="本地 Python 开发环境，每天可用 30 分钟，先练习 Python 语法和 HTTP 接口",
        resources="Python 3.12 和本地编辑器",
        outcome="独立开发一个可部署的 AI 问答 API",
    )
    r = wait(api(app, "goals", goal))
    if r["output"].get("type") == "clarify":
        r = resume(
            r,
            "每周七天每天有三十分钟，本机 Python 环境已准备好，成果是带测试的问答接口。其余按合理默认值。",
        )
    o = r["output"]
    assert o["type"] == "approve" and not o["verdict"]["blocked"]
    assert len(o["tasks"]) == 7 and o["tasks"][0]["sources"]
    assert any(e["detail"].get("origin") == "model" and e["detail"].get("sources") for e in r["events"])
    print("gate ready", r["id"], len(o["tasks"]), o["verdict"]["passed"], flush=True)


def room(gid):
    # Celery may start memory extraction or the scheduled rolling window after approval.
    sleep(2)
    for _ in range(90):
        pending = [r for r in api(app, f"runs?gid={gid}") if r["status"] in ("PENDING", "RUNNING")]
        if not pending:
            return
        sleep(2)
    raise TimeoutError("outstanding runs")


def finish():
    user()
    initial = next(r for r in api(app, "runs") if r["kind"] == "plan")
    gid = initial["goal_id"]
    goal = f"goals/{gid}"
    r = wait(initial)
    if r["status"] == "WAITING_CONFIRMATION":
        assert not api(app, goal)["plan"] and r["output"]["verdict"]["passed"]
        r = resume(r)
    assert r["output"]["version"] == 1
    data = api(app, goal)
    start = date.fromisoformat(data["goal"]["start"])
    done = []
    for d in range(2):
        chunk = api(app, goal + "/tasks?day=" + str(start + timedelta(days=d)))
        assert len(chunk) == 1 and chunk[0]["sources"]
        task = chunk[0]
        if task["status"] != "COMPLETED":
            api(
                app,
                f"tasks/{task['id']}",
                dict(
                    status="COMPLETED",
                    actual=18 + 2 * d,
                    revision=task["revision"],
                    note="本地验收数据，演示任务完成与复盘",
                ),
                "PATCH",
            )
        done.append(task["id"])
    assert len(set(done)) == 2
    room(gid)
    day = dict(nonce="acceptance-daily")
    daily = wait(api(app, goal + "/jobs/daily", day))
    assert daily["status"] == "SUCCESS" and api(app, goal + "/jobs/daily", day)["id"] == daily["id"]
    stats = api(app, goal)["week"]
    print("week", stats["done"], stats["actual"], daily["output"].get("generated"))
    assert stats["done"] == 2 and stats["actual"] == 38
    review = wait(
        api(
            app,
            goal + "/jobs/review",
            dict(
                nonce="acceptance-review",
                minutes=15,
                message="每天只剩15分钟，请把接下来一周调整为Python和HTTP接口小练习，保留原目标。",
            ),
        )
    )
    if review["status"] == "WAITING_CONFIRMATION":
        o = review["output"]
        assert o["base"] == 1 and o["diff"] and api(app, goal)["plan"]["number"] == 1
        assert len(o["tasks"]) == 7 and all(t["minutes"] <= 15 for t in o["tasks"])
        print("diff", o["diff"]["old_minutes"], o["diff"]["new_minutes"])
        review = resume(review)
    assert review["output"]["version"] == 2
    board = api(app, goal)
    assert board["plan"]["number"] == 2 and board["week"]["done"] == 2
    assert api(app, goal + "/versions/1")["number"] == 1
    room(gid)
    report(gid)


def report(gid):
    history = api(app, f"runs?gid={gid}")
    traces = []
    for r in reversed(history):
        trace = api(admin, f"ai/trace/{r['id']}")
        assert trace["mode"] == "openai"
        tools = [i for i in trace["events"] if i.get("origin") == "model"]
        calls = [i for i in trace["events"] if i["phase"] == "model"]
        actual = api(admin, f"ai/calls?rid={r['id']}&mode=openai&size=50")
        assert actual["total"] == len(calls)
        assert trace["tokens"] == sum(i["input_tokens"] + i["output_tokens"] for i in actual["items"])
        print(
            r["id"],
            r["kind"],
            r["status"],
            trace["active_ms"],
            trace["tokens"],
            len(calls),
            [(t["node"], t.get("count")) for t in tools],
        )
        traces.append(trace)
    assert any(
        t["kind"] == "plan" and any(e.get("origin") == "model" and e.get("sources") for e in t["events"])
        for t in traces
    )
    board = api(admin, "ai/dashboard?mode=openai")
    print("dashboard", board["count"], board["tokens"], board["p95"], board["errors"])
    (out / "live.json").write_text(
        json.dumps(dict(goal_id=gid, traces=traces, dashboard=board), ensure_ascii=False, indent=2),
        "utf-8",
    )


def assistant():
    user()
    gid = api(app, "goals")[0]["id"]
    question = "我今天训练到哪里了？按照我的学习计划，今天应该优先练哪个？"
    r = wait(api(app, f"goals/{gid}/jobs/assistant", dict(nonce="qa-progress", message=question)))
    assert r["output"]["answer"] and r["status"] == "SUCCESS"
    report(gid)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["setup", "activate", "plan", "finish", "assistant", "report"])
    step = parser.parse_args().step
    cfg = console()
    if step == "setup":
        setup(cfg)
    elif step == "activate":
        activate(cfg)
    else:
        local_only(cfg)
        if step == "plan":
            plan()
        elif step == "finish":
            finish()
        elif step == "assistant":
            assistant()
        else:
            user()
            report(api(app, "goals")[0]["id"])
