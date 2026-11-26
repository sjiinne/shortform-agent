"""품질 측정: 예시가 없는 개념들을 사람 승인 없이 콘티까지 돌리고, 단계별 지표와 결과물을 한 보고서로 모은다.

사람은 보고서의 결과물(개요, 대본, 콘티)에 단계별 점수(1~5)와 한 줄 의견을 단다.
지표와 점수를 함께 보고 어느 단계에 사람 승인을 둘지 정한다(늘 괜찮은 단계는 자동, 자주 고치는 단계는 승인).

실행: uv run python scripts/measure.py            (기본 3개 개념, 실제 LLM 호출: 비용 발생)
      uv run python scripts/measure.py --stub     (LLM 없이 배관만 확인)
결과: jobs/measure/<시각>/report.md, metrics.json
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.cli import TerminalApprover  # noqa: E402
from app.job import load_config  # noqa: E402
from app.orchestrator import Pipeline  # noqa: E402
from app.script_rules import check_script  # noqa: E402

DL = Path.home() / "Downloads"
DEFAULT = [  # (개념, 근거 자료) 예시 세트가 없는 개념만
    ("임베딩", DL / "3주차_기억과RAG_강의슬라이드.pdf"),
    ("에이전트", DL / "1주차_AI에이전트의_이해와_문제발굴.pdf"),
    ("컨텍스트 윈도우", DL / "3주차_기억과RAG_강의슬라이드.pdf"),
]
STAGES = ["researcher", "outliner", "scriptwriter", "reviewer", "storyboarder"]


class StopAtStoryboard(Exception):
    """콘티가 나오면 멈춘다(음성·렌더는 측정 대상이 아니다)."""


class MeasureApprover(TerminalApprover):
    """개요·대본은 자동 승인, 콘티 승인 단계에서 멈춘다. 사람에게 물을 일(escalate)은 기록한다."""

    def __init__(self):
        super().__init__(auto=True)
        self.escalations: list[str] = []

    def review_storyboard(self, board, script):
        raise StopAtStoryboard()

    def escalate(self, message: str) -> None:
        self.escalations.append(message)
        super().escalate(message)


class FailureLog(logging.Handler):
    """'<역할> 출력 검증 실패(시도 n): 이유' 경고를 역할별로 모은다."""

    PAT = re.compile(r"^(\w+) 출력 검증 실패\(시도 (\d+)\): (.*)$", re.S)

    def __init__(self):
        super().__init__(logging.WARNING)
        self.items: list[tuple[str, str]] = []

    def emit(self, record):
        if m := self.PAT.match(record.getMessage()):
            self.items.append((m.group(1), m.group(3).strip()))


def load(job_dir: Path, name: str):
    p = job_dir / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def metrics(job_dir: Path, fails: list[tuple[str, str]], escalations: list[str], cfg: dict) -> dict:
    cost = load(job_dir, "cost") or {}
    calls = cost.get("calls", cost if isinstance(cost, list) else [])
    by_role = defaultdict(lambda: {"calls": 0, "usd": 0.0, "out_tokens": 0})
    for c in calls:
        r = by_role[c["role"]]
        r["calls"] += 1
        r["usd"] += c.get("usd", 0)
        r["out_tokens"] += c.get("out", 0)
    fail_by = defaultdict(list)
    for role, why in fails:
        fail_by[role].append(why)
    script, review, board, plan = (load(job_dir, n) for n in ("script", "review", "storyboard", "plan"))
    m = {"total_usd": round(sum(r["usd"] for r in by_role.values()), 4),
         "roles": {k: {**v, "usd": round(v["usd"], 4), "validation_failures": len(fail_by.get(k, []))}
                   for k, v in by_role.items()},
         "failure_reasons": {k: v for k, v in fail_by.items()}, "escalations": escalations,
         "reached": "storyboard" if board else "script" if script else "outline" if plan else "research"}
    if plan:
        m["outline"] = {"scenes": plan.get("num_scenes"), "target_chars": plan.get("target_chars"),
                        "analogy": plan.get("analogy"), "mnemonic": plan.get("mnemonic")}
    if script:
        narr = [s["narration"] for s in script["scenes"]]
        chars = sum(map(len, narr))
        m["script"] = {"chars": chars, "est_sec": round(chars / 6.5, 1),
                       "rule_violations": check_script(narr, (plan or {}).get("mnemonic"), cfg["tts"].get("pronounce"))}
    if review:
        m["review"] = {"rounds": by_role.get("reviewer", {}).get("calls", 0),
                       "scores": {k: review.get(k) for k in ("hook", "clarity", "flow", "outline_fit")},
                       "must": [f"{i['scene_id']}장 [{i['aspect']}] {i['problem']}" for i in review.get("issues", [])
                                if i.get("severity") == "must"],
                       "nice": len([i for i in review.get("issues", []) if i.get("severity") != "must"]),
                       "fact_errors": [f"{f['scene_id']}장 {f['sentence']}: {f['note']}" for f in review.get("fact_issues", [])
                                       if f.get("grounding") == "error"]}
    if board:
        shots = board["shots"]
        m["storyboard"] = {"shots": len(shots), "layouts": dict(Counter(s["layout"] for s in shots)),
                           "fallback": [f"{s['scene_id']}장 {s['relation']['type']}" for s in shots
                                        if s["layout"] == "Chapter:board"],
                           "rewrites": [s["scene_id"] for s in shots if s.get("rewrite")]}
    return m


def section(concept: str, job_id: str, job_dir: Path, m: dict) -> str:
    plan, script, board = (load(job_dir, n) for n in ("plan", "script", "storyboard"))
    L = [f"## {concept}  (`{job_id}`)\n", f"- 도달 단계: **{m['reached']}** · 비용 **${m['total_usd']}**"]
    roles = " · ".join(f"{k} {v['calls']}회 ${v['usd']} (검증 실패 {v['validation_failures']})" for k, v in m["roles"].items())
    L.append(f"- 호출: {roles}")
    if m["escalations"]:
        L.append("- **사람 확인 필요(멈춤)**: " + " / ".join(e[:200] for e in m["escalations"]))
    for role, why in m["failure_reasons"].items():
        L.append(f"- {role} 검증 실패 이유: " + " / ".join(w[:160] for w in why))
    if plan:
        L += ["\n### 개요", f"- 핵심 메시지: {plan['key_message']}", f"- 외우기 공식: {' · '.join(plan.get('mnemonic') or [])}"
              f" · 관통 예시: {plan.get('example')} · 비유: {plan.get('analogy') or '-'}", "",
              "| 장 | 역할 | 말할 내용 |", "|---|---|---|"]
        L += [f"| {s['scene_id']} | {s['purpose']} | {' / '.join(s['points'])} |" for s in plan["outline"]]
        L.append("\n> **개요 점수(1~5)**: ___  · 의견: ")
    if script:
        s = m["script"]
        L += [f"\n### 대본 ({s['chars']}자, 약 {s['est_sec']}초)", "", "| 장 | 내레이션 |", "|---|---|"]
        L += [f"| {x['scene_id']} | {x['narration']} |" for x in script["scenes"]]
        if r := m.get("review"):
            L.append(f"\n- 편집장: {r['rounds']}회 검토, 마지막 점수 {r['scores']}, 반드시 고칠 것 {len(r['must'])}개, "
                     f"있으면 좋은 것 {r['nice']}개, 사실 오류 {len(r['fact_errors'])}개")
            L += [f"  - must: {x}" for x in r["must"]] + [f"  - 사실 오류: {x}" for x in r["fact_errors"]]
        if s["rule_violations"]:
            L += ["- 규칙 검사 위반(최종 대본):"] + [f"  - {v}" for v in s["rule_violations"]]
        L.append("\n> **대본 점수(1~5)**: ___  · 의견: ")
    if board:
        b = m["storyboard"]
        L += [f"\n### 콘티 ({b['shots']}장, 범용 무대 {len(b['fallback'])}장)", "", "| 장 | 관계 → 구도 | 주인공 | 화면 |", "|---|---|---|---|"]
        for sh in board["shots"]:
            stage = (sh.get("params") or {}).get("stage") or {}
            brief = json.dumps(stage, ensure_ascii=False)
            L.append(f"| {sh['scene_id']} | {sh['relation']['type']} → {sh['layout']} | {sh['focus']} | {brief[:110]} |")
        L.append("\n> **콘티 점수(1~5)**: ___  · 의견: ")
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stub", action="store_true", help="LLM 없이 배관만 확인")
    ap.add_argument("--only", nargs="*", help="측정할 개념 이름(기본: 전부)")
    ap.add_argument("--resume", nargs="*", default=[], help="멈춘 작업 id: 조사·개요는 그대로 두고 개요 승인 다음(대본)부터 다시")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    cfg = load_config()
    if args.stub:
        for role in cfg["agents"].values():
            role["mode"] = "stub"
        cfg["paths"]["db"] = "jobs/test.sqlite3"  # 시험 작업이 실제 작업 목록에 섞이지 않게
    out = ROOT / "jobs" / "measure" / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    sections, allm = [], {}
    jobs = [(None, None, j) for j in args.resume] or [(c, s, None) for c, s in DEFAULT]
    for concept, src, resume_id in jobs:
        if args.only and concept not in args.only:
            continue
        fails = FailureLog()
        logging.getLogger().addHandler(fails)
        approver = MeasureApprover()
        pipe = Pipeline(approver, cfg)
        if resume_id:  # 개요까지 쓴 작업을 개요 승인 단계로 되돌려 대본부터 다시
            from app.job import State
            job_id, concept = resume_id, pipe.store.get(resume_id)["concept"]
            pipe.store.set_state(job_id, State.AWAIT_OUTLINE_APPROVAL, "measure: 대본부터 다시")
            job_dir0 = ROOT / cfg["paths"]["jobs_dir"] / job_id
            for name in ("script", "review", "factcheck", "storyboard", "fallback_stages"):
                (job_dir0 / f"{name}.json").unlink(missing_ok=True)
        else:
            job_id = pipe.create(src, concept)
        try:
            state = pipe.run(job_id).value
        except StopAtStoryboard:
            state = "STORYBOARDED"
        logging.getLogger().removeHandler(fails)
        job_dir = ROOT / cfg["paths"]["jobs_dir"] / job_id
        m = metrics(job_dir, fails.items, approver.escalations, cfg) | {"job": job_id, "state": state}
        allm[concept] = m
        sections.append(section(concept, job_id, job_dir, m))
        (out / "metrics.json").write_text(json.dumps(allm, ensure_ascii=False, indent=1), encoding="utf-8")
    total = round(sum(m["total_usd"] for m in allm.values()), 4)
    head = [f"# 품질 측정 {out.name}{' (stub)' if args.stub else ''}\n",
            f"개념 {len(allm)}개, 총비용 ${total}. 사람 승인 없이 콘티까지 자동 진행(개요·대본 자동 승인, 편집장 반려 최대 "
            f"{cfg['review']['max_rounds']}회).\n",
            "| 개념 | 도달 | 비용 | 검증 실패(개요/대본/콘티) | 편집장 회수 | 편집장 must | 범용 무대 |", "|---|---|---|---|---|---|---|"]
    for c, m in allm.items():
        vf = "/".join(str(m["roles"].get(r, {}).get("validation_failures", 0)) for r in ("outliner", "scriptwriter", "storyboarder"))
        rv = m.get("review", {})
        head.append(f"| {c} | {m['reached']} | ${m['total_usd']} | {vf} | {rv.get('rounds', '-')} | {len(rv.get('must', []))} | "
                    f"{len(m.get('storyboard', {}).get('fallback', []))} |")
    head.append("\n점수 기준: 5 그대로 써도 됨 · 4 한두 군데 손보면 됨 · 3 여러 군데 고쳐야 함 · 2 다시 써야 함 · 1 방향부터 틀림\n")
    (out / "report.md").write_text("\n".join(head) + "\n" + "\n".join(sections), encoding="utf-8")
    print(f"\n보고서: {out / 'report.md'}  (총비용 ${total})")


if __name__ == "__main__":
    main()
