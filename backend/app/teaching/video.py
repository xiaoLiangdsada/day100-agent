"""Local video gateway. No remote API, prompt execution, or arbitrary filesystem inputs."""

from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import os
import re
import shutil
import subprocess
import wave
from PIL import Image, ImageFont, ImageDraw
from app.llm.gateway import ModelError
from app.lessons import MOTION

ROOT = Path(os.getenv("DAY100_COURSES", "/courses"))
MELO = Path("/opt/melo")
W, H = 1024, 576


@lru_cache(maxsize=1)
def engine():
    import sherpa_onnx as s

    if not (MELO / "model.onnx").is_file():
        raise ModelError("本机缺少中文语音包，请先阅读图文课程")
    cfg = s.OfflineTtsVitsModelConfig(
        model=str(MELO / "model.onnx"),
        tokens=str(MELO / "tokens.txt"),
        lexicon=str(MELO / "lexicon.txt"),
    )
    return s.OfflineTts(
        s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(vits=cfg, num_threads=3, provider="cpu"))
    )


class LocalVoice:
    def synthesize(self, text: str, folder: Path, pace: float) -> tuple[Path, float]:
        import numpy as np
        import sherpa_onnx as s

        text = text.translate(str.maketrans({"’": "'", "‘": "'"}))
        tag = sha256(f"local4:{pace}:{text}".encode()).hexdigest()[:24]
        wav = folder / (tag + ".wav")
        if not wav.exists():
            hz = engine().sample_rate
            audio = [np.zeros(int(0.22 * hz))]
            for fragment in re.split(r"([a-zA-Z][a-zA-Z' \-]*(?:,[ ]+[a-zA-Z][a-zA-Z' \-]*)*)", text):
                frag = fragment.strip(' \n。·，！？：；‘’、（）“”《》!?.，："')
                frag = frag.strip("' ")
                if not frag:
                    continue
                if re.fullmatch(r"[a-zA-Z][a-zA-Z', \-]*", frag):
                    en = folder / "voice-en.wav"
                    subprocess.run(
                        [
                            "espeak-ng",
                            "-v",
                            "en-us",
                            "-s",
                            str(int(142 * pace)),
                            "-w",
                            str(en),
                            "--stdin",
                        ],
                        input=frag.encode(),
                        timeout=10,
                        check=True,
                        capture_output=True,
                    )
                    with wave.open(str(en)) as a:
                        pcm = (
                            np.frombuffer(a.readframes(a.getnframes()), dtype="<i2").astype("float32")
                            / 32768
                        )
                        sample = np.interp(
                            np.arange(0, len(pcm), a.getframerate() / hz), np.arange(len(pcm)), pcm
                        )
                else:
                    sample = np.asarray(engine().generate(frag + "。", sid=0, speed=pace).samples)
                if len(sample) > 0:
                    audio.extend([sample / max(0.1, abs(sample).max()) * 0.82, np.zeros(int(0.12 * hz))])
            if len(audio) < 2:
                raise ModelError("未能生成有效旁白")
            audio.append(np.zeros(int(0.5 * hz)))
            full = np.concatenate(audio).astype("float32")
            if not np.isfinite(full).all() or np.max(abs(full)) < 0.02:
                raise ModelError("语音为空")
            tmp = wav.with_suffix(".tmp.wav")
            s.write_wave(str(tmp), full, hz)
            tmp.replace(wav)
        with wave.open(str(wav)) as a:
            return wav, a.getnframes() / a.getframerate()


@lru_cache(48)
def font(size: int, mono=False):
    return ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
        if mono
        else "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        size,
    )


def wrap(txt, width, face):
    result = []
    for p in txt.splitlines():
        line = ""
        for word in re.findall(r"[A-Za-z0-9'_-]+|.", p):
            if line and face.getlength(line + word) > width:
                result.append(line)
                line = ""
            line += word
        result.append(line)
    return result


