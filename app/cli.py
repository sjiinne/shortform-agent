"""CLI 진입점. 텔레그램 봇 전까지 사람 개입은 터미널에서 받는다.

예)
  uv run python -m app.cli make --source samples/stack_lecture.pdf --concept 스택
  uv run python -m app.cli make --source samples/stack_lecture.pdf --concept 스택 --auto-approve
  uv run python -m app.cli resume <job_id>
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from app.job import load_config
from app.orchestrator import Pipeline
from app.schemas import FactReport, Plan, Research, Script, ScriptReview, Storyboard


class TerminalApprover:
    def __init__(self, auto: bool):
        self.auto = auto

    def review_outline(self, plan: Plan, research: Research) -> tuple[str, str]:
        print(f"\n===== 개요: {plan.concept} (약 {plan.target_chars / 6.5:.0f}초, {plan.num_scenes}장면) =====")
        print(f"핵심 메시지: {plan.key_message}")
        print(f"범위: {plan.scope}")
        if plan.analogy:
            tag = "새 비유 — 승인하면 이 개념의 모든 영상에 계속 쓰입니다" if plan.analogy_is_new else "기억된 비유"
            print(f"비유: {plan.analogy}  [{tag}]")
            if plan.analogy_breaks:
                print(f"  └ 실제와 다른 점: {plan.analogy_breaks}")
        for s in plan.outline:
            print(f"[{s.scene_id}] {s.purpose}: {' / '.join(s.points)}  (근거 {', '.join(s.fact_ids) or '-'})")
        web = [f for f in research.facts if f.source.startswith("web:")]
        if web:
            used = {fid for s in plan.outline for fid in s.fact_ids}
            print("웹 조사 근거 (출처를 확인해 주세요):")
            for f in web:
                mark = "개요에 사용" if f.id in used else "미사용"
                print(f"  [{f.id}] {f.statement}  — {f.source[4:]} ({mark})")
                if f.quote:
                    print(f"     {f.quote}")
        if research.gaps:
            print("자료 조사에서 다루지 않기로 한 것: " + "; ".join(research.gaps))
        if self.auto:
            print("→ 자동 승인")
            return "approve", ""
        ans = input("승인(a) / 수정 요청(r) / 취소(c)? ").strip().lower()
        if ans.startswith("r"):
            return "revise", input("수정 내용: ")
        if ans.startswith("c"):
            return "cancel", ""
        return "approve", ""

    def review_script(self, script: Script, report: FactReport, review: ScriptReview | None = None) -> tuple[str, str]:
        print(f"\n===== 대본: {script.concept} ({script.total_chars}자) =====")
        for s in script.scenes:
            print(f"[{s.scene_id}] {s.narration}\n     └ 화면: {s.visual_intent}")
        for i in report.issues:
            print(f"  ! 장면 {i.scene_id} [{i.grounding}] {i.sentence} — {i.note}")
        if review:
            mark = "통과" if review.passed() else "기준 미달(수정 한도 도달)"
            print(f"편집장: {mark} — 훅 {review.hook} 이해 {review.clarity} 흐름 {review.flow} "
                  f"개요 {review.outline_fit} / {review.summary}")
            for i in review.issues:
                print(f"  · 장면 {i.scene_id} [{i.aspect}] {i.problem} → {i.suggestion}")
            for h in review.hook_alternatives:
                print(f"  · 훅 후보: {h}")
        if report.missing_lecture_item_ids:
            print(f"  ! 누락된 필수 강의 항목: {', '.join(report.missing_lecture_item_ids)}")
        if self.auto and (report.has_errors or report.missing_lecture_item_ids):
            print("→ 사실 오류 또는 필수 내용 누락이 남아 대본 승인 대기. 자동 승인 옵션 없이 resume 하세요.")
            return "wait", ""
        if self.auto:
            print("→ 자동 승인")
            return "approve", ""
        ans = input("승인(a) / 수정 요청(r) / 취소(c)? ").strip().lower()
        if ans.startswith("r"):
            return "revise", input("수정 내용: ")
        if ans.startswith("c"):
            return "cancel", ""
        return "approve", ""

    def review_storyboard(self, board: Storyboard, script: Script) -> tuple[str, dict[int, str], set[int]]:
        narr = {s.scene_id: s.narration for s in script.scenes}
        print(f"\n===== 콘티: {board.concept} =====")
        if board.example_on_screen:
            print(f"관통 예시(화면 문구): {board.example_on_screen}")
        for sh in board.shots:
            p = sh.params
            head = f" | 단계 {p.get('step')}" if p.get("step") else ""
            print(f"\n[{sh.scene_id}] {narr.get(sh.scene_id, '')}")
            print(f"    관계 {sh.relation.type}: {sh.relation.statement}")
            print(f"    구도 {sh.layout}{head} | 주인공: {sh.focus}")
            for b in sh.build:
                print(f"      · '{b.at_word}' → {b.what}")
            for motion in sh.object_motions:
                index = motion.beat_index
                when = sh.build[index].at_word if index is not None and index < len(sh.build) else "장면 시작"
                print(f"      · {motion.name} 움직임 ({when})")
            if sh.carry:
                print(f"    이어짐: {sh.carry}")
            if sh.rewrite:
                print(f"    ✎ 대본 교체 제안: '{sh.rewrite.old}' → '{sh.rewrite.new}' ({sh.rewrite.reason})")
        proposals = {sh.scene_id for sh in board.shots if sh.rewrite}
        if self.auto:
            print("→ 자동 승인 (대본 교체 제안은 받지 않음)")
            return "approve", {}, set()
        accepted: set[int] = set()
        if proposals:
            ans = input(f"\n대본 교체 제안을 받아들일 장면 번호(쉼표로, 없으면 빈 줄) {sorted(proposals)}: ")
            accepted = {int(x) for x in ans.replace(" ", "").split(",") if x.isdigit() and int(x) in proposals}
        print("\n승인은 빈 줄. 수정할 장면은 '번호: 내용' 형식으로 한 줄씩, 끝나면 빈 줄. 취소는 c.")
        feedback: dict[int, str] = {}
        while line := input("> ").strip():
            if line.lower() == "c":
                return "cancel", {}, set()
            num, _, text = line.partition(":")
            if num.strip().isdigit():
                feedback[int(num)] = text.strip()
        return ("revise" if feedback else "approve"), feedback, accepted

    def review_scenes(self, previews: dict[int, Path]) -> dict[int, str]:
        print("\n===== 장면 미리보기 =====")
        for sid, p in previews.items():
            print(f"[{sid}] {p}")
        if self.auto:
            print("→ 자동 승인")
            return {}
        print("수정할 장면은 '번호: 내용' 형식으로 한 줄씩, 끝나면 빈 줄. 모두 승인이면 바로 빈 줄.")
        feedback: dict[int, str] = {}
        while line := input("> ").strip():
            num, _, text = line.partition(":")
            if num.strip().isdigit():
                feedback[int(num)] = text.strip()
        return feedback

    def escalate(self, message: str) -> None:
        print(f"\n[사람 확인 필요] {message}")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    ap = argparse.ArgumentParser(prog="shortform-agent")
    sub = ap.add_subparsers(dest="cmd", required=True)
    mk = sub.add_parser("make", help="새 영상 만들기")
    reference = mk.add_mutually_exclusive_group(required=True)
    reference.add_argument("--source", type=Path, help="참고자료 PDF/PPTX (강의 슬라이드, 공식 문서, 논문 등)")
    reference.add_argument("--web", action="store_true", help="첨부 없이 웹 검색으로 근거 수집")
    mk.add_argument("--concept", required=True)
    mk.add_argument("--direct", action="store_true", help="조사 결과에서 개요 호출 없이 바로 집필")
    mk.add_argument("--auto-approve", action="store_true")
    mk.add_argument("--stub", action="store_true", help="LLM 없이 전부 stub으로 실행")
    rs = sub.add_parser("resume", help="멈춘 작업 이어서 실행")
    rs.add_argument("job_id")
    rs.add_argument("--auto-approve", action="store_true")
    rs.add_argument("--stub", action="store_true")
    args = ap.parse_args()

    cfg = load_config()
    if args.stub:
        for role in cfg["agents"].values():
            role["mode"] = "stub"
    pipe = Pipeline(TerminalApprover(args.auto_approve), cfg)
    job_id = pipe.create(args.source, args.concept, direct=args.direct) if args.cmd == "make" else args.job_id
    state = pipe.run(job_id)
    print(f"\njob {job_id}: {state.value}")


if __name__ == "__main__":
    main()
