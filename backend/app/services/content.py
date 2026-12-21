"""Publishing, optimistic edits, recovery and read-only access to content snapshots."""

from io import BytesIO
from uuid import uuid4
from fastapi import HTTPException
from pydantic import ValidationError
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as m, content_repository as repo, content_types as s
from app.core.db import now
from app.core.staff import audit

TRANSITIONS = {
    "publish": ({"offline", "draft"}, "published"),
    "offline": ({"published"}, "offline"),
    "delete": ({"offline", "draft"}, "deleted"),
    "restore": ({"deleted"}, "draft"),
}


def check_revision(row: m.Content, version: int) -> None:
    if row.revision != version:
        raise HTTPException(409, "内容已被其他人修改，请刷新后再操作")


def validate(db: Session, row: m.Content) -> None:
    try:
        data = s.FORMATS[row.kind].model_validate(row.payload)
    except ValidationError as exc:
        error = exc.errors()[0]
        message = error["msg"].removeprefix("Value error, ")
        if message.isascii():
            message = "请核对必填项、字数、动作数量和选项"
        raise HTTPException(422, message) from None
    row.payload = data.model_dump(mode="json")
    if isinstance(data, s.Movement) and row.state == "published":
        exercise = repo.exercise(row)
        for recipe in repo.referencing(db, row.key):
            error = repo.invalid_slot(row.key, recipe.payload, exercise)
            if error:
                raise HTTPException(409, error + f"，请先调整「{recipe.title}」或替换后下架")
    if isinstance(data, s.Direction):
        if row.title == "自定义" or (
            row.title in {"健身", "健身训练", "运动健身", "健身运动"} and data.icon != "fitness"
        ):
            raise HTTPException(422, "请更换保留方向名或将其设为健身类型")
    if isinstance(data, s.Routine):
        keys = repo.slots(row.payload)
        existing = set(
            db.scalars(
                select(m.Content.key).where(m.Content.kind == "exercise", m.Content.key.in_(keys))
            )
        )
        if set(keys) != existing:
            raise HTTPException(422, "训练模板中包含不存在的动作")
        if row.state == "published":
            errors = repo.issues(row.payload, repo.catalog(db))
            if errors:
                raise HTTPException(409, "；".join(errors))
    if row.state == "published" and row.kind in ("exercise", "direction", "prompt"):
        duplicate = db.scalar(
            select(m.Content.id).where(
                m.Content.kind == row.kind,
                m.Content.state == "published",
                m.Content.title == row.title,
                m.Content.id != row.id,
            )
        )
        if duplicate:
            raise HTTPException(409, "同名内容已经上架，请更换名称")
    pictures = row.payload.get("frames", []) + [row.payload.get("cover", "")]
    for path in pictures:
        ref = s.PICTURE.fullmatch(path)
        if not ref:
            continue
        pic = db.scalar(select(m.Picture).where(m.Picture.token == ref[1]))
        if not pic:
            raise HTTPException(422, "这张图片不存在，请重新上传")
        if row.state == "published":
            pic.released = True


def record(db: Session, row: m.Content, actor: m.Staff, action: str) -> None:
    row.updated_at = now()
    row.updated_by = actor.id
    db.flush()
    db.add(
        m.ContentRevision(
            key=row.key,
            revision=row.revision,
            action=action,
            staff_id=actor.id,
            state=row.state,
            rank=row.rank,
            title=row.title,
            payload=row.payload,
        )
    )
    audit(db, actor, "content_" + action, row.id)


def save(db: Session, actor: m.Staff, kind: s.Kind, body: s.Edit, ident: int | None = None) -> dict:
    repo.lock_edits(db)
    if ident is not None:
        row = repo.item(db, kind, ident, lock=True)
        check_revision(row, body.revision)
        if row.state == "deleted":
            raise HTTPException(409, "请先从回收站恢复")
        row.revision += 1
    else:
        if body.revision != 0:
            raise HTTPException(422, "新内容不能指定已有版本")
        row = m.Content(key=kind + "-" + uuid4().hex, kind=kind, state="draft", revision=1)
    row.title, row.rank, row.payload = body.title, body.rank, body.payload
    with db.no_autoflush:
        validate(db, row)
    db.add(row)
    record(db, row, actor, "edit" if ident else "create")
    db.commit()
    return repo.staff_view(row, actor.name)


