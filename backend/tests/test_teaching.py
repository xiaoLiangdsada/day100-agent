"""Lifecycle tests use a stub encoder. Real container probes are documented separately."""

import pytest
from app.teaching import author, video
from app.services import jobs
from app.llm.gateway import ModelError
from test_flow import api
from conftest import signup
from test_admin import accounts, staff  # noqa: F401


@pytest.fixture
def media(monkeypatch, tmp_path):
    monkeypatch.setattr(video, "ROOT", tmp_path)

    def fake(self, dest, f, chapters, notify):
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "course.mp4").write_bytes(b"test-media-bytes")
        for n, c in enumerate(chapters):
            c.update(start=n, end=n + 1)
        notify("QUALITY_CHECKING", 95)
        return {"decoded": True}, 8

    monkeypatch.setattr(video.VideoGateway, "render", fake)
    return fake


def test_personalization_and_isolation(user, media):
    body = dict(topic="Python 装饰器", level="学过 Java")
    first = api(user, "/teaching", body)
    assert first["state"] == "SUCCESS" and first["quality"]["code_verified"]
    assert first["chapters"][4]["visual"] == "start\nHi Lin"
    assert api(user, "/teaching", body)["reused"] is True
    changed = api(user, "/teaching", body | {"level": "入门"})
    assert changed["id"] != first["id"] and changed["chapters"][0] != first["chapters"][0]
    path = f"/teaching/{first['id']}"
    data = user.get("/api/v1" + path + "/video", headers={"Range": "bytes=0-3"})
    assert (
        data.status_code == 206
        and data.content == b"test"
        and "no-store" in data.headers["Cache-Control"]
    )
    question = dict(chapter=3, message="解释这一步", seconds=2.1)
    reply = api(user, path + "/ask", question)
    assert reply["status"] == "SUCCESS" and reply["output"]["source"] == "当前课程与播放位置"
    assert len(api(user, "/teaching")) == 2
    api(user, path + "/ask", question | dict(chapter=9), status=422)
    api(user, path + "/ask", question | dict(seconds=200), status=409)
    api(user, path + "/feedback", dict(category="error", text="讲解过快"))
    signup(user, "course2@example.org")
    for url in (path, path + "/video"):
        api(user, url, status=404)
    api(user, path + "/ask", question, status=404)
    assert not api(user, "/teaching")
    assert api(user, "/teaching", body)["id"] != first["id"]


def test_cancel_and_reject(user, monkeypatch):
    monkeypatch.setattr(jobs, "dispatch", lambda _: None)
    x = api(user, "/teaching", dict(topic="基础词汇"))
    assert x["state"] == "WAITING"
    url = f"/teaching/{x['id']}"
    assert api(user, url + "/cancel", {})["state"] == "CANCELLED"
    assert api(user, url + "/retry", {})["id"] != x["id"]
    api(user, "/teaching", dict(task_id=12345), status=404)
    api(user, "/teaching", dict(topic="python 随意执行"), status=422)
    api(user, "/teaching", dict(exercise_id="../../private"), status=422)
    api(user, "/teaching", dict(topic="术后伤病处方"), status=422)


def test_resume(user, monkeypatch, media):
    def failed(*a):
        raise ModelError("模拟渲染失败")

    monkeypatch.setattr(video.VideoGateway, "render", failed)
    x = api(user, "/teaching", dict(topic="英语介词"))
    assert x["state"] == "FAILED" and len(x["chapters"]) == 8
    monkeypatch.setattr(author, "draft", lambda *a: pytest.fail("unexpected second call"))
    monkeypatch.setattr(video.VideoGateway, "render", media)
    url = f"/teaching/{x['id']}"
    retry = api(user, url + "/retry", {})
    assert retry["id"] == x["id"] and retry["state"] == "SUCCESS"


def test_moderation(accounts, media):  # noqa: F811
    c = accounts
    x = api(c, "/teaching", dict(exercise_id="push-up"))
    assert x["review"] == "pending" and not x["chapters"]
    url = f"/teaching/{x['id']}"
    api(c, url + "/video", status=404)
    staff(c, "operator")
    assert "chapters" not in api(c, "/admin/teaching")[0]
    api(c, "/admin" + url + "/approve", {}, status=403)
    api(c, "/admin" + url + "/preview", status=403)
    staff(c, "admin")
    api(c, "/admin" + url + "/approve", {}, status=409)
    assert c.get("/api/v1/admin" + url + "/preview").status_code == 200
    path = "/admin/teaching-assets/push-up"
    apply = dict(license="Test only", revision=1, status="approved")
    api(c, path, apply, "PUT")
    api(c, path, apply, "PUT", 409)
    api(c, "/admin" + url + "/approve", {})
    assert api(c, url)["playable"]
    api(c, path, apply | dict(revision=2, status="offline"), "PUT")
    api(c, url + "/video", status=404)
    api(c, "/admin" + url + "/withdraw", {})
    assert api(c, url)["review"] == "withdrawn"


