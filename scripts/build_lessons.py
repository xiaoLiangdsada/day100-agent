"""Build local, narrated MP4 lessons from reviewed text and CC0 movement frames.

Use the optional environment in docs/lessons.md. No hosted model or user data.
"""

import argparse
import json
from hashlib import sha256
from pathlib import Path
import subprocess
import wave

import imageio_ffmpeg
import numpy as np
import sherpa_onnx as onnx

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "frontend/app/public"
OUT = PUBLIC / "lessons"
WORK = ROOT / ".local/feedback"
V = WORK / "vits-melo-tts-zh_en"
FF = imageio_ffmpeg.get_ffmpeg_exe()
MOTION = {"glute-bridge", "dead-bug", "push-up", "goblet-squat"}

STYLES = """[Script Info]
ScriptType: v4.00+
PlayResX: 960
PlayResY: 540
WrapStyle: 2
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: title,Microsoft YaHei,35,&H00FCFFFF,&H00FFFFFF,&H00252218,&H0,-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
Style: gold,Microsoft YaHei,28,&H0091DBFF,&H00FFFFFF,&H00252218,&H0,-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
Style: white,Microsoft YaHei,26,&H00F0F7F4,&H00FFFFFF,&H00252218,&H0,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
Style: word,Arial,65,&H00FFFFFF,&H00FFFFFF,&H00302412,&H0,-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""


def split_lines(s, width):
    line = ""
    result = []
    for c in s:
        line += c
        if sum(1 if ch.isascii() else 2 for ch in line) >= width:
            result.append(line)
            line = ""
    return r"\N".join(result + ([line] if line else []))


def render(tts, key, title, chapters, frames):
    work = WORK / "segments" / key
    work.mkdir(exist_ok=True, parents=True)
    parts = []
    for i, (label, word, voice) in enumerate(chapters):
        tag = f"unit{i}-" + sha256(voice.encode()).hexdigest()[:12]
        wav = work / (tag + ".wav")
        if not wav.exists():
            audio = tts.generate(voice, sid=0, speed=0.94)
            assert len(audio.samples) > 5000
            onnx.write_wave(
                str(wav),
                np.concatenate([np.zeros(6500), audio.samples, np.zeros(26500)]).astype("float32"),
                audio.sample_rate,
            )
        with wave.open(str(wav)) as stream:
            duration = stream.getnframes() / stream.getframerate()
        sub = STYLES

        def caption(style, x, y, text):
            nonlocal sub
            sub += f"Dialogue: 0,0:00:00.00,0:01:00.00,{style},,0,0,0,,{{\\pos({x},{y})\\fad(150,80)}}{text}\n"

        caption("gold", 122, 52, "DAY100  /  " + ("训练" if frames else "微课"))
        caption("white", 847, 52, f"{i + 1:02d}   /   {len(chapters):02d}")
        args = [FF, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x103D35:s=960x540:r=24"]
        if frames:
            args += [
                "-loop",
                "1",
                "-framerate",
                "24",
                "-i",
                str(PUBLIC / frames[min(i, len(frames) - 1)].lstrip("/")),
            ]
            base = "[1:v]scale=405:378:force_original_aspect_ratio=decrease,pad=406:380:(ow-iw)/2:(oh-ih)/2:color=0x191b20[frame];[0:v][frame]overlay=36:98,"
            caption("gold", 690, 147, label)
            caption("title", 690, 231, title)
            caption("white", 690, 349, split_lines(voice, 29))
            track = "2:a"
        else:
            base = "[0:v]"
            caption("gold", 480, 124, label)
            caption("word" if word.isascii() else "title", 480, 244, word.replace(r"\n", r"\N"))
            caption("white", 480, 388, split_lines(voice, 62))
            track = "1:a"
        (work / (tag + ".ass")).write_text(sub, encoding="utf-8-sig")
        vf = (
            base
            + f"drawbox=x=36:y=504:w=888:h=5:color=0x37665d:t=fill,drawbox=x=36:y=504:w={int(888 * (i + 1) / len(chapters))}:h=5:color=0xf5ca78:t=fill,ass={tag}.ass[out]"
        )
        args += [
            "-i",
            str(wav),
            "-filter_complex",
            vf,
            "-map",
            "[out]",
            "-map",
            track,
            "-t",
            f"{duration:.3f}",
            "-c:v",
            "libx264",
            "-threads",
            "3",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "21",
            "-c:a",
            "aac",
            "-b:a",
            "80k",
            "-ar",
            "44100",
            tag + ".mp4",
        ]
        subprocess.run(args, cwd=work, check=True)
        parts.append(f"file '{tag}.mp4'\n")
    (work / "files.txt").write_text("".join(parts))
    subprocess.run(
        [
            FF,
            "-v",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            "files.txt",
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            str(OUT / (key + ".mp4")),
        ],
        cwd=work,
        check=True,
    )
    print(key, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--only", nargs="*")
    args = cli.parse_args()
    OUT.mkdir(exist_ok=True)
    model = onnx.OfflineTtsVitsModelConfig(
        model=str(V / "model.onnx"), lexicon=str(V / "lexicon.txt"), tokens=str(V / "tokens.txt")
    )
    tts = onnx.OfflineTts(
        onnx.OfflineTtsConfig(
            model=onnx.OfflineTtsModelConfig(vits=model, num_threads=4, provider="cpu")
        )
    )
    for row in json.loads((ROOT / "backend/app/video_lessons.json").read_text("utf8")):
        if not args.only or row["key"] in args.only:
            render(tts, row["key"], row["title"], row["steps"], [])
    for row in json.loads((ROOT / "backend/app/content_seed.json").read_text("utf8")):
        key = row["key"]
        if row["kind"] != "exercise" or key in MOTION or (args.only and key not in args.only):
            continue
        p = row["payload"]
        steps = [("动作讲解 " + str(i + 1), "", s + "。") for i, s in enumerate(p["steps"])]
        steps.append(("注意事项", "", p["caution"] + "。"))
        render(tts, key, row["title"], steps, p["frames"])
