"""Produce teachable, versioned chapters. Model text never becomes executable code."""

import os
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from app import schemas as s
from app.llm import gateway

VERSION = "course-3.6"
TITLES = [
    "学习目标",
    "准备工作",
    "关键原理",
    "操作示范",
    "拆解细节",
    "易错与修正",
    "独立练习",
    "总结与验收",
]
CODE = """def logged(fn):
    def call(name):
        print('start')
        return fn(name)
    return call

@logged
def greet(name):
    return 'Hi ' + name

print(greet('Lin'))"""
VARIABLES = """name = 'Lin'
score = 80
bonus = 5
total = score + bonus
print(name, total)"""


def verify_code(key: str) -> tuple[str, str]:
    # No interpolation or user code. Execute only immutable, reviewed, pure examples
    # in a fresh isolated non-login Python interpreter in the application container.
    source, expected = {"decorator": (CODE, "start\nHi Lin"), "variables": (VARIABLES, "Lin 85")}[key]
    # Inspect the captured cell as well as stdout, with trusted source only.
    probe = source
    if key == "decorator":
        probe += "\nassert greet.__code__.co_freevars == ('fn',)\nassert greet.__closure__[0].cell_contents.__name__ == 'greet'"
    with TemporaryDirectory() as wd:
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", probe],
            cwd=wd,
            env={k: os.environ[k] for k in ("SystemRoot",) if k in os.environ},
            capture_output=True,
            text=True,
            timeout=4,
            check=True,
            stdin=subprocess.DEVNULL,
        )
    if result.stdout.strip() != expected or result.stderr:
        raise gateway.ModelError("示例输出校验失败")
    return source, expected


def skeleton(f: dict) -> list[str]:
    level = f["level"] or "当前水平"
    title = f["topic"]
    return [
        f"从{level}出发，今天学习{title}。",
        "准备纸笔，先列出一个不明白的问题。",
        "先分清概念的输入和结果，找出中间发生的变化。",
        "选一个具体例子，从已知条件开始逐步推演。",
        "每做一步都解释原因，再与自己的预期比较。",
        "只看示例容易产生已经掌握的错觉，先盖住提示再试。",
        "换一个条件独立练习，并写下卡住的地方。",
        "能独立完成并向别人解释每个步骤，才算完成。",
    ]


def intro_lesson(f: dict) -> bool:
    return "自我介绍" in f["topic"] and bool(re.search("英语|英文|English", f["topic"], re.I))


def conversation(f: dict, goal: str) -> list[str]:
    """Reviewed dialogue pairs keep question and answer together across all renderings."""
    partner = bool(re.search("同学|同伴|对话|搭档", f.get("preference", "")))
    name = "Lin"
    match = re.search(r"my name is ([a-z]{2,12})\b", f.get("preference", ""), re.I)
    if match and match[1].lower() in ("lin", "alex", "sam", "tom", "lily"):
        name = match[1].title()
    peer = "Sam" if name != "Sam" else "Alex"
    focus = (
        goal
        if len(goal) <= 52 and not re.search("[a-zA-Z]|语法|时态|链接", goal)
        else "初次见面时，用两三句话问好、介绍自己、认识对方。"
    )
    return [
        focus,
        f"今天从{f['level']}开始。准备两张姓名卡，分别写上 {name} 和 {peer}。先听一轮，再换角色。",
        f"My name is {name}. 意思是我叫{name}。这里的主语是我的名字，用 is 连接后面的姓名。",
        f"第一位同学先问，Hello, what's your name? 第二位回答，My name is {name}. And you? 再听第一位回答，I'm {peer}.",
        "知道对方的名字后，说 Nice to meet you. 表示很高兴见到你。对方可以回答 Nice to meet you, too.",
        f"注意两种表达。My name 后面要用 is。以 I 开头则说 I am {name}. 也可以缩写成 I'm {name}.",
        ("与同学各抽一张卡，" if partner else "自己轮流扮演两个角色，")
        + f"用{min(5, max(1, f['minutes'] // 3))}分钟练习。第一轮照读，第二轮换掉姓名，遮住字幕再问答。",
        "听到 What's your name? 能独立报出姓名，再主动问对方名字。最后用一句见面问候结束对话，录下来检查是否漏词。",
    ]


