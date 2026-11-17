"""Coder: scene_spec → Manim 장면 파일 → 렌더.

템플릿 장면은 LLM 없이 결정적으로 코드를 만든다(템플릿을 상속하는 두 줄짜리 파일).
custom 장면(LLM이 코드를 짜는 경로)은 3주 차에 추가한다.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from app.job import ROOT
from app.schemas import SceneSpec

TEMPLATES = {
    "StackViz": "app.render.templates.stack",
    "TitleCard": "app.render.templates.titlecard",
    "FlowDiagram": "app.render.templates.flow",
    "Compare": "app.render.templates.compare",
    "IconStage": "app.render.templates.stage",
    "TokenSplit": "app.render.templates.tokens",
    "MeaningMap": "app.render.templates.meaningmap",
    "ChatBubbles": "app.render.templates.chat",
}


class RenderError(RuntimeError):
    pass


def write_scene(spec: SceneSpec, scenes_dir: Path) -> tuple[Path, str]:
    if spec.template not in TEMPLATES:
        raise RenderError(f"템플릿 '{spec.template}'이 없습니다 (custom 경로는 아직 구현 전).")
    name = f"Scene{spec.scene_id:02d}"
    (scenes_dir / f"scene_{spec.scene_id:02d}.json").write_text(
        json.dumps(spec.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")
    code = (
        f"from {TEMPLATES[spec.template]} import {spec.template}\n\n\n"
        f"class {name}({spec.template}):\n    pass\n"
    )
    path = scenes_dir / f"scene_{spec.scene_id:02d}.py"
    path.write_text(code, encoding="utf-8")
    return path, name


def layout_issues(spec: SceneSpec, scenes_dir: Path) -> list[str]:
    """렌더 중 템플릿이 남긴 배치 검사 결과(겹침, 안전 영역 이탈)."""
    p = scenes_dir / f"scene_{spec.scene_id:02d}.layout.json"
    if not p.exists():
        return []
    return [f"배치: {m}" for m in json.loads(p.read_text(encoding="utf-8")).get("issues", [])]


def render(spec: SceneSpec, scenes_dir: Path, out: Path, width: int, height: int, fps: int,
           font: str) -> Path:
    py, cls = write_scene(spec, scenes_dir)
    (scenes_dir / f"scene_{spec.scene_id:02d}.layout.json").unlink(missing_ok=True)
    media = scenes_dir / "media"
    env = {
        **os.environ,
        "SFA_SPEC": str(scenes_dir / f"scene_{spec.scene_id:02d}.json"),
        "SFA_FONT": font,
        "PYTHONPATH": str(ROOT),
    }
    proc = subprocess.run(
        [sys.executable, "-m", "manim", "render", "-r", f"{width},{height}", "--fps", str(fps), "--format", "mp4",
         "--disable_caching", "--progress_bar", "none", "--media_dir", str(media),
         "-o", out.stem, str(py), cls],
        env=env, capture_output=True, text=True, timeout=600,
    )
    if proc.returncode != 0:
        # Coder 수정 루프에 넘길 수 있게 에러 끝부분을 남긴다
        raise RenderError(proc.stderr[-3000:] or proc.stdout[-3000:])
    found = sorted(media.glob(f"videos/{py.stem}/*/{out.stem}.mp4"), key=lambda p: p.stat().st_mtime)
    if not found:
        raise RenderError(f"렌더 결과를 찾지 못했습니다: {out.stem}")
    out.parent.mkdir(parents=True, exist_ok=True)
    found[-1].replace(out)
    return out
