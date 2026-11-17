"""작업(job) 하나의 상태와 산출물 관리.

- 상태는 SQLite에 기록해서 봇/프로세스가 재시작돼도 이어갈 수 있게 한다.
- 산출물(plan.json, script.json, audio/, scenes/ ...)은 jobs/<id>/ 아래 파일로 남긴다.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from enum import Enum
from pathlib import Path
from typing import TypeVar

import yaml
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
M = TypeVar("M", bound=BaseModel)


def load_env() -> None:
    """프로젝트 루트의 .env(KEY=VALUE)를 환경변수로 읽는다. 이미 설정된 값은 덮어쓰지 않는다."""
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


def load_config() -> dict:
    load_env()
    return yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))


class State(str, Enum):
    CREATED = "CREATED"
    INGESTED = "INGESTED"
    RESEARCHED = "RESEARCHED"  # 1단계 끝: 자료조사·핵심 파악
    OUTLINED = "OUTLINED"      # 2단계 끝: 개요
    AWAIT_OUTLINE_APPROVAL = "AWAIT_OUTLINE_APPROVAL"
    SCRIPTED = "SCRIPTED"
    FACT_CHECKED = "FACT_CHECKED"
    AWAIT_SCRIPT_APPROVAL = "AWAIT_SCRIPT_APPROVAL"
    STORYBOARDED = "STORYBOARDED"  # 4단계 시작: 대본에 맞춘 화면 구성(콘티)
    AWAIT_STORYBOARD_APPROVAL = "AWAIT_STORYBOARD_APPROVAL"
    VOICED = "VOICED"
    SPECCED = "SPECCED"
    PREVIEWED = "PREVIEWED"
    AWAIT_SCENE_REVIEW = "AWAIT_SCENE_REVIEW"
    FINAL_RENDERED = "FINAL_RENDERED"
    DONE = "DONE"
    ESCALATED = "ESCALATED"  # 사람이 판단해야 하는 실패
    CANCELLED = "CANCELLED"


class JobStore:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                concept TEXT NOT NULL,
                source TEXT NOT NULL,
                state TEXT NOT NULL,
                note TEXT DEFAULT '',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )"""
        )
        self.conn.commit()

    def create(self, concept: str, source: str) -> str:
        job_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        now = time.time()
        self.conn.execute(
            "INSERT INTO jobs VALUES (?,?,?,?,?,?,?)",
            (job_id, concept, source, State.CREATED.value, "", now, now),
        )
        self.conn.commit()
        return job_id

    def get(self, job_id: str) -> dict:
        row = self.conn.execute(
            "SELECT id, concept, source, state, note FROM jobs WHERE id=?", (job_id,)
        ).fetchone()
        if row is None:
            raise KeyError(job_id)
        return dict(zip(["id", "concept", "source", "state", "note"], row))

    def set_state(self, job_id: str, state: State, note: str = "") -> None:
        self.conn.execute(
            "UPDATE jobs SET state=?, note=?, updated_at=? WHERE id=?",
            (state.value, note, time.time(), job_id),
        )
        self.conn.commit()


class Job:
    """한 작업의 산출물 폴더와 비용 기록."""

    def __init__(self, job_id: str, concept: str, source: Path, jobs_dir: Path):
        self.id = job_id
        self.concept = concept
        self.source = source
        self.dir = jobs_dir / job_id
        for sub in ("audio", "scenes", "preview", "final"):
            (self.dir / sub).mkdir(parents=True, exist_ok=True)

    # ---- 산출물 ----
    def save(self, name: str, model: BaseModel | list[BaseModel]) -> Path:
        path = self.dir / f"{name}.json"
        if isinstance(model, list):
            data = [m.model_dump() for m in model]
        else:
            data = model.model_dump()
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def load(self, name: str, cls: type[M]) -> M:
        return cls.model_validate_json((self.dir / f"{name}.json").read_text(encoding="utf-8"))

    def load_list(self, name: str, cls: type[M]) -> list[M]:
        data = json.loads((self.dir / f"{name}.json").read_text(encoding="utf-8"))
        return [cls.model_validate(d) for d in data]

    def has(self, name: str) -> bool:
        return (self.dir / f"{name}.json").exists()

    # ---- 비용 ----
    @property
    def cost_path(self) -> Path:
        return self.dir / "cost.json"

    def add_cost(self, role: str, usd: float, tokens_in: int = 0, tokens_out: int = 0) -> float:
        data = {"total_usd": 0.0, "calls": []}
        if self.cost_path.exists():
            data = json.loads(self.cost_path.read_text())
        data["calls"].append({"role": role, "usd": usd, "in": tokens_in, "out": tokens_out})
        data["total_usd"] = round(data["total_usd"] + usd, 6)
        self.cost_path.write_text(json.dumps(data, indent=2))
        return data["total_usd"]

    def total_cost(self) -> float:
        if not self.cost_path.exists():
            return 0.0
        return json.loads(self.cost_path.read_text())["total_usd"]
