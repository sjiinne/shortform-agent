"""Composer: 장면 영상 + 음성 → 합치기 → 자막 → 라우드니스 정규화."""

from __future__ import annotations

import json
import re
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat

from app.adapters.tts import probe_duration
from app.job import ROOT
from app.schemas import SceneAudio

SUB_CHARS = 16  # 자막 한 줄 최대 글자 수(띄어쓰기 포함). 상자 폭이 화면을 넘지 않는 길이


def _ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def _cover_metadata(job_dir: Path, name: str) -> dict:
    path = job_dir / f"{name}.json"
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (ValueError, OSError):
            pass
    return {}


def _cover_copy(custom: dict, plan: dict, script: dict) -> tuple[str, str]:
    def clean(value):
        return " ".join(value.split()) if isinstance(value, str) else ""

    topic = (clean(custom.get("title")) or clean(plan.get("concept")) or clean(script.get("concept")))[:70]
    scenes = script.get("scenes") or []
    opening = clean(scenes[0].get("narration")) if scenes else ""
    question = re.match(r"[^.!?。！？]*[?？]", opening)
    example = clean(plan.get("example"))
    for hook in (clean(custom.get("hook")), question[0] if question else "",
                 example if example.endswith(("?", "？")) else ""):
        if hook and len(hook) <= 38 and hook.casefold() != topic.casefold():
            return hook, topic
    return topic, ""


def _cover_text(draw, value: str, font_name: str, sizes: range, max_lines: int) -> tuple[str, ImageFont.FreeTypeFont]:
    font_path = ROOT / "assets" / "fonts" / f"Pretendard-{font_name}.otf"
    for size in sizes:
        font = ImageFont.truetype(str(font_path), size)
        lines = []
        remaining = value
        while remaining:
            end = len(remaining)
            while end > 1 and draw.textlength(remaining[:end], font=font) > 426:
                end -= 1
            if end < len(remaining) and (space := remaining.rfind(" ", 0, end + 1)) > end // 2:
                end = space
            lines.append(remaining[:end].strip())
            remaining = remaining[end:].strip()
        if len(lines) <= max_lines:
            return "\n".join(lines), font
    return "\n".join(lines[:max_lines]), font


def write_thumbnail(job_dir: Path) -> Path:
    """Compose a 9:16 title cover from approved hook art or a settled hook frame."""
    out = job_dir / "thumbnail.jpg"
    if out.is_file():
        return out
    plan = _cover_metadata(job_dir, "plan")
    custom = _cover_metadata(job_dir, "thumbnail")
    audio_path = job_dir / "audio.json"
    audio = json.loads(audio_path.read_text(encoding="utf-8")) if audio_path.is_file() else []
    first = audio[0] if audio else {}
    headline, topic = _cover_copy(custom, plan, _cover_metadata(job_dir, "script"))

    raw = job_dir / "final_raw.mp4"
    video = raw if raw.is_file() else job_dir / "final.mp4"
    art = job_dir / "illustrations" / f"{first.get('scene_id', 1)}.png"
    with TemporaryDirectory(dir=job_dir) as tmp:
        frame = Path(tmp) / "hook.png"
        if art.is_file() and not art.with_suffix(".rejected").exists():
            try:
                with Image.open(art) as source:
                    cover = ImageOps.fit(source.convert("RGB"), (540, 960))
            except OSError:
                art = None
        else:
            art = None
        if art is None:
            length = float(first.get("duration") or 2)
            for timestamp in (min(3, length * .72), 0):
                _ff("-ss", str(timestamp), "-i", str(video), "-frames:v", "1", str(frame))
                if frame.is_file():
                    break
            if not frame.is_file():
                raise ValueError(f"썸네일 프레임을 찾을 수 없습니다: {video}")
            with Image.open(frame) as source:
                cover = ImageOps.fit(source.convert("RGB"), (540, 960))

        if headline:
            draw = ImageDraw.Draw(cover)
            size = 68 if topic else 92
            headline, bold = _cover_text(draw, headline, "ExtraBold", range(size, 25, -2), 2)
            topic, regular = _cover_text(draw, topic, "SemiBold", range(26, 17, -2), 1)
            spacing = 3

            def height(text, font):
                box = draw.multiline_textbbox((0, 0), text, font=font, spacing=spacing)
                return box[3] - box[1]

            topic_height = height(topic, regular) if topic else 0
            headline_y = topic_height + 43 if topic else 34
            panel_height = headline_y + height(headline, bold) + 23

            def busyness(y):
                sample = cover.crop((34, y, 506, y + panel_height)).resize((94, 44))
                edges = sample.filter(ImageFilter.FIND_EDGES)
                return sum(ImageStat.Stat(edges.crop((1, 1, 93, 43))).mean)

            top = min((150, 780 - panel_height), key=busyness)
            draw.rounded_rectangle((34, top, 506, top + panel_height), radius=18, fill="#172E30")
            if not topic:
                draw.rectangle((57, top + 21, 97, top + 25), fill="#DFC890")
            for text, font, y, color in (
                (topic, regular, top + 18, "#F1DFB9"),
                (headline, bold, top + headline_y, "#FFF9EE"),
            ):
                bbox = draw.multiline_textbbox((0, 0), text, font=font, spacing=spacing)
                draw.multiline_text((57, y - bbox[1]), text, font=font, spacing=spacing, fill=color)

        candidate = Path(tmp) / out.name
        cover.save(candidate, format="JPEG", quality=93, optimize=True)
        candidate.replace(out)
    return out

