from io import BytesIO
from datetime import timedelta, date
import pytest
from PIL import Image

from app import models as m, content_repository as repo, content_types as types
from app.core.db import SessionLocal
from app.core.security import hasher
from test_flow import api
from test_training import ask, create, log
from conftest import signup

ROOT = "/admin/content/"


@pytest.fixture
def editor(user):
    with SessionLocal() as db:
        for role in ["admin", "operator"]:
            db.add(
                m.Staff(
                    name=role,
                    email=role + "@example.org",
                    role=role,
                    password_hash=hasher.hash("only-for-a-test"),
                )
            )
        db.commit()
    login(user, "admin")
    return user


def login(c, role):
    api(c, "/admin/login", {"email": role + "@example.org", "password": "only-for-a-test"})


def action(c, row, name, status=200):
    return api(
        c,
        ROOT + row["kind"] + "/batch",
        dict(action=name, items=[dict(id=row["id"], revision=row["revision"])]),
        status=status,
    )


def form(row, **fields):
    return (
        dict(title=row["title"], rank=row["rank"], payload=row["payload"], revision=row["revision"])
        | fields
    )


def find(c, kind, q):
    return api(c, ROOT + kind + "?q=" + q)["items"][0]


def test_initial_catalog_and_templates():
    with SessionLocal() as db:
        exercises = repo.catalog(db)
        assert len(exercises) == 36
        for kind, content_type in types.FORMATS.items():
            rows = repo.live(db, kind)
            assert rows
            for row in rows:
                content_type.model_validate(row.payload)
                if kind == "routine":
                    assert not repo.issues(row.payload, exercises)


def test_permissions_validation_and_batch(editor):
    c = editor
    path = ROOT + "exercise"
    squat = find(c, "exercise", "bodyweight-squat")
    assert squat["references"] > 0
    assert api(c, path + "?group=热身")["total"] > 2
    payload = squat["payload"]
    for patch in [
        {"frames": ["/etc/hosts"]},
        {"video": "javascript:alert(1)"},
        {"video": "https://www.nhs.uk@example.org/"},
        {"unit": "小时"},
        {"steps": []},
    ]:
        api(c, path, dict(title="练习", payload=payload | patch), status=422)
    api(
        c,
        path + "/batch",
        dict(action="offline", items=[dict(id=1, revision=1), dict(id=2, revision=999)]),
        status=409,
    )
    assert api(c, path + "/1")["state"] == "published"
    login(c, "operator")
    assert api(c, path)["total"] == 36
    api(c, path, dict(title="练习", payload=payload), status=403)
    api(c, path + "/1", form(squat), method="PUT", status=403)
    api(c, path + "/1?revision=1", method="DELETE", status=403)
    action(c, squat, "offline", 403)
    assert c.post("/api/v1/admin/media", content=b"none").status_code == 403
    api(c, "/admin/logout", {})
    api(c, path, status=401)


def test_release_and_recycle(editor):
    c = editor
    path = ROOT + "prompt"
    p = api(c, path, dict(title="测试提问", rank=1, payload=dict(scope="all")))
    entry = path + f"/{p['id']}"
    assert "测试提问" not in str(api(c, "/content"))
    edited = api(c, entry, form(p, title="发布测试"), "PUT")
    api(c, entry, form(p), "PUT", 409)
    action(c, edited, "publish")
    assert api(c, "/content")["prompt"][0]["title"] == "发布测试"
    api(c, entry + "?revision=3", method="DELETE", status=409)
    action(c, api(c, entry), "offline")
    assert "发布测试" not in str(api(c, "/content"))
    api(c, entry + "?revision=4", method="DELETE")
    assert api(c, path + "?state=deleted")["total"] == 1
    action(c, api(c, entry), "restore")
    old = api(c, entry + "/revert", dict(revision=6, source=1))
    assert old["title"] == "测试提问" and old["state"] == "draft"
    assert api(c, entry + "/history")["total"] == 7
    assert api(c, "/admin/audit")["items"][0]["action"] == "content_revert"


def test_live_plan_guides_and_withdrawal(editor):
    c = editor
    create(c)
    row = find(c, "exercise", "bodyweight-squat")
    b = api(c, "/goals/1/brief")
    tid = b["next"]["task_id"]
    assert b["rows"][2]["name"] == "徒手深蹲"
    path = ROOT + "exercise/" + str(row["id"])
    updated = api(c, path, form(row, title="测试蹲起"), "PUT")
    assert any(e["name"] == "测试蹲起" for e in api(c, "/exercises"))
    assert ask(c, "测试蹲起怎么做？")["exercise_id"] == row["key"]
    action(c, updated, "offline")
    api(c, path + "?revision=3", method="DELETE")
    assert row["key"] not in {e["id"] for e in api(c, "/exercises")}
    assert ask(c, "测试蹲起怎么做？")["exercise_id"] is None
    historical = f"/tasks/{tid}/exercises/bodyweight-squat"
    assert api(c, historical)["name"] == "徒手深蹲"
    for _ in range(3):
        b = api(c, f"/tasks/{tid}/sets", log(b))
    assert b["next"]["name"] == "徒手深蹲"
    assert api(c, "/goals/1/training")["history"][0]["rows"][2]["done"] == 1
    signup(c, "second@example.org")
    gid = create(c)
    assert all(r.get("exercise_id") != row["key"] for r in api(c, f"/goals/{gid}/brief")["rows"])
    api(c, historical, status=404)


