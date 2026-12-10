"""Flag semantic risks before rendering, then review and repair only the flagged shots."""
from __future__ import annotations

import json
import logging
import re

from openai import APIError
from pydantic import BaseModel, Field

from app.adapters.llm import BudgetExceeded, prompt
from app.render.catalog import CHAPTER_MODES, catalog_text, validate_shot
from app.schemas import Storyboard

log = logging.getLogger(__name__)
ORDER_CUES = re.compile(r"먼저|그다음|그 다음|차례로|순서대로|단계별|한 뒤|하고 나서|이후|마지막으로")
COUNT_LABEL = re.compile(r"(?:한|두|세|네|다섯|몇|\d+)\s*(?:가지|개|유형)")


class Finding(BaseModel):
    scene_id: int
    feedback: str = Field(min_length=1, max_length=400)


class Review(BaseModel):
    findings: list[Finding] = Field(default_factory=list, max_length=2)


def _composition(shot):
    stage = shot.params.get("stage") or {}
    kind = shot.layout.removeprefix("Chapter:")
    default_mode = CHAPTER_MODES.get(kind, (None,))[0]
    if kind == "board":
        default_mode = "nodes" if stage.get("layout") == "ring" else "cards"
    return (shot.layout, stage.get("layout", "row" if kind == "board" else None),
            stage.get("mode", default_mode), bool(stage.get("wide")), bool(stage.get("continuous")))


def _repeat_pairs(board, editable):
    pairs = {}
    shots = sorted(board.shots, key=lambda shot: shot.scene_id)
    for index, later in enumerate(shots):
        later_intent = later.visual_intent
        for earlier in reversed(shots[:index]):
            if _composition(earlier) != _composition(later):
                continue
            if (later_intent and later_intent.continues_scene_id == earlier.scene_id
                    and shots[index - 1].scene_id == earlier.scene_id and later.carry.strip()
                    and set(earlier.on_screen) & set(later.on_screen)):
                continue
            earlier_actions = {b.action for b in earlier.build if b.action != "keyword"}
            later_actions = {b.action for b in later.build if b.action != "keyword"}
            combined = earlier_actions | later_actions
            if combined and len(earlier_actions & later_actions) * 2 < len(combined):
                continue
            earlier_intent = earlier.visual_intent
            if earlier_intent and later_intent:
                different_role = (earlier_intent.role, earlier_intent.takeaway) != (
                    later_intent.role, later_intent.takeaway)
            else:
                different_role = (earlier.relation.type, earlier.focus) != (later.relation.type, later.focus)
            if not different_role:
                continue
            target, reference = ((later.scene_id, earlier.scene_id) if later.scene_id in editable
                                 else (earlier.scene_id, later.scene_id))
            if target in editable:
                pairs.setdefault(target, reference)
                break
    return pairs


def review_candidates(board, narration, editable, *, pairs=None):
    candidates = {}
    pairs = _repeat_pairs(board, editable) if pairs is None else pairs
    for shot in board.shots:
        sid = shot.scene_id
        if sid not in editable:
            continue
        stage = shot.params.get("stage") or {}
        reasons = []
        if shot.visual_intent:
            evidence = " ".join(shot.visual_intent.evidence.split())
            if evidence not in " ".join(narration[sid].split()):
                reasons.append("장면 역할의 근거 구절이 승인된 대본에 없음")
        if sid in pairs:
            reasons.append(f"{pairs[sid]}번과 템플릿·배치·주요 동작은 비슷하지만 전달 역할이 다름")
        if shot.layout == "Chapter:tree" and any(
            COUNT_LABEL.fullmatch(str(node.get("label", "")).strip())
            for node in stage.get("nodes", [])[1:]
        ):
            reasons.append("분류 항목에 실제 유형명 대신 개수 표현이 들어감")
        if shot.relation.type == "compare" and shot.layout != "Chapter:compare":
            reasons.append("비교 대상을 같은 기준으로 한 화면에서 보여 주는지 확인 필요")
        numbered = shot.layout in {"Chapter:steps", "FlowDiagram"} or stage.get("arrows") is True
        if numbered and not ORDER_CUES.search(narration[sid]):
            reasons.append("번호 또는 화살표가 실제 순서·흐름을 뜻하는지 대본과 대조 필요")
        links = stage.get("links") or []
        animated = {beat.args.get("index") for beat in shot.build
                    if beat.action == "link" and isinstance(beat.args.get("index"), int)}
        if links and any(index not in animated for index in range(len(links))):
            reasons.append("연결선 일부에 렌더링 동작이 없음")
        if reasons:
            candidates[sid] = reasons
    return candidates