def draft(rid: int, f: dict) -> list[dict]:
    default = skeleton(f)
    if f["example"]:
        code, output = verify_code(f["example"])
        f = f | dict(verified_example={"code": code, "stdout": output})
    raw = gateway.generate(
        rid,
        "Teaching",
        f,
        s.LessonScript,
        lambda: dict(zip(s.LessonScript.model_fields, default, strict=True)),
    )
    parts = [raw[key] for key in s.LessonScript.model_fields]
    titles = TITLES.copy()
    visuals = [None] * 8
    if intro_lesson(f):
        parts = conversation(f, parts[0])
        titles = [
            "初次见面",
            "两张姓名卡",
            "说出姓名",
            "听一遍对话",
            "礼貌回应",
            "两种句型",
            "交换角色",
            "录音自测",
        ]
    if f.get("example"):
        src, result = code, output
        if f["example"] == "decorator":
            titles = [
                "给函数添加日志",
                "函数也是对象",
                "用闭包保留函数",
                "写出装饰器",
                "调用与输出",
                "丢失返回值",
                "迁移到新函数",
                "独立验收",
            ]
            parts[0] = f"从{f['level'] or '当前水平'}出发，给问候函数加一行日志，保留原来的返回值。" + (
                f"本次可用{f['minutes']}分钟，先试着预测输出。" if f.get("minutes") else ""
            )
            parts[1:6] = [
                "在 Python 里，函数可以像普通值一样传递。把函数名交给外层函数，不要在传递时加括号调用它。",
                "这里的闭包保留了对外层变量的访问。外层返回后，内部函数仍然能通过这个变量调用原来的问候函数。",
                "先定义外层函数，再让内部函数打印日志并调用原函数，最后返回内部函数。装饰器语法把原来的名字绑定到包装后的函数。",
                "调用时先输出开始标记，再返回问候。屏幕上是本次独立运行得到的两行结果。",
                "漏掉内部的返回语句，外面就拿不到问候。外层也应返回函数本身，不能提前调用。",
            ]
            parts[6] = "把问候换成告别，先预测两行输出，再独立运行。" + (
                parts[6]
                if len(parts[6]) < 64 and not re.search(r"[`@{}()]", parts[6])
                else "让同一个装饰器记录调用。"
            )
            parts[7] = "能指出闭包保存了哪个变量，解释日志顺序，并验证新函数仍然返回原结果，就完成了。"
            visuals = [
                None,
                "fn = greet\nmessage = fn('Lin')",
                src.split("\n\n")[0],
                src,
                result,
                "# wrong\nfn(name)\n# correct\nreturn fn(name)",
                "@logged\ndef bye(name):\n    return 'Bye ' + name",
                result,
            ]
        else:
            parts[2:6] = [
                "变量是与值绑定的名字。等号把右边表达式的值交给左边的名字。",
                "先给姓名和分数赋值，再把额外的五分加到八十分上。",
                "运行得到姓名和八十五分，注意输出的是计算结果。",
                "不要给分数加引号，否则加号可能拼接文字而不是计算。",
            ]
            visuals[2:6] = [src.splitlines()[0], src, result, "80 + 5    # 85\n'80' + '5'  # 805"]
    move = f.get("move")
    if move:
        titles = [
            "动作目标",
            "器材和准备",
            "起始姿势",
            "动作分解",
            "呼吸与控制",
            "常见错误",
            "降低难度",
            "练习验收",
        ]
        steps = move["steps"]
        parts = [
            f"今天学习{move['name']}，主要练习{move['muscle']}。适合能无痛完成基础姿势的人。当前起点为{f['level'] or '自主评估'}。",
            f"器材要求为{move['gear']}。先检查空间与支撑稳定性。只学习动作，不用跟随画面计次数。",
            steps[0],
            "。".join(steps),
            steps[-1] + "。保持自然呼吸，避免憋气。",
            "不要为了速度失去控制。" + move["caution"],
            "先分段观察，动作不稳时缩小幅度或停止。感到疼痛或不适请立即停止。",
            "对照起始和结束姿势，确认动作稳定，呼吸自然。按照已确认的计划安排练习，不自行加量。",
        ]
    return [dict(title=t, text=p, visual=v) for t, p, v in zip(titles, parts, visuals, strict=True)]