def transition(db: Session, actor: m.Staff, kind: s.Kind, batch: s.Batch) -> dict:
    repo.lock_edits(db)
    allowed, target = TRANSITIONS[batch.action]
    for ref in sorted(batch.items, key=lambda r: r.id):
        row = repo.item(db, kind, ref.id, lock=True)
        check_revision(row, ref.revision)
        if row.state not in allowed:
            raise HTTPException(409, "当前状态无法执行该操作，请先下架已发布的内容或刷新列表")
        row.revision += 1
        row.state = target
        if target == "published":
            with db.no_autoflush:
                validate(db, row)
        record(db, row, actor, batch.action)
    db.commit()
    return dict(updated=len(batch.items), state=target)


def revert(db: Session, actor: m.Staff, kind: s.Kind, ident: int, body: s.Revert) -> dict:
    repo.lock_edits(db)
    row = repo.item(db, kind, ident, lock=True)
    check_revision(row, body.revision)
    if row.state not in ("draft", "offline"):
        raise HTTPException(409, "请先下架内容或从回收站恢复")
    source = db.scalar(
        select(m.ContentRevision).where(
            m.ContentRevision.key == row.key, m.ContentRevision.revision == body.source
        )
    )
    if not source or source.revision >= row.revision:
        raise HTTPException(404, "未找到历史版本")
    row.title, row.rank, row.payload = source.title, source.rank, source.payload
    row.revision += 1
    row.state = "draft"
    validate(db, row)
    record(db, row, actor, "revert")
    db.commit()
    return repo.staff_view(row, actor.name)


def replace(db: Session, actor: m.Staff, ident: int, body: s.Replacement) -> dict:
    repo.lock_edits(db)
    original = repo.item(db, "exercise", ident)
    target = repo.item(db, "exercise", body.target.id)
    check_revision(original, body.revision)
    check_revision(target, body.target.revision)
    routines = repo.referencing(db, original.key)
    expected = sorted((r.id, r.revision) for r in body.routines)
    if original.state != "published" or sorted((r.id, r.revision) for r in routines) != expected:
        raise HTTPException(409, "动作或模板引用已变化，请刷新后重新核对")
    if not repo.compatible(original, target, routines, repo.catalog(db)):
        raise HTTPException(409, "替代动作不能用于全部模板，请核对分类、计量、姿势、器械和重复项")
    for recipe in routines:
        recipe.payload = repo.substituted(recipe.payload, original.key, target.key)
        recipe.revision += 1
        record(db, recipe, actor, "replace")
    original.state = "offline"
    original.revision += 1
    record(db, original, actor, "offline")
    db.commit()
    return dict(updated=len(routines), state="offline")


def upload(db: Session, actor: m.Staff, raw: bytes) -> dict:
    if not raw or len(raw) > 2097152:
        raise HTTPException(413, "单张图片不能超过 2 MB")
    buffer = BytesIO()
    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as img:
            if img.width * img.height > 12_000_000 or getattr(img, "is_animated", False):
                raise HTTPException(422, "请上传不超过 1200 万像素的静态图片")
            img = ImageOps.exif_transpose(img)
            img.thumbnail((1200, 1200))
            img.convert("RGBA").save(buffer, format="WEBP", quality=85)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError):
        raise HTTPException(422, "请上传有效的 JPG、PNG 或 WebP 图片") from None
    picture = m.Picture(token=uuid4().hex, data=buffer.getvalue(), staff_id=actor.id)
    db.add(picture)
    db.flush()
    audit(db, actor, "content_upload", picture.id)
    db.commit()
    return dict(path="/api/v1/media/" + picture.token)
