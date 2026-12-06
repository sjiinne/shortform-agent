"""HTML 렌더러(HyperFrames) 어댑터: 장면 명세 → HTML 프로젝트 → 검사·정지 화면·MP4.

장(Chapter) 템플릿은 render-html/chapters.py에 있다. 영상은 장면별이 아니라 한 편으로 렌더하고,
사람 검토용으로는 장면마다 정지 화면 한 장(장 끝 직전)을 뽑는다.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path

from PIL import Image

from app.job import ROOT
from app.schemas import SceneAudio, SceneSpec

HF_DIR = ROOT / "render-html"
CLI = HF_DIR / "node_modules" / ".bin" / "hyperframes"


class HyperError(RuntimeError):
    pass


def _chapters():
    spec = importlib.util.spec_from_file_location("chapters", HF_DIR / "chapters.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run(args: list[str], cwd: Path, timeout: int = 1200) -> str:
    proc = subprocess.run([str(CLI), *args], cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise HyperError((proc.stderr or proc.stdout)[-3000:])
    return proc.stdout


def build(specs: list[SceneSpec], audios: dict[int, SceneAudio], out: Path,
          illustrations: dict[int, Path] | None = None) -> float:
    return _chapters().build_project([s.model_dump() for s in specs],
                                     {k: a.model_dump() for k, a in audios.items()}, out, illustrations)


def illustration_style(spec: SceneSpec) -> tuple[tuple[int, int, int, int], str, str, str]:
    chapters = _chapters()
    is_chat = spec.params.get("stage", {}).get("kind") == "chat"
    layout = (
        f"상단 y=0~{chapters.ILLUSTRATED_CHAT_END}은 말풍선용 크림 단색 배경. "
        f"피사체는 y={chapters.ILLUSTRATED_CHAT_END}~1450, 바닥은 화면 전체 폭. "
        "자막용 y=1450~1690은 피사체가 없는 단색 바닥. 바닥은 화면 끝까지 이어진다."
        if is_chat else
        "주요 피사체는 상단에 크게 배치한다. 중하단 y=560~1600은 HTML 그래픽과 자막을 위해 단순하게 유지한다."
    )
    return chapters.ILLUSTRATION_RECT, chapters.PAPER, chapters.STEP.get(spec.params.get("step"), chapters.ACCENT), layout


def reference_frame(project: Path, time_sec: float) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        _run(["snapshot", "--at", str(round(time_sec, 3)), "--no-end", "-o", tmp], project)
        with Image.open(next(Path(tmp).glob("frame-*.png"))) as image:
            image.thumbnail((540, 960))
            result = BytesIO()
            image.save(result, format="PNG")
            return result.getvalue()


def check(project: Path) -> list[str]:
    """HyperFrames 검사의 오류(error)만 돌려준다. 경고는 무시."""
    proc = subprocess.run([str(CLI), "check", "--json"], cwd=project, capture_output=True, text=True, timeout=600)
    raw = proc.stdout
    try:
        data = json.loads(raw[raw.index("{"):])
    except ValueError:
        return [f"검사 결과를 읽지 못함: {(proc.stderr or raw)[-300:]}"]
    errs: list[str] = []

    def walk(o):
        if isinstance(o, dict):
            if o.get("severity") == "error":
                errs.append(f"{o.get('rule') or o.get('code')}: {o.get('message', '')[:200]}")
            else:
                for v in o.values():
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(data)
    return errs


def stills(project: Path, specs: list[SceneSpec], out_dir: Path) -> dict[int, Path]:
    """장면마다 끝나기 직전 정지 화면 한 장 (사람 검토용)."""
    times, t = [], 0.0
    for s in specs:
        times.append(round(t + max(0.1, s.duration_sec - 0.45), 2))
        t += s.duration_sec
    tmp = project / ".stills"
    shutil.rmtree(tmp, ignore_errors=True)
    _run(["snapshot", "--at", ",".join(map(str, times)), "--no-end", "-o", str(tmp)], project)
    out_dir.mkdir(parents=True, exist_ok=True)
    pngs = sorted(tmp.glob("frame-*.png"))
    result = {}
    for s, png in zip(specs, pngs):
        dst = out_dir / f"scene_{s.scene_id:02d}.png"
        shutil.copy(png, dst)
        result[s.scene_id] = dst
    return result


def render(project: Path, out: Path, quality: str = "standard") -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    _run(["render", "-q", quality, "-o", str(out.resolve())], project)
    return out