def test_intro_reviewed_facts_and_confirmation(user, media):
    req = dict(topic="英语口语：第一次自我介绍", level="零基础", preference="与同学练习")
    c = api(user, "/teaching", req)
    assert c["state"] == "SUCCESS"
    assert c["quality"]["source"] == "reviewed_dialogue"
    assert "My name is Lin" in c["chapters"][3]["text"]
    assert "同学" in c["chapters"][6]["text"]
    assert "Nice to meet you" in c["chapters"][4]["text"]
    assert api(user, "/teaching", dict(topic="俯卧撑"))["review"] == "pending"


def test_validated_examples():
    for key, expected in (("decorator", "start\nHi Lin"), ("variables", "Lin 85")):
        assert author.verify_code(key)[1] == expected
    with pytest.raises(KeyError):
        author.verify_code("arbitrary")


def test_lesson_review_and_correction(monkeypatch):
    inputs = []

    def draft(_, request):
        inputs.append(request)
        return [{"text": "简短的例子" + str(i), "title": str(i)} for i in range(8)]

    answers = iter([False, True])

    def judge(*a):
        return dict(
            finding="请按相同方向纠错",
            factual=True,
            consistent=next(answers),
            complete=True,
            safe=True,
            follows_assignment=True,
        )

    monkeypatch.setattr(author, "draft", draft)
    monkeypatch.setattr(author.gateway, "generate", judge)
    _, report = author.checked_script(1, dict(topic="练习", level="入门"), False, lambda *a: None)
    assert report["corrections"] == 1 and inputs[1]["revision_request"] == "请按相同方向纠错"
    monkeypatch.setattr(
        author.gateway,
        "generate",
        lambda *a: dict(
            finding="安全风险",
            safe=False,
            complete=True,
            follows_assignment=True,
            factual=True,
            consistent=True,
        ),
    )
    with pytest.raises(ModelError, match="安全审核"):
        author.checked_script(1, dict(topic="演示"), False, lambda *a: None)


def test_bilingual_assessment_cannot_override_hidden_answer():
    req = dict(topic="词汇回忆", preference="遮住英文看中文提示尝试说出答案")
    good = [dict(text="看到中文提示后说出英文单词。")]
    wrong = [dict(text="遮住英文，独立说出单词的中文，随后核对。")]
    assert not author.direction_conflict(req, good)
    assert author.direction_conflict(req, wrong)
    assert author.direction_conflict(dict(preference="用卡片盖住汉语后复习"), good)
    assert not author.direction_conflict(dict(topic="自我介绍"), good)


def test_scoped_player_session(user, media):
    c = user
    rid = api(c, "/teaching", dict(topic="英语入门"))["id"]
    path = f"/api/v1/auth/media/{rid}"
    assert c.get(path).status_code == 401
    api(c, f"/teaching/{rid}/playback", {})
    cookie = c.cookies.get("day_course")
    from app.core.security import verified_user_id

    assert not verified_user_id(cookie)
    c.headers.pop("Authorization")
    assert c.head(path).status_code == 200
    r = c.get(path, headers={"Range": "bytes=2-6"})
    assert r.status_code == 206 and r.content == b"st-me" and r.headers["cache-control"] == "no-store"
    assert c.get(path + "0").status_code == 401
    assert c.post("/api/v1/auth/refresh").status_code == 200
    assert c.get(path).status_code == 200
    assert c.post("/api/v1/auth/logout").status_code == 200
    assert c.get(path).status_code == 401
    signup(c, "another.student@example.org")
    assert c.get(path).status_code == 401


def test_legacy_video_engine_without_cookies(user, media):
    from app.core.security import native_playback_store, verified_user_id
    from app.core.db import SessionLocal
    from fastapi import HTTPException

    c = user
    rid = api(c, "/teaching", dict(topic="问候"))["id"]
    path = f"/auth/media/{rid}"
    api(c, path + "/native", {}, status=401)
    api(c, f"/teaching/{rid}/playback", {})
    sig = api(c, path + "/native", {})["play"]
    assert not verified_user_id(sig)
    saved = c.cookies.get("day_refresh")
    c.cookies.clear()
    c.headers.pop("Authorization")
    url = "/api/v1" + path + "?play=" + sig
    assert c.get(url, headers={"Range": "bytes=0-1"}).status_code == 206
    assert c.get(url + "tampered").status_code == 401
    assert c.get(url.replace(f"/{rid}?", f"/{rid + 1}?")).status_code == 401
    with SessionLocal() as db, pytest.raises(HTTPException):
        native_playback_store(db, rid, sig, "another-network", "")
    signup(c, "other.viewer@example.org")
    assert c.get(url).status_code == 401
    c.cookies.clear()
    assert c.post("/api/v1/auth/logout", headers={"cookie": "day_refresh=" + saved}).status_code == 200
    assert c.get(url).status_code == 401
