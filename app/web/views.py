"""작업 폴더의 산출물을 웹 화면용 JSON으로 묶는다.

단계 진행은 상태값 대신 산출물 파일로 판단한다. 터미널(CLI)로 만든 옛 작업도 같은 화면에서 보이게 하기 위해서다.
"""

from __future__ import annotations

import json
import stat
from pathlib import Path

# (키, 화면 이름, 끝났다고 보는 산출물(| 는 그중 하나), 승인 단계면 기다리는 상태)
STAGES: list[tuple[str, str, str, str | None]] = [
    ("ingest", "자료 읽기", "pages.json", None),
    ("research", "자료조사", "research.json", None),
    ("outline", "개요", "plan.json", None),
    ("outline_ok", "개요 승인", "script.json", "AWAIT_OUTLINE_APPROVAL"),
    ("script", "대본·편집장 검토", "review.json", None),
    ("script_ok", "대본 승인", "storyboard.json", "AWAIT_SCRIPT_APPROVAL"),
    ("storyboard", "콘티", "storyboard.json", None),
    ("storyboard_ok", "콘티 승인", "audio.json", "AWAIT_STORYBOARD_APPROVAL"),
    ("voice", "음성", "audio.json", None),
    ("preview", "미리보기 렌더", "preview/preview.mp4|preview/scene_01.png|preview/scene_01.mp4", None),
    ("scenes_ok", "장면 검토", "final.mp4", "AWAIT_SCENE_REVIEW"),
    ("final", "최종 렌더", "final.mp4", None),
]

AWAIT_STAGE = {s[3]: s[0] for s in STAGES if s[3]}  # 상태 → 승인 단계 키
APPROVAL_STAGE = {"AWAIT_OUTLINE_APPROVAL": "outline", "AWAIT_SCRIPT_APPROVAL": "script",
                  "AWAIT_STORYBOARD_APPROVAL": "storyboard", "AWAIT_SCENE_REVIEW": "scenes"}
TERMINAL = {"DONE", "CANCELLED"}


def _read(d: Path, name: str):
    p = d / f"{name}.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def stages(d: Path, state: str, running: bool) -> list[dict]:
    direct = (d / "direct.json").exists()
    out, current_found = [], False
    for key, label, marker, await_state in STAGES:
        done = any((d / m).exists() for m in marker.split("|"))
        if key == "outline_ok" and direct:
            out.append({"key": key, "label": label, "status": "skipped"})
            continue
        if key == "outline" and direct:
            label = "개요(대본에서 생성)"
        if state == "DONE" or (done and not current_found):
            status = "done"
        elif not current_found:
            current_found = True
            if await_state and state == await_state:
                status = "waiting"
            elif state == "ESCALATED":
                status = "failed"
            elif state == "CANCELLED":
                status = "cancelled"
            elif running:
                status = "running"
            else:
                status = "paused"
        else:
            status = "pending"
        out.append({"key": key, "label": label, "status": status})
    return out


def cost_summary(d: Path) -> dict:
    data = _read(d, "cost") or {"total_usd": 0.0, "calls": []}
    by_role: dict[str, dict] = {}
    for c in data.get("calls", []):
        r = by_role.setdefault(c["role"], {"role": c["role"], "usd": 0.0, "calls": 0, "in": 0, "out": 0})
        r["usd"] += c.get("usd", 0.0)
        r["calls"] += 1
        r["in"] += c.get("in", 0)
        r["out"] += c.get("out", 0)
    return {"total": data.get("total_usd", 0.0), "by_role": sorted(by_role.values(), key=lambda r: -r["usd"])}


def job_cost(d: Path) -> float:
    return (_read(d, "cost") or {}).get("total_usd", 0.0)


def job_summary(row: dict, jobs_dir: Path, running: str | None, queued: list[str]) -> dict:
    d = jobs_dir / row["id"]
    metadata = _read(d, "title")
    title = metadata.get("title") if isinstance(metadata, dict) else None
    return {
        "id": row["id"], "concept": row["concept"], "title": title or row["concept"], "state": row["state"], "note": row.get("note") or "",
        "created_at": row["created_at"], "updated_at": row["updated_at"], "conv_id": row.get("conv_id"),
        "cost": job_cost(d),
        "running": running == row["id"], "queued": row["id"] in queued,
        "has_final": (d / "final.mp4").is_file(),
        "awaiting": APPROVAL_STAGE.get(row["state"]),
    }


def original_production_cost(d: Path) -> float | None:
    revision = _read(d, "revision")
    if isinstance(revision, dict):
        original_cost = revision.get("original_cost")
        if isinstance(original_cost, (int, float)) and 0 <= original_cost < float("inf"):
            return original_cost
    return None


def thumbnail_info(directory: Path) -> dict[str, str | None]:
    thumbnail = directory / "thumbnail.jpg"
    try:
        info = thumbnail.stat()
    except FileNotFoundError:
        return {"thumbnail": None, "thumbnail_version": None}
    if not stat.S_ISREG(info.st_mode):
        return {"thumbnail": None, "thumbnail_version": None}
    return {"thumbnail": thumbnail.name, "thumbnail_version": f"{info.st_mtime_ns}-{info.st_size}"}


def gallery_video(summary: dict, jobs_dir: Path, featured: bool) -> dict:
    d = jobs_dir / summary["id"]
    inherited = original_production_cost(d)
    known = inherited is not None or (_read(d, "cost") or {}).get("total_usd") is not None
    return {
        "id": summary["id"],
        "concept": summary["concept"],
        "title": summary.get("title") or summary["concept"],
        "featured": featured,
        **thumbnail_info(d),
        "production_cost": summary["cost"] + (inherited or 0) if known else None,
    }


def job_detail(row: dict, jobs_dir: Path, running: str | None, queued: list[str], cfg: dict) -> dict:
    d = jobs_dir / row["id"]
    out = job_summary(row, jobs_dir, running, queued)
    src = Path(row["source"]) if row["source"] else None
    out["source_name"] = src.name if src and src.is_file() else None
    out["direct"] = (d / "direct.json").exists()
    out["stages"] = stages(d, row["state"], out["running"])
    out["cost_detail"] = cost_summary(d)
    original_cost = original_production_cost(d)
    if original_cost is not None:
        out["original_cost"] = original_cost
    out["budget"] = cfg["budget"]["per_video_usd"]
    art = {name: _read(d, name) for name in
           ("research", "plan", "script", "review", "factcheck", "storyboard", "web_sources")}
    audio = _read(d, "audio") or []
    art["audio"] = [{"scene_id": a["scene_id"], "duration": a["duration"]} for a in audio]
    out["artifacts"] = art
    # HTML 렌더러는 장면별 정지 화면(png), 옛 Manim 렌더러는 장면별 영상(mp4)
    previews = sorted(p.name for p in (d / "preview").glob("scene_*.png")) \
        or sorted(p.name for p in (d / "preview").glob("scene_*.mp4"))
    out["previews"] = [f"preview/{n}" for n in previews]
    out["preview_video"] = "preview/preview.mp4" if (d / "preview" / "preview.mp4").exists() else None
    out["final_video"] = "final.mp4" if (d / "final.mp4").exists() else None
    out["final_srt"] = "final.srt" if (d / "final.srt").exists() else None
    out.update(thumbnail_info(d))
    return out