def slide(path: Path, c: dict, topic: str, index: int, frame: int, motion: bool, private: bool):
    image = Image.new("RGB", (W, H), "#0a2724")
    d = ImageDraw.Draw(image)
    mint = "#81eac5"
    white = "#f7faf5"
    sand = "#ffe495"

    def put(x, y, text, sz=28, color=white, mono=False):
        d.text((x, y), text, font=font(sz, mono), fill=color, anchor="lt")

    put(42, 30, "DAY100   /   微课", 24, mint)
    put(246, 30, topic[:23], 24)
    put(862, 29, f"{index + 1:02} / 08", 23, sand, True)
    for k in range(8):
        d.rounded_rectangle(
            (42 + k * 118, 75, 150 + k * 118, 80), 2, fill=mint if k <= index else "#2b4844"
        )
    if private:
        put(45, 100, "动作教学草案 · 待专业复核 · 请勿跟练", 20, sand)
    visual = c.get("visual")
    if visual or motion:
        put(44, 167, c["title"], 36)
        put(46, 232, ["观察", "准备", "理解", "示范", "对照", "纠错", "试一试", "核对"][index], 24, mint)
        if not motion:
            d.rounded_rectangle((373, 102, 982, 391), 23, fill="#14202b")
            lines = visual.splitlines()
            for n, line in enumerate(lines):
                active = (n < len(lines) // 2) == (frame == 0)
                put(395, 113 + n * 24, f"{n + 1:2}", 16, "#668687", True)
                put(449, 113 + n * 24, line, 19, sand if active else "#abccc8", True)
    else:
        put(45, 145, c["title"], 39)
        lines = wrap(c["text"], 867, font(31))
        for sz in (30, 27, 24, 21, 18, 15):
            lines = wrap(c["text"], 895, font(sz))
            if len(lines) <= int(224 / (sz + 8)):
                break
        if len(lines) > int(224 / (sz + 8)):
            raise ModelError("分镜超出版面，请精简讲解")
        mid = (len(lines) + 1) // 2
        for j, line in enumerate(lines):
            highlight = (j < mid) == (frame == 0) or len(lines) == 1
            put(51, 216 + j * (sz + 8), line, sz, sand if highlight else white)
    if motion or visual:
        lines = wrap(c["text"], 916, font(24))
        sz = 24
        if len(lines) > 4:
            sz = 18
            lines = wrap(c["text"], 916, font(sz))
        if len(lines) > 5:
            raise ModelError("字幕超出版面")
        for j, line in enumerate(lines):
            put(48, 406 + j * (sz + 7), line, sz)
    else:
        put(48, 476, "读懂这一步，再继续" if frame == 0 else "暂停画面，用自己的话复述", 22, mint)
    d.rectangle((0, 563, W, H), fill="#284640")
    image.save(path)


def ff(*args, timeout=90):
    import imageio_ffmpeg

    cmd = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-hide_banner",
        "-nostdin",
        "-y",
        "-loglevel",
        "error",
        *map(str, args),
    ]
    return subprocess.run(cmd, capture_output=True, timeout=timeout, check=True)


def encode(work: Path, n: int, c: dict, topic: str, move: dict | None, wav: Path, duration: float):
    path = work / f"part{n}.mp4"
    if path.exists():
        return path
    clip = (move or {}).get("clip")
    motion = bool(clip in MOTION and n in (2, 3, 4, 5))
    for frame in (0, 1):
        slide(work / f"slide{frame}.png", c, topic, n, frame, motion, bool(move))
    args = [
        "-loop",
        "1",
        "-framerate",
        "20",
        "-i",
        work / "slide0.png",
        "-loop",
        "1",
        "-framerate",
        "20",
        "-i",
        work / "slide1.png",
        "-i",
        wav,
    ]
    filters = f"[0:v][1:v]overlay=enable='gte(t,{duration / 2:.3f})'[page];"
    label = "page"
    if motion:
        args += ["-stream_loop", "-1", "-i", Path("/opt/lessons") / (clip + ".mp4")]
        speed = 1.45 if n == 4 else 1
        filters += f"[3:v]setpts={speed}*PTS,scale=504:284[clip];[page][clip]overlay=462:105[withclip];"
        label = "withclip"
    filters += f"color=c=0x81eac5:size=1024x12:rate=20[bar];[{label}][bar]overlay=x='-1024+1024*t/{duration:.4f}':y=564,fade=in:d=0.15[out]"
    temp = work / "active.mp4"
    ff(
        *args,
        "-filter_complex_threads",
        "2",
        "-filter_complex",
        filters,
        "-map",
        "[out]",
        "-map",
        "2:a",
        "-af",
        "apad",
        "-t",
        f"{duration:.4f}",
        "-r",
        "20",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-profile:v",
        "main",
        "-threads",
        "3",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-g",
        "40",
        "-c:a",
        "aac",
        "-ar",
        "44100",
        "-b:a",
        "96k",
        temp,
    )
    temp.replace(path)
    return path