def test_custom_routine_and_approval_guard(editor):
    c = editor
    route = ROOT + "exercise"
    base = find(c, "exercise", "bodyweight-squat")
    extra = api(c, route, dict(title="练习新版本", payload=base["payload"]))
    recipe = api(c, ROOT + "routine")["items"][0]
    data = form(
        recipe,
        title="定制组合",
        rank=1,
        revision=0,
        payload=recipe["payload"] | dict(moves=[extra["key"]]),
    )
    custom = api(c, ROOT + "routine", data)
    action(c, custom, "publish", 409)
    action(c, extra, "publish")
    action(c, custom, "publish")
    run = api(
        c,
        "/goals",
        dict(
            title="练习测试",
            direction="健身训练",
            level="入门",
            outcome="有记录",
            minutes=24,
            start=api(c, "/me")["today"],
        ),
    )
    t = run["output"]["tasks"][0]
    assert t["title"] == "定制组合" and t["workout"][2]["exercise_id"] == extra["key"]
    action(c, api(c, route + "/" + str(extra["id"])), "offline")
    result = api(c, f"/runs/{run['id']}/resume", {})
    assert result["status"] == "FAILED" and "训练内容已更新" in result["error"]
    assert not api(c, "/goals/1")["plan"]


def test_training_options_use_the_actual_schedule(editor):
    c = editor
    assert len(api(c, "/content/training")) == 48
    warmup = api(c, ROOT + "exercise/1")
    api(c, ROOT + "exercise/1", form(warmup, payload=warmup["payload"] | {"unit": "次"}), "PUT", 409)
    action(c, warmup, "offline")
    assert not api(c, "/content/training")
    action(c, api(c, ROOT + "exercise/1"), "publish")
    recipe = api(c, ROOT + "routine")["items"][0]
    action(c, recipe, "offline")
    assert len(api(c, "/content/training")) == 47
    assert recipe["title"] not in str(api(c, "/content/training"))


def test_replacement_is_atomic_and_preserves_history(editor):
    c = editor
    create(c)
    first = api(c, "/goals/1/brief")["rows"][0]
    source = find(c, "exercise", first["exercise_id"])
    path = ROOT + "exercise/" + str(source["id"])
    view = api(c, path + "/impact")
    assert len(view["routines"]) == 48

    def ref(item):
        return dict(id=item["id"], revision=item["revision"])

    target = view["candidates"][0]
    body = dict(revision=view["revision"], target=ref(target), routines=list(map(ref, view["routines"])))
    login(c, "operator")
    api(c, path + "/replace", body, status=403)
    login(c, "admin")
    api(c, path + "/replace", body | dict(routines=body["routines"][:-1]), status=409)
    duplicate = api(c, ROOT + "exercise/2")
    api(c, path + "/replace", body | dict(target=ref(duplicate)), status=409)
    assert api(c, path)["state"] == "published"
    recipe = ROOT + "routine/" + str(view["routines"][0]["id"])
    assert api(c, recipe)["revision"] == 1
    assert api(c, path + "/replace", body)["updated"] == 48
    assert api(c, path)["state"] == "offline"
    assert api(c, recipe + "/history")["items"][0]["action"] == "replace"
    new_key = api(c, ROOT + "exercise/" + str(target["id"]))["key"]
    assert api(c, recipe)["payload"]["warmups"][0] == new_key
    assert not api(c, path + "/impact")["routines"]
    assert api(c, "/goals/1/brief")["rows"][0] == first
    signup(c, "another@example.org")
    gid = create(c)
    assert api(c, f"/goals/{gid}/brief")["rows"][0]["exercise_id"] == new_key


def test_media_and_schedule(editor):
    c = editor
    assert c.post("/api/v1/admin/media", content=b"<svg/>").status_code == 422
    buf = BytesIO()
    Image.new("RGB", (48, 32)).save(buf, "PNG")
    response = c.post(
        "/api/v1/admin/media", content=buf.getvalue(), headers={"Content-Type": "image/png"}
    )
    assert response.status_code == 200
    photo = response.json()["data"]["path"]
    assert c.get(photo).status_code == 404
    assert c.get(photo.replace("/media/", "/admin/media/")).headers["content-type"] == "image/webp"
    article = api(
        c,
        ROOT + "article",
        dict(title="带图教程", payload=dict(category="指引", body="正文", cover=photo)),
    )
    action(c, article, "publish")
    assert c.get(photo).content[8:12] == b"WEBP"
    assert api(c, f"/content/articles/{article['id']}")["body"] == "正文"
    tomorrow = str(date.fromisoformat(api(c, "/me")["today"]) + timedelta(days=1))
    message = api(
        c,
        ROOT + "banner",
        dict(
            title="明日预告", payload=dict(body="明天可见", start=tomorrow, scope="all", target="/plan")
        ),
    )
    action(c, message, "publish")
    assert "明日预告" not in str(api(c, "/content"))
    assert api(c, ROOT + "direction")["total"] == 4
