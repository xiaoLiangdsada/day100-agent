"""Typed boundaries for staff-authored App content, never interpreted as markup or model commands."""

import re
from datetime import date
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from app.fitness.catalog import FRAME_DATA
from app.lessons import LESSONS, MOVES

Kind = Literal["exercise", "routine", "direction", "prompt", "article", "banner"]
State = Literal["draft", "published", "offline", "deleted"]
Action = Literal["publish", "offline", "delete", "restore"]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Caption = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
Scope = Literal["all", "fitness", "general"]
PICTURE = re.compile(r"/api/v1/media/([a-f0-9]{32})")
FRAMES = {f"/movements/{key}/{name}.webp" for key, item in FRAME_DATA.items() for name in item["frames"]}
HOSTS = {
    "www.nhs.uk",
    "www.mayoclinic.org",
    "www.bilibili.com",
    "www.youtube.com",
    "youtu.be",
    "v.qq.com",
    "www.douyin.com",
    "mp.weixin.qq.com",
}


def checked_link(value: str | None) -> str | None:
    if not value:
        return value
    parts = urlsplit(value)
    if (
        len(value) > 600
        or parts.scheme != "https"
        or parts.netloc not in HOSTS
        or any(c.isspace() or ord(c) < 32 or c == "\\" for c in value)
    ):
        raise ValueError("请填写支持站点的 HTTPS 链接")
    return value


def checked_frame(value: str) -> str:
    if value not in FRAMES and not PICTURE.fullmatch(value):
        raise ValueError("请选择内置图解或上传图片")
    return value


class Fields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Movement(Fields):
    clip: str = ""

    @field_validator("clip")
    @classmethod
    def clip_key(cls, value: str) -> str:
        if value and value != "none" and value not in MOVES:
            raise ValueError("请选择内置动作视频")
        return value

    english: str = Field("", max_length=100)
    group: Label
    muscle: Label
    gear: Label
    standing: bool = False
    unit: Literal["次", "秒"]
    steps: list[Caption] = Field(min_length=1, max_length=8)
    caution: Caption
    frames: list[str] = Field(default_factory=list, max_length=5)
    video: str = ""
    video_title: str = Field("", max_length=80)
    demo: str | None = None
    url: str = ""
    _links = field_validator("video", "demo", "url")(checked_link)

    @field_validator("frames")
    @classmethod
    def images(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("分解图不能重复")
        return [checked_frame(item) for item in value]


class Routine(Fields):
    focus: Literal["全身均衡", "上肢", "下肢", "核心"]
    gear: Literal["徒手", "哑铃", "长弹力带"]
    variant: Literal["A", "B"]
    standing_only: bool
    warmups: list[Label] = Field(min_length=2, max_length=2)
    moves: list[Label] = Field(min_length=1, max_length=4)
    cooldown: Label

    @model_validator(mode="after")
    def distinct(self):
        if len(set(self.warmups + self.moves + [self.cooldown])) != len(self.moves) + 3:
            raise ValueError("热身、主训练和放松动作不能重复")
        return self


class Direction(Fields):
    icon: Literal["code", "write", "book", "fitness", "flag"]
    summary: Caption
    example: str = Field("", max_length=150)
    outcome: str = Field("", max_length=500)
    minutes: int | None = Field(None, ge=5, le=720)


class Prompt(Fields):
    scope: Scope


class Illustrated(Fields):
    cover: str = ""

    @field_validator("cover")
    @classmethod
    def image(cls, value: str) -> str:
        return checked_frame(value) if value else ""


class Article(Illustrated):
    lesson: str = ""

    @field_validator("lesson")
    @classmethod
    def lesson_key(cls, value: str) -> str:
        if value and value not in LESSONS:
            raise ValueError("请选择应用内微课")
        return value

    category: Label
    body: str = Field(min_length=1, max_length=6000)
    link: str = ""
    _url = field_validator("link")(checked_link)


class Banner(Illustrated):
    body: Caption
    target: Literal[
        "",
        "/create",
        "/plan",
        "/actions",
        "/review",
        "/assistant",
        "/training",
        "/training?tab=library",
        "/training?tab=learn",
        "/training?tab=history",
        "/settings",
    ]
    scope: Scope
    start: date | None = None
    end: date | None = None

    @model_validator(mode="after")
    def dates(self):
        if self.start and self.end and self.end < self.start:
            raise ValueError("结束日期不能早于开始日期")
        return self


FORMATS = {
    "exercise": Movement,
    "routine": Routine,
    "direction": Direction,
    "article": Article,
    "banner": Banner,
    "prompt": Prompt,
}


class Edit(Fields):
    title: Label
    rank: int = Field(100, ge=0, le=9999)
    payload: dict
    revision: int = Field(0, ge=0, le=2147483647)


class Reference(Fields):
    id: int = Field(ge=1, le=2147483647)
    revision: int = Field(ge=1, le=2147483647)


class Batch(Fields):
    action: Action
    items: list[Reference] = Field(min_length=1, max_length=50)

    @field_validator("items")
    @classmethod
    def unique(cls, items: list[Reference]) -> list[Reference]:
        if len({item.id for item in items}) != len(items):
            raise ValueError("重复选择")
        return items


class Replacement(Fields):
    revision: int = Field(ge=1, le=2147483647)
    target: Reference
    routines: list[Reference] = Field(min_length=1, max_length=500)


class Revert(Fields):
    revision: int = Field(ge=1, le=2147483647)
    source: int = Field(ge=1, le=2147483647)
