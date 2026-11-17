"""공용 개념 지식(concepts/*.yaml)과 비유 기억을 에이전트 프롬프트용 요약으로 만든다."""

from __future__ import annotations

from functools import lru_cache

import yaml

from app.job import ROOT
from app.memory import AnalogyMemory

CONCEPTS_DIR = ROOT / "concepts"


@lru_cache
def load_concepts() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for f in sorted(CONCEPTS_DIR.glob("*.yaml")):
        out.update(yaml.safe_load(f.read_text(encoding="utf-8")) or {})
    return out


def _norm(s: str) -> str:
    return s.lower().replace(" ", "").replace("-", "").replace("_", "")


def concept_key(concept: str) -> str:
    """개념 지식에 있으면 그 id(예: rag), 없으면 정규화한 이름. 비유 기억의 키로 쓴다."""
    key = _norm(concept)
    for cid, c in load_concepts().items():
        if key in {_norm(cid), *(_norm(a) for a in c.get("aliases", []))}:
            return cid
    return key


def concept_type(concept: str) -> str | None:
    """영상 구조가 비슷한 개념끼리 묶는 유형(과정형, 단위·양형, 현상·오해형). 예시 세트를 고를 때 쓴다."""
    c = load_concepts().get(concept_key(concept))
    return c.get("type") if c else None


def _name(cid: str) -> str:
    c = load_concepts().get(cid)
    return c["aliases"][0] if c else cid


def knowledge_brief(concept: str, memory: AnalogyMemory | None = None, *, with_analogies: bool = True) -> str:
    memory = memory or AnalogyMemory()
    cid = concept_key(concept)
    c = load_concepts().get(cid)
    lines: list[str] = []
    if c:
        lines += [f"개념 지식({cid}, 사람이 검토한 기준):", f"- 정의: {c['definition']}"]
        lines += [f"- 핵심: {p}" for p in c.get("key_points", [])]
        for m in c.get("misconceptions", []):
            lines.append(f"- 자주 생기는 오해: {m['wrong']} → 바른 설명: {m['right']}")
        for pre in c.get("prerequisites", []):
            used = memory.get(pre)
            how = f" (이 개념에 쓰는 비유: {used['analogy']})" if used else ""
            lines.append(f"- 전제 개념: {_name(pre)}{how}")
    else:
        lines.append("개념 지식: 이 개념은 아직 검토된 기준이 없다. 참고자료에 근거해서만 쓴다.")

    if not with_analogies:
        return "\n".join(lines)

    used = memory.get(cid)
    lines.append("")
    if used:
        lines.append(f"비유 기억: 이 개념은 이전 영상에서 '{used['analogy']}' 비유를 썼다. 같은 비유를 그대로 쓴다.")
        if used.get("breaks"):
            lines.append(f"- 이 비유가 실제와 달라지는 지점: {used['breaks']}")
    else:
        if c and c.get("analogies"):
            lines.append("비유 후보(검토됨):")
            lines += [f"- {a['text']} / 달라지는 지점: {a['breaks']}" for a in c["analogies"]]
        others = [f"{v['analogy']}({_name(k)})" for k, v in memory.all().items() if k != cid]
        if others:
            lines.append("다른 개념에 이미 쓴 비유(이 개념에는 쓰지 말 것): " + ", ".join(others))
    return "\n".join(lines)