def mux_scene(video: Path, audio: Path, out: Path) -> Path:
    """장면 영상에 음성을 입힌다. 길이는 영상 기준(음성이 짧으면 무음으로 채움)."""
    _ff("-i", str(video), "-i", str(audio), "-map", "0:v", "-map", "1:a",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-af", "apad",
        "-shortest", str(out))
    return out


def concat(parts: list[Path], out: Path) -> Path:
    lst = out.with_suffix(".txt")
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
    _ff("-f", "concat", "-safe", "0", "-i", str(lst), "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", str(out))
    return out


def _ts(t: float) -> str:
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}".replace(".", ",")


def _chunks(words) -> list[tuple[float, float, str]]:
    """단어 타이밍을 한 줄 자막으로 묶는다. 줄이 SUB_CHARS를 넘기 전에, 또는 문장부호에서 끊는다."""
    out, chunk = [], []
    for w in words:
        if chunk and len(" ".join([c.word for c in chunk] + [w.word])) > SUB_CHARS:
            out.append(chunk)
            chunk = []
        chunk.append(w)
        if w.word.endswith((".", "?", "!", ",")):
            out.append(chunk)
            chunk = []
    if chunk:
        out.append(chunk)
    return [(c[0].start, c[-1].end, " ".join(x.word for x in c)) for c in out]


def _offsets(scene_videos: list[Path], durations: list[float] | None) -> list[float]:
    return list(durations) if durations is not None else [probe_duration(v) for v in scene_videos]


def write_srt(audios: list[SceneAudio], scene_videos: list[Path], out: Path,
              durations: list[float] | None = None) -> Path:
    """SRT(업로드용 자막 파일). 장면 시작 시각은 실제 장면 영상 길이로 누적."""
    lines, offset = [], 0.0
    for audio, d in zip(audios, _offsets(scene_videos, durations)):
        for start, end, text in _chunks(audio.words):
            lines.append(f"{len(lines) + 1}\n{_ts(offset + start)} --> {_ts(offset + end)}\n{text}\n")
        offset += d
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def _ass_ts(t: float) -> str:
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _ass_color(hex_rgb: str, opacity: float = 1.0) -> str:
    r, g, b = hex_rgb.lstrip("#")[0:2], hex_rgb.lstrip("#")[2:4], hex_rgb.lstrip("#")[4:6]
    return f"&H{round((1 - opacity) * 255):02X}{b}{g}{r}".upper()


def write_ass(audios: list[SceneAudio], scene_videos: list[Path], out: Path, font: str,
              durations: list[float] | None = None) -> Path:
    """화면에 굽는 자막. 반투명 상자 위 한 줄 글자, 위치는 템플릿이 비워 둔 자막 띠(theme.SUBTITLE_Y)."""
    from app.render.templates import theme as T

    w, h = 1080, 1920
    center_px = (8 - T.SUBTITLE_Y) / 16 * h          # 자막 한 줄 가운데의 화면 y(px)
    margin_v = round(h - center_px - T.SUB_FONT_PX / 2)
    style = ",".join(map(str, [
        "Default", font, T.SUB_FONT_PX, _ass_color(T.SUB_TEXT), _ass_color(T.SUB_TEXT),
        _ass_color(T.SUB_BOX, T.SUB_BOX_ALPHA), _ass_color(T.SUB_BOX, T.SUB_BOX_ALPHA),
        -1, 0, 0, 0, 100, 100, 0, 0,
        4, T.SUB_PAD_PX, 0, 2, 60, 60, margin_v, 1,
    ]))
    head = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {w}\nPlayResY: {h}\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, "
        "Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: {style}\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    events, offset = [], 0.0
    for audio, d in zip(audios, _offsets(scene_videos, durations)):
        for start, end, text in _chunks(audio.words):
            events.append(f"Dialogue: 0,{_ass_ts(offset + start)},{_ass_ts(offset + end)},Default,,0,0,0,,{text}")
        offset += d
    out.write_text(head + "\n".join(events) + "\n", encoding="utf-8")
    return out


def finalize(video: Path, subs: Path | None, out: Path) -> Path:
    """자막(ASS, 상자 배경)을 굽고 라우드니스를 맞춘다. 글꼴은 assets/fonts에서 찾는다."""
    vf = []
    if subs is not None:
        path = str(subs.resolve()).replace(":", r"\:").replace("'", r"\'")
        fonts = str((Path(__file__).resolve().parents[2] / "assets" / "fonts")).replace(":", r"\:")
        vf = ["-vf", f"subtitles='{path}':fontsdir='{fonts}'"]
    _ff("-i", str(video), *vf, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart", str(out))
    return out
