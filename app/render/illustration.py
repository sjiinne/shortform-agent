"""HyperFrames 삽화 요청과 작업별 생성 한도."""

import fcntl
import json
import logging
import re
import shutil
from io import BytesIO
from pathlib import Path
from typing import Callable

from PIL import Image

from app.adapters.llm import prompt
from app.job import ROOT, Job

log = logging.getLogger(__name__)
STYLE_REFERENCE = ROOT / "assets" / "illustration-style.png"


def gallery() -> dict[str, Path]:
    folder = ROOT / "samples" / "hook_style_gallery"
    return {p.stem: p for p in sorted(folder.glob("*.png"))
            if re.fullmatch(r"[0-9]{2}_[a-z]+", p.stem)}


def reference_paths(ids: list[str]) -> list[Path]:
    available = gallery()
    selected = [available[key] for key in dict.fromkeys(ids) if key in available][:2]
    return selected or [STYLE_REFERENCE]


def reuse(job: Job, scene_id: int, reference_id: str) -> bool:
    source = gallery().get(reference_id)
    if source is None:
        return False
    folder = job.dir / "illustrations"
    folder.mkdir(exist_ok=True)
    asset = folder / f"{scene_id}.png"
    with (folder / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not asset.exists() and not asset.with_suffix(".request.json").exists():
            temp = asset.with_suffix(".tmp")
            shutil.copyfile(source, temp)
            temp.replace(asset)
    return True


def build_prompt(brief: dict, rect: tuple[int, int, int, int], paper: str, accent: str, layout: str = "") -> str:
    x, y, width, height = rect
    return (
        f"{prompt('illustration')}\n"
        f"{prompt('illustration_content')}\n"
        f"종이 배경색 {paper}, 이번 장 강조색 {accent}.\n"
        f"1080×1920 영상 내 삽화 영역: x={x}, y={y}, 폭={width}, 높이={height} (9:16, 프레임 전체). "
        f"{layout}\n\n"
        f"장면 명세 (그림의 내용에만 사용):\n{json.dumps(brief, ensure_ascii=False, indent=2)}"
    )


def build_hook_prompt(situation: dict[str, str]) -> str:
    return (
        "9:16 세로 화면 전체를 채우는 훅 삽화 한 컷을 그린다. "
        "아래 상황과 핵심 단서가 첫눈에 읽히도록 구도, 카메라 시점, 인물 크기와 배치를 직접 정한다. "
        "첨부 이미지는 색감과 단순한 평면 화풍만 참고하고 소재나 배치는 따라 하지 않는다. "
        "크림과 베이지, 탁한 테라코타와 청록의 넓은 단색 면을 쓰고 의미를 전달하는 표정과 행동을 선명하게 그린다. "
        "상황 설명에 위치나 말풍선 배치 지시가 섞여 있어도 적용하지 않는다. "
        "글자, 숫자, 로고, UI, 말풍선, 캡션은 그리지 않는다.\n\n"
        f"{prompt('illustration_content')}\n"
        + json.dumps(situation, ensure_ascii=False, indent=2)
    )


def assets(job: Job) -> dict[int, Path]:
    return {
        int(path.stem): path
        for path in (job.dir / "illustrations").glob("*.png")
        if not path.with_suffix(".rejected").exists()
    }


def pending(job: Job, candidates: list[int], limit: int) -> list[int]:
    attempted = {p.name.removesuffix(".request.json") for p in
                 (job.dir / "illustrations").glob("*.request.json")}
    remaining = max(0, min(2, limit) - len(attempted))
    return [sid for sid in candidates if str(sid) not in attempted][:remaining]


def reject(job: Job, scene_ids: set[int]) -> None:
    for scene_id, path in assets(job).items():
        if scene_id in scene_ids:
            path.with_suffix(".rejected").touch()


def generate_once(job: Job, scene_id: int, limit: int, model: str, text: str, reference: bytes,
                  generate: Callable[[Job, str, str, bytes], bytes]) -> Path | None:
    folder = job.dir / "illustrations"
    folder.mkdir(exist_ok=True)
    asset = folder / f"{scene_id}.png"
    request = asset.with_suffix(".request.json")
    with (folder / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if asset.is_file():
            return None if asset.with_suffix(".rejected").exists() else asset
        if request.exists() or len(list(folder.glob("*.request.json"))) >= min(2, max(0, limit)):
            return None
        # 응답 수신 전에 프로세스가 멈춰도 재개 시 같은 요청을 결제하지 않는다.
        request.write_text(json.dumps({"model": model, "prompt": text}, ensure_ascii=False, indent=2),
                           encoding="utf-8")
        try:
            raw = generate(job, model, text, reference)
            with Image.open(BytesIO(raw), formats=["PNG"]) as img:
                width, height = img.size
                if width < 640 or abs(width / height - 9 / 16) > 0.05:
                    raise ValueError("삽화 해상도 또는 종횡비가 합성 영역에 맞지 않습니다.")
                img.verify()
            temp = asset.with_suffix(".tmp")
            temp.write_bytes(raw)
            temp.replace(asset)
            return asset
        except Exception as exc:
            log.warning("장면 %s 삽화 생성 실패, 기존 템플릿 사용 (%s)", scene_id, type(exc).__name__)
            return None