def _has_budget(cfg, job, role):
    settings = cfg.get("agents", {}).get(role, {})
    reserve = settings.get("reserve_usd", 0)
    return (settings.get("mode") == "llm"
            and job.total_cost() + reserve <= cfg["budget"]["per_video_usd"])


def review_storyboard(cfg, llm, job, board, narration, editable, html, human_feedback=None):
    if not html:
        return board
    pairs = _repeat_pairs(board, editable)
    candidates = review_candidates(board, narration, editable, pairs=pairs)
    if not candidates:
        return board
    if not _has_budget(cfg, job, "storyboard_reviewer"):
        log.info("콘티 부분 검토 생략: 예산 또는 역할 설정")
        return board
    targets = sorted(candidates, key=lambda sid: (-len(candidates[sid]), sid))[:2]
    shots = {s.scene_id: s for s in board.shots}
    packets = [{"scene": shots[sid].model_dump(exclude_defaults=True),
                "narration": narration[sid], "reasons": candidates[sid]} for sid in targets]
    for packet, sid in zip(packets, targets):
        if sid in pairs:
            reference = shots[pairs[sid]]
            packet["comparison_scene"] = {
                "scene_id": reference.scene_id, "layout": reference.layout,
                "narration": narration[reference.scene_id], "focus": reference.focus,
                "composition": _composition(reference),
                "actions": [beat.action for beat in reference.build],
                "carry": reference.carry,
                "visual_intent": reference.visual_intent.model_dump() if reference.visual_intent else None,
            }
    context = json.dumps({"video_topic": board.concept, "targets": packets,
                          "human_feedback": human_feedback}, ensure_ascii=False)

    def check_findings(out):
        ids = [finding.scene_id for finding in out.findings]
        return [] if len(set(ids)) == len(ids) and set(ids) <= set(targets) else ["검토 대상 장면만 한 번씩 지적하세요"]

    try:
        review = llm.structured(job, "storyboard_reviewer", prompt("storyboard_reviewer"), context,
                                Review, validate=check_findings, retries=0)
        if not review.findings:
            return board
        if not _has_budget(cfg, job, "storyboard_repair"):
            log.info("콘티 자동 수정 생략: 예산 또는 역할 설정. 문제 장면: %s",
                     [finding.scene_id for finding in review.findings])
            return board
        feedback = {finding.scene_id: finding.feedback for finding in review.findings}

        def check_repair(out):
            if sorted(s.scene_id for s in out.shots) != sorted(feedback):
                return ["오류가 확인된 장면만 정확히 한 번씩 반환하세요"]
            errors = []
            for shot in out.shots:
                if shot.rewrite:
                    errors.append("승인된 대본은 수정하지 마세요")
                errors.extend(validate_shot(shot, narration[shot.scene_id], html))
            return errors

        repair_input = json.dumps(
            {"concept": board.concept, "example_on_screen": board.example_on_screen,
             "targets": [packet for packet in packets if packet["scene"]["scene_id"] in feedback],
             "required_changes": feedback, "human_feedback": human_feedback}, ensure_ascii=False)
        fixed = llm.structured(
            job, "storyboard_repair", prompt("storyboarder"),
            "기존 콘티에서 지적된 장면만 고친다. 대본은 그대로 두고 rewrite는 null이다. "
            "사용자 수정 요청을 지킨다. 대상 이외 장면은 반환하지 않는다.\n\n"
            + repair_input + "\n\n" + catalog_text(html),
            Storyboard, validate=check_repair, retries=0,
        )
    except (APIError, BudgetExceeded, ValueError, RuntimeError) as exc:
        log.warning("콘티 부분 검토·자동 수정 실패, 기존 콘티 유지: %s", exc)
        return board

    replacements = {shot.scene_id: shot for shot in fixed.shots}
    log.info("콘티 자동 수정 완료: %s", sorted(replacements))
    return board.model_copy(update={"shots": [replacements.get(shot.scene_id, shot) for shot in board.shots]})
