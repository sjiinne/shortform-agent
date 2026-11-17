"""TTS 어댑터. 엔진을 바꿔도 Narrator 코드는 그대로 둔다.

- edge: 개발용(무료, 비공식). 단어 타이밍 제공.
- silent: 네트워크 없이 파이프라인을 돌려보기 위한 무음 + 추정 타이밍.
공개용 엔진(Azure/Google/Supertonic)은 같은 인터페이스로 추가한다.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path

from app.schemas import WordTiming

CHARS_PER_SEC = 6.0  # 한국어 내레이션 대략치 (silent 엔진 길이 추정용)


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return float(json.loads(out)["format"]["duration"])


def _even_words(text: str, duration: float) -> list[WordTiming]:
    words = text.split()
    if not words:
        return []
    total = sum(len(w) for w in words)
    t, out = 0.0, []
    for w in words:
        d = duration * len(w) / total
        out.append(WordTiming(word=w, start=round(t, 3), end=round(t + d, 3)))
        t += d
    return out


class SilentTTS:
    name = "silent"

    def synthesize(self, text: str, out: Path) -> tuple[float, list[WordTiming]]:
        duration = round(len(text.replace(" ", "")) / CHARS_PER_SEC + 0.4, 2)
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
             "anullsrc=r=24000:cl=mono", "-t", str(duration), "-q:a", "9", str(out)],
            check=True,
        )
        return duration, _even_words(text, duration)


def apply_pronunciation(text: str, table: dict[str, str]) -> str:
    """TTS에 넣을 때만 읽는 법을 바꾼다(예: RAG → 래그). 띄어쓰기 단위 토큰 수는 그대로라
    단어 타이밍을 원문 토큰(자막에는 RAG)으로 되돌릴 수 있다."""
    for src, dst in sorted(table.items(), key=lambda kv: -len(kv[0])):
        text = text.replace(src, dst)
    return text


class EdgeTTS:
    name = "edge"

    def __init__(self, voice: str, rate: str = "+0%", pronounce: dict[str, str] | None = None):
        self.voice = voice
        self.rate = rate
        self.pronounce = pronounce or {}

    async def _run(self, text: str, out: Path) -> list[WordTiming]:
        import edge_tts

        comm = edge_tts.Communicate(text, self.voice, rate=self.rate, boundary="WordBoundary")
        words: list[WordTiming] = []
        with out.open("wb") as f:
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    f.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    start = chunk["offset"] / 1e7
                    words.append(
                        WordTiming(word=chunk["text"], start=round(start, 3),
                                   end=round(start + chunk["duration"] / 1e7, 3))
                    )
        return words

    def synthesize(self, text: str, out: Path) -> tuple[float, list[WordTiming]]:
        # edge 서버가 가끔 음성을 안 돌려준다(NoAudioReceived). 같은 요청을 몇 번 다시 보낸다.
        for attempt in range(4):
            try:
                words = asyncio.run(self._run(apply_pronunciation(text, self.pronounce), out))
                break
            except Exception:
                if attempt == 3:
                    raise
                import time
                time.sleep(1.5 * (attempt + 1))
        duration = probe_duration(out)
        if not words:
            return duration, _even_words(text, duration)
        # edge-tts는 문장부호를 떼고 돌려준다. 단어 수가 같으면 대본 원문 토큰으로 되돌려
        # 자막을 문장 단위로 끊을 수 있게 한다.
        tokens = text.split()
        if len(tokens) == len(words):
            for w, t in zip(words, tokens):
                w.word = t
        return duration, words


def _post_json(url: str, body: dict, headers: dict, timeout: int = 120) -> dict:
    import urllib.error
    import urllib.request

    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"TTS API 오류 {e.code}: {e.read()[:500]!r}") from None


def _api_key(env: str) -> str:
    import os

    key = os.environ.get(env)
    if not key:
        raise RuntimeError(f"{env}가 없습니다. 프로젝트 폴더의 .env에 {env}=... 를 추가하세요.")
    return key


class ElevenLabsTTS:
    """ElevenLabs. 글자별 타이밍(with-timestamps)을 받아 단어 타이밍을 만든다 → 애니메이션을 단어에 정확히 맞출 수 있다."""

    name = "elevenlabs"

    def __init__(self, cfg: dict):
        self.key = _api_key(cfg.get("api_key_env", "ELEVENLABS_API_KEY"))
        self.model = cfg.get("model", "eleven_multilingual_v2")
        self.voice_id = cfg.get("voice_id") or self._find_voice(cfg.get("voice_name", ""))
        self.settings = cfg.get("voice_settings", {"stability": 0.4, "similarity_boost": 0.8, "style": 0.3})
        self.pronounce = cfg.get("pronounce") or {}

    def _find_voice(self, name: str) -> str:
        import urllib.request

        req = urllib.request.Request("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": self.key})
        with urllib.request.urlopen(req, timeout=30) as r:
            voices = json.loads(r.read())["voices"]
        for v in voices:
            if v["name"].lower() == name.lower():
                return v["voice_id"]
        raise RuntimeError(f"ElevenLabs 목소리 '{name}'를 찾지 못했습니다. 있는 목소리: {[v['name'] for v in voices]}")

    def synthesize(self, text: str, out: Path) -> tuple[float, list[WordTiming]]:
        import base64

        spoken = apply_pronunciation(text, self.pronounce)
        data = _post_json(
            f"https://api.elevenlabs.io/v1/text-to-speech/{self.voice_id}/with-timestamps?output_format=mp3_44100_128",
            {"text": spoken, "model_id": self.model, "voice_settings": self.settings},
            {"xi-api-key": self.key})
        out.write_bytes(base64.b64decode(data["audio_base64"]))
        duration = probe_duration(out)
        al = data.get("alignment") or {}
        chars, starts, ends = al.get("characters", []), al.get("character_start_times_seconds", []), \
            al.get("character_end_times_seconds", [])
        # 글자 타이밍을 띄어쓰기 단위 단어로 묶고, 단어 이름은 원문 토큰(자막용)으로 되돌린다
        words, cur = [], None
        for c, s, e in zip(chars, starts, ends):
            if c.isspace():
                if cur:
                    words.append(cur)
                cur = None
            elif cur is None:
                cur = [s, e]
            else:
                cur[1] = e
        if cur:
            words.append(cur)
        tokens = text.split()
        if len(words) != len(tokens):
            return duration, _even_words(text, duration)
        return duration, [WordTiming(word=t, start=round(s, 3), end=round(e, 3)) for t, (s, e) in zip(tokens, words)]


class GeminiTTS:
    """Gemini TTS. 말투를 지시문(style)으로 조절할 수 있다. 단어 타이밍은 주지 않아 글자 수 비례로 추정한다
    (애니메이션 타이밍이 조금 덜 정확하다. 나중에 Whisper 정렬로 보완 가능)."""

    name = "gemini"

    def __init__(self, cfg: dict):
        self.key = _api_key(cfg.get("api_key_env", "GEMINI_API_KEY"))
        self.model = cfg.get("model", "gemini-3.8-flash-tts")
        self.voice = cfg.get("voice", "Charon")
        self.style = cfg.get("style", "")
        self.pronounce = cfg.get("pronounce") or {}

    def synthesize(self, text: str, out: Path) -> tuple[float, list[WordTiming]]:
        import base64

        spoken = apply_pronunciation(text, self.pronounce)
        prompt = f"{self.style}\n\n{spoken}" if self.style else spoken
        data = _post_json(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            {"contents": [{"parts": [{"text": prompt}]}],
             "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                 "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": self.voice}}}}},
            {"x-goog-api-key": self.key}, timeout=300)
        part = data["candidates"][0]["content"]["parts"][0]["inlineData"]
        pcm = out.with_suffix(".pcm")
        pcm.write_bytes(base64.b64decode(part["data"]))
        rate = 24000
        if "rate=" in part.get("mimeType", ""):
            rate = int(part["mimeType"].split("rate=")[1].split(";")[0])
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(rate), "-ac", "1",
                        "-i", str(pcm), "-c:a", "libmp3lame", "-q:a", "2", str(out)], check=True)
        pcm.unlink(missing_ok=True)
        duration = probe_duration(out)
        return duration, _even_words(text, duration)


def make_tts(cfg: dict):
    engine = cfg.get("engine", "edge")
    if engine == "edge":
        return EdgeTTS(cfg.get("voice", "ko-KR-SunHiNeural"), cfg.get("rate", "+0%"), cfg.get("pronounce"))
    if engine == "silent":
        return SilentTTS()
    if engine == "elevenlabs":
        return ElevenLabsTTS({**cfg.get("elevenlabs", {}), "pronounce": cfg.get("pronounce")})
    if engine == "gemini":
        return GeminiTTS({**cfg.get("gemini", {}), "pronounce": cfg.get("pronounce")})
    raise ValueError(f"알 수 없는 TTS 엔진: {engine}")


def synthesize_scenes(tts, texts: list[str], out_dir: Path) -> list[tuple[Path, float, list[WordTiming]]]:
    """대본 전체를 한 번에 합성한 뒤 장면 경계(문장 사이 쉼)에서 잘라 장면별 음성을 만든다.

    장면마다 따로 합성하면 장면이 바뀔 때마다 억양이 처음부터 다시 시작해 끊기게 들린다.
    한 번에 읽히면 문장 사이 호흡과 억양이 이어진다. 단어 수가 맞지 않으면 장면별 합성으로 돌아간다.
    """
    full = out_dir / "_full.mp3"
    duration, words = tts.synthesize(" ".join(texts), full)
    counts = [len(t.split()) for t in texts]
    if len(words) != sum(counts):
        raise ValueError(f"단어 수 불일치({len(words)} != {sum(counts)})")
    # 장면 경계 = 앞 장면 마지막 단어 끝과 다음 장면 첫 단어 시작의 중간
    idx, bounds = 0, [0.0]
    for c in counts[:-1]:
        idx += c
        bounds.append(round((words[idx - 1].end + words[idx].start) / 2, 3))
    bounds.append(duration)
    results, idx = [], 0
    for i, c in enumerate(counts):
        start, end = bounds[i], bounds[i + 1]
        out = out_dir / f"scene_{i + 1:02d}.mp3"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(full), "-ss", f"{start:.3f}",
                        "-to", f"{end:.3f}", "-c:a", "libmp3lame", "-q:a", "2", str(out)], check=True)
        scene_words = [WordTiming(word=w.word, start=round(w.start - start, 3), end=round(w.end - start, 3))
                       for w in words[idx: idx + c]]
        results.append((out, probe_duration(out), scene_words))
        idx += c
    full.unlink(missing_ok=True)
    return results
