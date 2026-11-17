"""비유 기억 저장소.

같은 개념에는 늘 같은 비유를 쓰고, 한 비유를 여러 개념에 쓰지 않도록
"어떤 개념에 어떤 비유를 썼는지"를 남긴다. 영상이 완성(DONE)된 뒤에만 기록한다.

지금은 memory/analogies.json 파일이다. gbrain을 붙이면 이 클래스의 get/all/record만
gbrain 조회와 저장으로 바꾸면 된다. 다른 모듈은 이 세 메서드만 쓴다.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from app.job import ROOT


class AnalogyMemory:
    def __init__(self, path: Path | None = None):
        self.path = path or ROOT / "memory" / "analogies.json"

    def _read(self) -> dict[str, dict]:
        if not self.path.exists():
            return {}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def get(self, concept_key: str) -> dict | None:
        return self._read().get(concept_key)

    def all(self) -> dict[str, dict]:
        return self._read()

    def record(self, concept_key: str, concept: str, analogy: str, breaks: str | None, job_id: str) -> None:
        data = self._read()
        prev = data.get(concept_key)
        if prev and prev["analogy"] == analogy:
            prev["jobs"] = sorted(set(prev.get("jobs", [])) | {job_id})
        else:
            data[concept_key] = {"concept": concept, "analogy": analogy, "breaks": breaks,
                                 "jobs": [job_id], "since": date.today().isoformat()}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
