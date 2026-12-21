"""Reviewed ids, local CC0 frames and authored Chinese instructions. URLs are not model output."""

import json
from pathlib import Path
from typing import Literal
from pydantic import BaseModel

FRAME_DATA = json.loads(Path(__file__).with_name("frames.json").read_text("utf8"))


class Exercise(BaseModel):
    id: str
    version: int = 1
    standing: bool = False
    name: str
    english: str
    group: str
    muscle: str
    gear: str
    unit: Literal["秒", "次"]
    steps: list[str]
    caution: str
    frames: list[str]
    demo: str | None
    clip: str = ""
    video: str
    video_title: str
    url: str


# Only the immutable frame manifest is shared with the CMS. Published data lives in SQL.
def find_exercise(message: str, ordered: list[str], catalog: dict[str, Exercise]) -> str | None:
    words = message.casefold()
    exact = [
        key
        for key, e in catalog.items()
        if e.name.casefold() in words or (e.english and e.english.casefold() in words)
    ]
    if exact:
        return max(exact, key=lambda key: len(catalog[key].name))
    for term in (
        "深蹲",
        "俯卧撑",
        "平板支撑",
        "臀桥",
        "划船",
        "弯举",
        "鸟狗",
        "死虫",
        "踏步",
        "侧步",
        "肩胛",
        "拉伸",
        "热身",
    ):
        if term in words:
            return next(
                (
                    k
                    for k in ordered + list(catalog)
                    if k in catalog and (term in catalog[k].name or term == catalog[k].group)
                ),
                None,
            )
    return None
