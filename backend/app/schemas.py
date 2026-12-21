from datetime import date
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]
Minutes = Annotated[int, Field(ge=0, le=720)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class TrainingPreferences(Strict):
    focus: Literal["全身均衡", "上肢", "下肢", "核心"] = "全身均衡"
    gear: Literal["徒手", "哑铃", "长弹力带"] = "徒手"
    frequency: Literal[2, 3] = 3
    standing_only: bool = False


class Prescription(Strict):
    exercise_revision: int = Field(1, ge=1)
    routine_key: str | None = None
    routine_revision: int | None = None
    exercise_id: str = Field(min_length=1, max_length=80)
    sets: int = Field(ge=1, le=3)
    target: int = Field(ge=1, le=600)
    rest: int = Field(ge=0, le=180)


class LogSet(Strict):
    exercise_id: str = Field(min_length=1, max_length=80)
    number: int = Field(ge=1, le=3)
    value: int = Field(ge=1, le=3600)
    kg: float | None = Field(default=None, gt=0, le=500)
    effort: Literal["轻松", "适中", "吃力"]
    actual: int | None = Field(default=None, ge=1, le=1440)
    revision: int = Field(ge=0)
    nonce: str = Field(min_length=8, max_length=80)


class GoalIn(Strict):
    title: str = Field(min_length=2, max_length=150)
    description: str = Field(default="", max_length=1500)
    direction: str = Field(min_length=1, max_length=80)
    level: str = Field(default="", max_length=300)
    outcome: str = Field(default="", max_length=500)
    minutes: int = Field(ge=5, le=720)
    resources: str = Field(default="", max_length=500)
    difficulties: str = Field(default="", max_length=500)
    start: date
    training: TrainingPreferences | None = None

    @model_validator(mode="after")
    def training_defaults(self) -> "GoalIn":
        if self.training is None and self.direction in {"健身", "健身训练", "运动健身", "健身运动"}:
            self.training = TrainingPreferences()
        return self


class Analysis(Strict):
    summary: Text
    ability: Text
    gap: Text
    difficulty: Text
    risks: Text
    success: Text
    outcome: Text
    questions: list[Text] = Field(max_length=4)


class Stage(Strict):
    title: Text
    first: int = Field(ge=1, le=100)
    last: int = Field(ge=1, le=100)
    criteria: Text
    milestone: Text


class Roadmap(Strict):
    phases: list[Stage] = Field(min_length=1, max_length=12)
    weeks: list[Text] = Field(min_length=15, max_length=15)

    @model_validator(mode="after")
    def contiguous(self) -> "Roadmap":
        cursor = 1
        for stage in self.phases:
            if stage.first != cursor or stage.last < stage.first:
                raise ValueError("阶段需连续且无重叠")
            cursor = stage.last + 1
        if cursor != 101:
            raise ValueError("路线图必须覆盖 100 天")
        return self


class Milestone(Strict):
    title: Text
    criteria: Text


class Outline(Strict):
    stages: list[Milestone] = Field(min_length=4, max_length=4)
    weeks: list[Text] = Field(min_length=15, max_length=15)

    def roadmap(self) -> Roadmap:
        # Week 15 contains only days 99 and 100.
        return Roadmap(
            weeks=self.weeks,
            phases=[
                Stage(
                    title=m.title,
                    first=start,
                    last=end,
                    criteria=m.criteria,
                    milestone=self.weeks[(end - 1) // 7],
                )
                for m, (start, end) in zip(
                    self.stages, ((1, 21), (22, 49), (50, 77), (78, 100)), strict=True
                )
            ],
        )


class Practice(Strict):
    title: Text
    drill: Text
    check: Text


class FirstWeek(Outline):
    days: list[Practice] = Field(min_length=1, max_length=7)


class Source(Strict):
    id: int = Field(gt=0)
    key: str
    kind: Literal["direction", "article", "exercise", "routine"]
    title: Text
    revision: int = Field(gt=0)
    summary: Text


class Item(Strict):
    day: date
    title: Text
    description: Text
    kind: Text
    priority: Literal["高", "中", "低"]
    minutes: int = Field(ge=1, le=720)
    steps: list[Text] = Field(min_length=1, max_length=8)
    sources: list[Source] = Field(default_factory=list, max_length=16)
    workout: list[Prescription] = Field(default_factory=list, max_length=8)
    criteria: Text


class Batch(Strict):
    tasks: list[Item] = Field(max_length=28)


class Verdict(Strict):
    passed: bool
    reason: Text


class Feedback(Strict):
    achievements: Text
    unfinished: Text
    problem: Text
    suggestion: Text


class Report(Strict):
    achievements: Text
    problems: Text
    causes: Text
    growth: Text
    focus: Text
    adjust: bool
    suggestion: Text


class Revision(Strict):
    reason: Text
    strategy: Text
    minutes: int = Field(ge=1, le=720)


class Summary(Strict):
    result: Text
    evidence: Text
    next_step: Text


Topic = Literal[
    "chat",
    "identity",
    "knowledge",
    "progress",
    "history",
    "week",
    "plan",
    "create",
    "adjust",
    "study",
    "fitness",
    "tutorial",
    "video",
    "memory",
    "clarify",
    "unsupported",
    "other",
    "safety",
    "profile",
    "review",
]


class Intent(Strict):
    scope: Literal["dialog", "draft", "account"] = "dialog"
    topic: Topic
    also: list[Topic] = Field(default_factory=list, max_length=2)
    recall: bool = False
    subject: str = Field(default="", max_length=100)
    when: Literal["today", "yesterday", "tomorrow", "last_session"]
    minutes: int | None = Field(default=None, ge=0, le=720)
    exercise: str = Field(default="", max_length=80)


Narration = Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=230)]


class LessonReview(Strict):
    finding: str = Field(min_length=1, max_length=300)
    factual: bool
    follows_assignment: bool
    consistent: bool
    complete: bool
    safe: bool


class LessonScript(Strict):
    goal: Narration
    prep: Narration
    concept: Narration
    demo: Narration
    detail: Narration
    mistake: Narration
    practice: Narration
    check: Narration


class Answer(Strict):
    answer: Text


class Extract(Strict):
    facts: list[Text] = Field(max_length=5)


class EditTask(Strict):
    status: Literal["PENDING", "IN_PROGRESS", "COMPLETED", "SKIPPED", "DEFERRED"] | None = None
    note: str | None = Field(default=None, max_length=1200)
    link: HttpUrl | None = None
    actual: int | None = Field(default=None, ge=0, le=1440)
    postponed_to: date | None = None
    revision: int = Field(ge=0)


class Diary(Strict):
    day: date
    recovery_revision: int | None = Field(default=None, ge=0)
    completed: Text
    actual: int = Field(ge=0, le=1440)
    difficulty: str = Field(default="", max_length=1000)
    achievement: str = Field(default="", max_length=1000)
    score: int = Field(ge=1, le=5)
    tomorrow: str = Field(default="", max_length=500)
    available: Minutes


class Decision(Strict):
    gate: str = Field(default="", max_length=128)
    accept: bool = True
    answer: str = Field(default="", max_length=1500)
    version: int = Field(ge=0, default=0)


class Command(Strict):
    conversation_id: int | None = Field(None, gt=0)
    message: str = Field(default="", max_length=1200)
    minutes: Minutes | None = None
    nonce: str = Field(default="", max_length=64)