def inspect(path: Path, seconds: float, chapters: list):
    import imageio_ffmpeg

    # Decode both tracks independently and scan every video frame.
    p = subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-nostdin",
            "-hide_banner",
            "-xerror",
            "-i",
            str(path),
            "-vf",
            "blackdetect=d=0.4:pix_th=0.07,freezedetect=n=-65dB:d=6",
            "-af",
            "volumedetect",
            "-f",
            "null",
            "-",
        ],
        timeout=100,
        capture_output=True,
        check=True,
    )
    report = p.stderr.decode("utf8", "replace")
    if not all(
        k in report for k in ("Video: h264", "1024x576", "Audio: aac", "yuv420p", "max_volume:")
    ) or any(k in report for k in ("black_start:", "freeze_start:", "max_volume: -inf")):
        raise ModelError("画面、音频、分辨率或编码未通过检查")
    actual = imageio_ffmpeg.count_frames_and_secs(str(path))[1]
    if (
        abs(actual - seconds) > 1
        or not all(c["end"] > c["start"] for c in chapters)
        or abs(chapters[-1]["end"] - actual) > 1
    ):
        raise ModelError("视频时长与分镜不一致")
    return {
        "codec": "H.264 + AAC",
        "resolution": "1024×576",
        "decoded": True,
        "timeline_error": round(abs(actual - seconds), 3),
        "frames_checked": True,
    }


class GeneratedVideo:
    available = False

    def render(self, *args):
        raise ModelError("当前未启用文生视频模型，请使用分镜合成")


class VideoGateway:
    def render(self, folder: Path, f: dict, chapters: list, notify):
        work = folder / "work"
        work.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(folder).free < 512 * 1024**2:
            raise ModelError("磁盘剩余空间不足")
        voice = LocalVoice()
        parts = []
        cursor = 0
        for n, c in enumerate(chapters):
            notify("AUDIO_GENERATING", 40 + n * 3)
            wav, seconds = voice.synthesize(c["text"], work, f["pace"])
            duration = max(seconds, 6 if n == 3 and f.get("move") else 2.7)
            c.update(start=round(cursor, 3), end=round(cursor + duration, 3))
            cursor += duration
            parts.append((wav, duration))
        files = []
        for n, (wav, seconds) in enumerate(parts):
            notify("VIDEO_RENDERING", 65 + 3 * n)
            files.append(encode(work, n, chapters[n], f["topic"], f.get("move"), wav, seconds))
        (work / "order.txt").write_text("".join(f"file '{file.name}'\n" for file in files), "ascii")
        tmp = work / "complete.mp4"
        ff(
            "-f",
            "concat",
            "-safe",
            "1",
            "-i",
            work / "order.txt",
            "-map",
            "0:v",
            "-map",
            "0:a",
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            tmp,
        )
        notify("QUALITY_CHECKING", 95)
        report = inspect(tmp, cursor, chapters)
        if tmp.stat().st_size > 80 * 1024**2:
            raise ModelError("视频超过单课空间限制")
        tmp.replace(folder / "course.mp4")
        shutil.rmtree(work)
        return report, round(cursor, 3)