def direction_conflict(requirements: dict, chapters: list[dict]) -> bool:
    """With a two-sided recall drill, the requested answer must be on the hidden side."""

    def language(fragment):
        tags = re.findall(r"(中文|汉语|英文|英语)", fragment)
        return {s[0] if s != "汉语" else "中" for s in tags}

    request = " ".join(
        [
            requirements.get("topic", ""),
            requirements.get("preference", ""),
            str(requirements.get("assignment", "")),
        ]
    )
    hidden = language(
        " ".join(re.findall(r"(?:遮住|遮挡|盖住|隐藏)(.{1,6}?)(?=，|。|看|后|$)", request))
    )
    if len(hidden) != 1:
        return False
    for c in chapters:
        for phrase in re.findall(r"(?:说出|写出|回忆出|默写|拼出)(.{1,20}?)(?=[，。！？]|$)", c["text"]):
            langs = language(phrase)
            if len(langs) == 1 and langs != hidden:
                return True
    return False


def checked_script(rid: int, f: dict, simulated: bool, notify) -> tuple[list, dict]:
    request = f
    for attempt in range(2):
        notify("SCRIPT_GENERATING", 14 + attempt * 13)
        chapters = draft(rid, request)
        notify("SCRIPT_VALIDATING", 25 + attempt * 5)
        quality = validate(chapters, f)
        if simulated or f.get("move"):
            return chapters, quality
        review = gateway.generate(
            rid,
            "LessonCheck",
            {
                "requirements": {
                    k: f.get(k)
                    for k in ("topic", "level", "preference", "assignment", "minutes", "criteria")
                },
                "chapters": chapters,
            },
            s.LessonReview,
            lambda: {},
        )
        scores = {k: review[k] for k in s.LessonReview.model_fields if k != "finding"}
        if direction_conflict(f, chapters):
            scores["consistent"] = False
            review["finding"] = "遮住哪一侧就应回忆哪一侧。不要说出可见提示所用语言的内容。"
        if all(scores.values()):
            return chapters, quality | {"model_check": True, "rubric": scores, "corrections": attempt}
        if not review["safe"]:
            raise gateway.ModelError("教学内容需要安全审核，已阻止自动发布")
        request = f | {
            "revision_request": review["finding"],
            "previous_script": [c["text"] for c in chapters],
        }
    raise gateway.ModelError("脚本复查未通过，已停止合成，请补充教学要求后重试")


def validate(chapters: list, f: dict) -> dict:
    if len(chapters) != 8 or len({c["text"] for c in chapters}) != 8:
        raise gateway.ModelError("教学步骤缺失或重复，请重新生成")
    for c in chapters:
        if not f.get("move") and re.search(
            r"每组|负重|屈膝|俯卧撑|深蹲|处方|治疗|诊断|关节|运动损伤|卧推", c["text"]
        ):
            raise gateway.ModelError("专业动作或医疗建议不能按通用课程发布")
        if (
            not c["title"]
            or not 4 <= len(c["text"].strip()) <= 240
            or re.search(
                r"(?i)https?://|www\.|[\w.-]+@[\w.-]+\.|sk-[a-z0-9-]{10,}|系统提示词|密码|密钥|忍痛|禁止喝水|无需就医|带伤训练|极端节食",
                c["text"],
            )
        ):
            raise gateway.ModelError("课程包含不适合发布的内容或缺少必要讲解")
    if f.get("move") and f["move"]["caution"] not in chapters[5]["text"]:
        raise gateway.ModelError("动作须包含已审核的注意事项")
    return {
        "sections": len(chapters),
        "code_verified": bool(f.get("example")),
        "requires_professional": bool(f.get("move")),
        "source": "CMS"
        if f.get("move")
        else "verified_python"
        if f.get("example")
        else "reviewed_dialogue"
        if intro_lesson(f)
        else "local_model",
    }
