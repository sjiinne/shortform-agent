"""예시 세트(concepts/examples/<개념>/)의 개요·대본·콘티를 사람이 읽기 좋은 README.md로 만든다.
실행: uv run python scripts/example_readme.py rag token hallucination"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.schemas import Plan, Research, Script, Storyboard  # noqa: E402


def _fmt(v) -> str:
    """콘티 무대 파라미터를 사람이 읽기 좋게: 조각은 '|'로, 필드는 '·'로 잇는다."""
    if isinstance(v, dict):
        if set(v) >= {"label"} and len(v) <= 2 and "icon" in v:
            return str(v["label"])
        return " · ".join(f"{k} {_fmt(x)}" for k, x in v.items())
    if isinstance(v, list):
        return " | ".join(_fmt(x).strip() or "␣" for x in v)
    return f"'{v}'" if isinstance(v, str) else str(v)


for key in sys.argv[1:]:
    D = Path("concepts/examples") / key
    meta = json.loads((D / "meta.json").read_text(encoding="utf-8"))
    plan = Plan.model_validate_json((D / "plan.json").read_text())
    script = Script.model_validate_json((D / "script.json").read_text())
    board = Storyboard.model_validate_json((D / "storyboard.json").read_text())
    res = Research.model_validate_json((D / "research.json").read_text())
    narr = {s.scene_id: s.narration for s in script.scenes}
    total = sum(len(n) for n in narr.values())
    L = [f"# 예시 세트: {plan.concept} ({meta.get('type', '')})\n",
         f"검토 상태: {'사람 검토 완료' if meta.get('reviewed') else '사람 검토 전'} · Claude Code 작성 · 실제 검증기 통과\n",
         "## 1. 개요 (담을 정보와 순서)\n", f"- **핵심 메시지**: {plan.key_message}", f"- **범위**: {plan.scope}",
         f"- **외우기 공식**: {' · '.join(plan.mnemonic) or '없음 (정리 장에서 핵심 한 문장으로 압축)'}" + (f" ({plan.mnemonic_source})" if plan.mnemonic_source else ""),
         f"- **관통 예시**: {plan.example}\n", "| 장 | 역할 | 말할 내용 | 근거 |\n|---|---|---|---|"]
    L += [f"| {s.scene_id} | {s.purpose} | {' / '.join(s.points)} | {', '.join(s.fact_ids)} |" for s in plan.outline]
    used = {f for s in plan.outline for f in s.fact_ids}
    L.append("\n근거 사실: " + " ".join(f"**{f.id}**({f.source}) {f.statement}" for f in res.facts if f.id in used))
    L += [f"\n## 2. 대본 ({total}자, 약 {total / 6.5:.0f}초)\n", "| 장 | 내레이션 |\n|---|---|"]
    L += [f"| {s.scene_id} | {s.narration} |" for s in script.scenes]
    L.append(f"\n## 3. 콘티 (화면 구성)\n\n관통 예시 화면 문구: **{board.example_on_screen}** · 장마다 제목·꼬리표·진행 표시 없음\n")
    for sh in board.shots:
        L += [f"### {sh.scene_id}.", f"> {narr[sh.scene_id]}\n", f"- **관계** `{sh.relation.type}`: {sh.relation.statement}",
              f"- **구도** `{sh.layout}` · **주인공**: {sh.focus}"]
        stage = (sh.params or {}).get("stage") or {}
        if stage:
            L.append(f"- **화면 내용**: {_fmt(stage)}")
        L += [f"  - '{b.at_word}' → {b.what}" for b in sh.build]
        if sh.carry:
            L.append(f"- **이어짐**: {sh.carry}")
        L.append("")
    (D / "README.md").write_text("\n".join(L), encoding="utf-8")
    print("ok", D / "README.md")
