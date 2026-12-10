"""오케스트레이터: 상태머신으로 역할들을 순서대로 호출한다.

  1. 자료조사·정보정리·핵심 파악  ingest → research          (CREATED → INGESTED → RESEARCHED)
  2. 개요 작성                    outline                     (→ OUTLINED)
  3. 스크립트 작성                write_script → fact_check → 사람 승인
  4. 영상 생성                    narrate → direct → preview → 사람 장면 검토 → final_render

각 단계는 산출물을 jobs/<id>/에 저장하고 상태를 SQLite에 기록한다.
그래서 어느 단계에서 멈춰도(사람 승인 대기, 에러, 재시작) 그 상태부터 이어서 실행된다.
사람 개입은 Approver 인터페이스로 받는다. CLI와 텔레그램 봇이 각각 구현한다.
"""

from __future__ import annotations

import logging
import subprocess
from functools import partial
import math
import re
from pathlib import Path
from typing import Protocol

from app.adapters.llm import LLM, BudgetExceeded
from app.adapters.parser import parse_source
from app.adapters.tts import make_tts
from app.agents import roles
from app.render.catalog import shot_to_spec
from app.job import Job, JobStore, State, load_config, ROOT
from app.knowledge import concept_key
from app.memory import AnalogyMemory
from app.render import codegen, compose
from app.schemas import (
    FactReport,
    Plan,
    Research,
    SceneAudio,
    ScriptReview,
    WebSource,
    SceneSpec,
    Script,
    SourcePage,
    Storyboard,
    WordTiming,
)

log = logging.getLogger("pipeline")


class Approver(Protocol):
    def review_outline(self, plan: Plan, research: Research) -> tuple[str, str]:
        """('approve'|'revise'|'cancel'|'wait', 피드백). 새 비유(plan.analogy_is_new)는 여기서 승인받아야 기억된다.
        'wait'는 사람이 아직 결정하지 않았다는 뜻이다(웹 UI). run()이 승인 대기 상태로 멈추고, resume하면 다시 묻는다."""

    def review_script(self, script: Script, report: FactReport, review: ScriptReview | None = None) -> tuple[str, str]:
        """('approve'|'revise'|'cancel'|'wait', 피드백)"""

    def review_storyboard(self, board: Storyboard, script: Script) -> tuple[str, dict[int, str], set[int]]:
        """('approve'|'revise'|'cancel'|'wait', 수정할 장면 번호 → 피드백, 대본 교체 제안을 받아들일 장면 번호)."""

    def review_scenes(self, previews: dict[int, Path]) -> dict[int, str] | None:
        """수정할 장면 번호 → 피드백. 비어 있으면 전부 승인, None이면 사람 결정 대기."""

    def escalate(self, message: str) -> None:
        """사람이 판단해야 하는 실패를 알린다."""


def _norm(s: str) -> str:
    return re.sub(r"[\s.,!?·~\"'()]", "", s)


def resolve_beats(spec: SceneSpec, words: list[WordTiming]) -> SceneSpec:
    """at_word를 실제 음성의 단어 시작 시각(at_sec)으로 바꾼다. 못 찾으면 균등 배치."""
    cursor, n = 0, len(spec.beats)
    for i, beat in enumerate(spec.beats):
        if beat.at_sec is not None:
            continue
        hit = None
        if beat.at_word:
            target = _norm(beat.at_word)
            if target and cursor and target == _norm(words[cursor - 1].word):
                beat.at_sec = words[cursor - 1].start
                continue
            for j in range(cursor, len(words)):
                if target and (target in _norm(words[j].word) or _norm(words[j].word) in target and
                               len(_norm(words[j].word)) >= 2):
                    hit = j
                    break
        if hit is not None:
            beat.at_sec = words[hit].start
            cursor = hit + 1
        else:
            beat.at_sec = round(spec.duration_sec * (i + 1) / (n + 1), 2)
            log.warning("장면 %d: 단어 '%s'를 못 찾아 %.1fs에 배치", spec.scene_id, beat.at_word, beat.at_sec)
    return spec


class Pipeline:
    def __init__(self, approver: Approver, cfg: dict | None = None):
        self.cfg = cfg or load_config()
        self.store = JobStore(ROOT / self.cfg["paths"]["db"])
        self.jobs_dir = ROOT / self.cfg["paths"]["jobs_dir"]
        self.approver = approver
        self.tts = make_tts(self.cfg["tts"])
        self.llm = LLM(self.cfg)
        self.memory = AnalogyMemory(ROOT / self.cfg["paths"].get("memory", "memory/analogies.json"))
        self.paused = False  # 승인자가 'wait'(사람 결정 대기)를 돌려주면 run()이 그 상태에서 멈춘다
        self.should_stop = None  # 단계 사이마다 확인하는 중지 요청(웹 UI의 중지 버튼)

    # ---------- 진입점 ----------
    def create(self, source: Path | None, concept: str, *, direct: bool = False) -> str:
        job_id = self.store.create(concept, str(source.resolve()) if source is not None else "")
        if direct:
            Job(job_id, concept, source or Path(""), self.jobs_dir).save("direct", [])
        return job_id

    def run(self, job_id: str) -> State:
        row = self.store.get(job_id)
        job = Job(job_id, row["concept"], Path(row["source"]), self.jobs_dir)
        state = State(row["state"])
        steps = {
            State.CREATED: self.ingest,
            State.INGESTED: self.research,
            State.RESEARCHED: self.outline,
            State.OUTLINED: self.await_outline_approval,
            State.AWAIT_OUTLINE_APPROVAL: self.await_outline_approval,
            State.SCRIPTED: self.fact_check,
            State.FACT_CHECKED: self.await_script_approval,
            State.AWAIT_SCRIPT_APPROVAL: self.await_script_approval,
            State.STORYBOARDED: self.await_storyboard_approval,
            State.AWAIT_STORYBOARD_APPROVAL: self.await_storyboard_approval,
            State.VOICED: self.direct,
            State.SPECCED: self.preview,
            State.PREVIEWED: self.await_scene_review,
            State.AWAIT_SCENE_REVIEW: self.await_scene_review,
            State.FINAL_RENDERED: self.done,
        }
        self.paused = False
        while state in steps:
            if getattr(self, "should_stop", None) and self.should_stop():
                log.info("[%s] 중지 요청으로 %s에서 멈춤", job_id, state.value)
                return state
            log.info("[%s] %s", job_id, state.value)
            try:
                state = steps[state](job)
            except (BudgetExceeded, ValueError) as e:
                # 예산 초과, LLM 출력이 계속 검증에 실패 → 사람이 판단
                self.approver.escalate(str(e))
                self.store.set_state(job_id, State.ESCALATED, str(e)[:500])
                return State.ESCALATED
            self.store.set_state(job_id, state)
            if self.paused:  # 사람 결정 대기. 결정이 오면 resume으로 이 상태부터 다시 돈다
                return state
        return state

    # ---------- 단계 ----------
    def ingest(self, job: Job) -> State:
        # 웹과 CLI가 같은 자료 수집 경로를 쓴다. 제작에 필요한 근거는 조사 단계에서 확인한다.
        pages = parse_source(job.source, job.dir) if job.source.is_file() else []
        job.save("pages", pages)
        return State.INGESTED

    def _pages(self, job: Job) -> list[SourcePage]:
        return job.load_list("pages", SourcePage)

    # ----- 1단계: 자료조사·정보정리·핵심 파악 -----
    def research(self, job: Job) -> State:
        pages = [page for page in self._pages(job) if page.markdown.strip()]
        stub = roles._mode(self.cfg, "researcher") == "stub"
        if job.source == Path("") and not stub:
            web_cfg = self.cfg["agents"].get("web_researcher", {})
            if web_cfg.get("mode") == "stub" or not web_cfg.get("web", {}).get("include_domains"):
                self.approver.escalate("웹 검색 설정을 확인하거나 참고자료 PDF 또는 PPTX를 첨부해 주세요.")
                return State.ESCALATED
            result = roles.web_research(self.cfg, self.llm, job)
            if result is None:
                self.approver.escalate("웹 검색에서 개념을 설명할 근거를 찾지 못했습니다. 주제를 구체화하거나 참고자료를 첨부해 주세요.")
                return State.ESCALATED
            research, web = result
            job.save("web_sources", web)
            job.save("research", research)
            return State.RESEARCHED
        if not pages and not stub:
            self.approver.escalate("영상의 기준이 될 강의자료 PDF 또는 PPTX를 첨부해 주세요.")
            return State.ESCALATED
        research = roles.researcher(self.cfg, self.llm, job, job.concept, pages)
        if not stub and not any(f.source.startswith("p.") and f.importance == 3 for f in research.facts):
            job.save("research", research)
            self.approver.escalate("강의자료에서 주제의 핵심 근거를 찾지 못했습니다. 관련 강의자료를 확인해 주세요.")
            return State.ESCALATED
        web: list[WebSource] = []
        if roles.needs_web(self.cfg, research):
            research, web = roles.web_supplement(self.cfg, self.llm, job, research)
            log.info("웹 보충 조사: 사실 %d개, 출처 %d곳", sum(f.source.startswith("web:") for f in research.facts),
                     len(web))
        job.save("research", research)
        job.save("web_sources", web)
        return State.RESEARCHED

    def _web(self, job: Job) -> list[WebSource]:
        return job.load_list("web_sources", WebSource) if job.has("web_sources") else []

    # ----- 2단계: 개요 작성 -----
    def outline(self, job: Job, feedback: str | None = None) -> State:
        if job.has("direct"):
            return self.write_script(job, feedback)
        previous = job.load("plan", Plan) if feedback and job.has("plan") else None
        job.save("plan", roles.outliner(self.cfg, self.llm, job, job.load("research", Research), self.memory,
                                        feedback, previous))
        return State.OUTLINED

    def await_outline_approval(self, job: Job) -> State:
        """사람이 영상의 방향(핵심 메시지, 비유, 장면 구성)을 정하는 곳. 대본 전이라 고치는 비용이 가장 싸다."""
        plan = job.load("plan", Plan)
        decision, feedback = self.approver.review_outline(plan, job.load("research", Research))
        if decision == "wait":
            self.paused = True
            return State.AWAIT_OUTLINE_APPROVAL
        if decision == "cancel":
            return State.CANCELLED
        if decision == "revise":
            return self.outline(job, feedback)  # 수정된 개요로 다시 승인 단계로
        job.save("plan", plan.model_copy(update={"analogy_approved": True}))
        return self.write_script(job)

    # ----- 3단계: 스크립트 작성 -----

    def write_script(self, job: Job, feedback: str | None = None) -> State:
        """대본 작가 ↔ 편집장 루프. 편집장(상위 모델)이 기준 미달로 보면 검토 내용을 들고 작가가 다시 쓴다."""
        research = job.load("research", Research)
        previous = job.load("script", Script) if feedback and job.has("script") else None
        revision_feedback = feedback
        if previous is not None and job.has("review"):
            prior_review = job.load("review", ScriptReview)
            revision_feedback = (
                roles.review_to_feedback(prior_review, feedback)
                + "\n위 편집장 의견은 수정 요청 시점에 화면에 있던 직전 검토입니다. 사람 요청에 맞는 제안을 반영하세요."
            )

        def unchanged(candidate: Script) -> bool:
            return previous is not None and [scene.narration.strip() for scene in candidate.scenes] == [
                scene.narration.strip() for scene in previous.scenes
            ]

        def unchanged_revision() -> State:
            self.approver.escalate("수정 요청을 처리했지만 대본 문장이 바뀌지 않았어요. 직전 대본과 검토를 그대로 표시합니다.")
            return State.SCRIPTED

        def draft(notes: str | None, prior: Script | None) -> tuple[Plan, Script]:
            if job.has("direct"):
                return roles.direct_script(self.cfg, self.llm, job, research, notes, prior)
            plan = job.load("plan", Plan)
            return plan, roles.scriptwriter(self.cfg, self.llm, job, plan, research, notes, prior)

        plan, script = draft(revision_feedback, previous)
        if unchanged(script):
            return unchanged_revision()
        rcfg = self.cfg.get("review", {})
        rounds, threshold = rcfg.get("max_rounds", 2), rcfg.get("pass_score", 4)
        review = None
        repaired_facts = False
        web_sources = self._web(job)
        for i in range(rounds + 1):
            review = roles.reviewer(self.cfg, self.llm, job, plan, script, self._pages(job), revision_feedback,
                                    web_sources)
            log.info("편집장 검토 %d: 훅 %d 이해 %d 흐름 %d 개요 %d", i + 1, review.hook, review.clarity,
                     review.flow, review.outline_fit)
            if repaired_facts or review.passed(threshold) or i == rounds:
                break
            errors = [issue for issue in review.fact_issues if issue.grounding == "error"]
            if errors or review.missing_lecture_item_ids:
                if web_sources:
                    plan, script = draft(roles.review_to_feedback(review, revision_feedback), script)
                    continue
                updated = roles.repair_facts(self.cfg, self.llm, job, plan, script, errors, revision_feedback,
                                             review.missing_lecture_item_ids)
                if updated is None:
                    break
                script = updated
                repaired_facts = True
                continue
            if (not any(issue.severity == "must" and issue.aspect not in {"hook", "tone"}
                        for issue in review.issues)
                    and min(review.clarity, review.flow, review.outline_fit) >= threshold):
                break
            plan, script = draft(roles.review_to_feedback(review, revision_feedback), script)
        if unchanged(script):
            return unchanged_revision()
        if job.has("direct"):
            job.save("plan", plan)
        job.save("script", script)
        job.save("review", review)  # 마지막 검토(통과 못 했으면 사람이 그 사실을 보고 판단)
        return State.SCRIPTED

    def fact_check(self, job: Job) -> State:
        """팩트체크는 편집장 검토에 포함돼 있다. 마지막 검토의 사실 지적을 사람 승인 화면용으로 저장만 한다."""
        review = job.load("review", ScriptReview) if job.has("review") else None
        job.save("factcheck", FactReport(
            issues=review.fact_issues if review else [],
            missing_lecture_item_ids=review.missing_lecture_item_ids if review else [],
        ))
        return State.FACT_CHECKED

    def await_script_approval(self, job: Job) -> State:
        script, report = job.load("script", Script), job.load("factcheck", FactReport)
        review = job.load("review", ScriptReview) if job.has("review") else None
        decision, feedback = self.approver.review_script(script, report, review)
        if decision == "wait":
            self.paused = True
            return State.AWAIT_SCRIPT_APPROVAL
        if decision == "cancel":
            return State.CANCELLED
        if decision == "revise":
            self.write_script(job, feedback)
            return self.fact_check(job)  # 수정된 대본으로 다시 승인 단계로
        return self.storyboard(job)

    # ----- 4단계: 화면 구성(콘티) -----
    def storyboard(self, job: Job, feedback: dict[int, str] | None = None) -> State:
        """대본이 확정된 뒤 장면마다 화면 하나의 구성(관계, 구도, 주인공, 쌓이는 순서)을 계획한다."""
        previous = job.load("storyboard", Storyboard) if feedback and job.has("storyboard") else None
        board = roles.storyboarder(self.cfg, self.llm, job, job.load("plan", Plan), job.load("script", Script),
                                   feedback, previous)
        job.save("storyboard", board)
        return State.STORYBOARDED

    def await_storyboard_approval(self, job: Job) -> State:
        """사람이 화면 구성을 렌더 전에 확정한다. 텍스트 콘티라 고치는 비용이 영상보다 훨씬 싸다.
        콘티의 대본 문장 교체 제안은 여기서 고른다: 받아들이면 그 문장만 바꿔 끼우고(LLM 호출 없음),
        거절하면 그 장면만 원문 기준으로 콘티를 다시 짠다."""
        board, script = job.load("storyboard", Storyboard), job.load("script", Script)
        decision, feedback, accepted = self.approver.review_storyboard(board, script)
        if decision == "wait":
            self.paused = True
            return State.AWAIT_STORYBOARD_APPROVAL
        if decision == "cancel":
            return State.CANCELLED
        if decision == "revise" and feedback:
            return self.storyboard(job, feedback)  # 고친 콘티로 다시 승인 단계로
        rejected = {sh.scene_id: "대본 문장은 그대로 둔다. rewrite 없이 원문 기준으로 다시 짠다."
                    for sh in board.shots if sh.rewrite and sh.scene_id not in accepted}
        if rejected:
            return self.storyboard(job, rejected)
        changed = False
        for sh in board.shots:
            if sh.rewrite and sh.scene_id in accepted:
                sc = next(s for s in script.scenes if s.scene_id == sh.scene_id)
                sc.narration = sc.narration.replace(sh.rewrite.old, sh.rewrite.new, 1)
                sh.rewrite = None
                changed = True
        if changed:
            errors = roles.narration_length_errors(
                [scene.narration for scene in script.scenes], job.load("plan", Plan).target_chars)
            if errors:
                raise ValueError(" ".join(errors))
            job.save("script", script)
            job.save("storyboard", board)
        return self.narrate(job)

    # ----- 4단계: 영상 생성 -----
    def _synthesize(self, job: Job, script: Script) -> list[SceneAudio]:
        audios = []
        try:  # 전체를 한 번에 읽혀 장면 사이도 매끄럽게
            from app.adapters.tts import synthesize_scenes
            for sc, (out, duration, words) in zip(script.scenes, synthesize_scenes(
                    self.tts, [s.narration for s in script.scenes], job.dir / "audio")):
                audios.append(SceneAudio(scene_id=sc.scene_id, path=str(out), duration=duration, words=words))
        except Exception as e:
            log.warning("한 번에 합성 실패, 장면별 합성으로 대체: %s", e)
            audios = []
        for sc in script.scenes if not audios else []:
            out = job.dir / "audio" / f"scene_{sc.scene_id:02d}.mp3"
            try:
                duration, words = self.tts.synthesize(sc.narration, out)
            except Exception as e:  # 네트워크 문제 등 → 무음으로라도 파이프라인은 계속
                log.warning("TTS 실패(%s), 무음으로 대체: %s", self.tts.name, e)
                from app.adapters.tts import SilentTTS
                duration, words = SilentTTS().synthesize(sc.narration, out)
            audios.append(SceneAudio(scene_id=sc.scene_id, path=str(out), duration=duration, words=words))
        return audios

    def narrate(self, job: Job) -> State:
        script = job.load("script", Script)
        vcfg = self.cfg["video"]
        audios = self._synthesize(job, script)
        total = sum(a.duration for a in audios)
        # 최대 길이를 넘으면 말을 빠르게 해서 다시 합성한다(edge처럼 속도를 조절할 수 있는 엔진만, 최대 +25%)
        for _ in range(2):
            rate = getattr(self.tts, "rate", None)
            if total <= vcfg["max_sec"] or not isinstance(rate, str):
                break
            cur = int(rate.rstrip("%"))
            need = min(25, cur + math.ceil((total / (vcfg["max_sec"] - 1.0) - 1) * 100) + 1)
            if need <= cur:
                break
            log.warning("전체 길이 %.1fs > %ss → 말 빠르기 %s → %+d%%로 다시 합성", total, vcfg["max_sec"], rate, need)
            self.tts.rate = f"{need:+d}%"
            audios = self._synthesize(job, script)
            total = sum(a.duration for a in audios)
        plan = job.load("plan", Plan)
        if total > vcfg["max_sec"]:
            # 속도를 올려도 넘으면 사람에게 넘긴다(대본을 줄여야 한다)
            self.approver.escalate(f"음성 길이 {total:.1f}s가 최대 {vcfg['max_sec']}s를 넘습니다. 대본을 줄여 주세요.")
            return State.ESCALATED
        job.save("audio", audios)
        if not plan.is_simple and total < vcfg["min_sec"]:
            log.warning("전체 길이 %.1fs가 최소 %ss보다 짧음", total, vcfg["min_sec"])
        return State.VOICED

    def direct(self, job: Job, feedback: dict[int, str] | None = None) -> State:
        """콘티 → 템플릿 명세. 콘티가 있으면 LLM 없이 코드로 바꾼다(장면 수정 요청은 그 장면 콘티만 다시 짠다).
        콘티가 없는 옛 작업만 Director(LLM)를 쓴다."""
        script = job.load("script", Script)
        audios = {a.scene_id: a for a in job.load_list("audio", SceneAudio)}
        if job.has("storyboard"):
            if feedback:
                board = roles.storyboarder(self.cfg, self.llm, job, job.load("plan", Plan), script, feedback,
                                           job.load("storyboard", Storyboard))
                job.save("storyboard", board)
            board = job.load("storyboard", Storyboard)
            specs = [shot_to_spec(sh, audios[sh.scene_id].duration) for sh in board.shots]
        else:
            previous = job.load_list("specs", SceneSpec) if job.has("specs") else None
            specs = roles.director(self.cfg, self.llm, job, script, {k: v.duration for k, v in audios.items()},
                                   previous, feedback)
            if previous and feedback:  # 피드백 받은 장면만 교체
                keep = {s.scene_id: s for s in previous}
                keep.update({s.scene_id: s for s in specs if s.scene_id in feedback})
                specs = [keep[k] for k in sorted(keep)]
        specs = [resolve_beats(s, audios[s.scene_id].words) for s in specs]
        job.save("specs", specs)
        return State.SPECCED

    def _render_scene(self, job: Job, spec: SceneSpec, final: bool) -> Path:
        v = self.cfg["video"]
        w, h = (v["width"], v["height"]) if final else (v["preview_width"], v["preview_height"])
        sub = "final" if final else "preview"
        out = job.dir / sub / f"scene_{spec.scene_id:02d}.mp4"
        return codegen.render(spec, job.dir / "scenes", out, w, h, v["fps"], v["font"])

    # ----- HTML 렌더러(HyperFrames): 영상 한 편으로 렌더, 검토는 장면별 정지 화면 -----
    def _html(self) -> bool:
        return self.cfg["video"].get("renderer", "manim") == "html"

    def _html_build(self, job: Job, *, baseline: bool = False) -> tuple[Path, list[SceneSpec], dict[int, SceneAudio]]:
        from app.render import hyper, illustration

        specs = job.load_list("specs", SceneSpec)
        audios = {a.scene_id: a for a in job.load_list("audio", SceneAudio)}
        project = job.dir / "html"
        images = {} if baseline or not self.cfg.get("illustration", {}).get("max_per_video") else illustration.assets(job)
        hyper.build(specs, audios, project, images)
        return project, specs, audios

    def _prepare_illustrations(self, job: Job) -> None:
        from app.render import hyper, illustration

        settings = self.cfg.get("illustration", {})
        model, limit = settings.get("model"), settings.get("max_per_video", 0)
        if not model or limit <= 0 or not job.has("storyboard"):
            return
        if self.cfg["agents"]["storyboarder"]["mode"] == "stub":
            return
        board = job.load("storyboard", Storyboard)
        from app.schemas import IllustrationBrief

        script_scenes = job.load("script", Script).scenes
        if not script_scenes:
            return
        shots = {shot.scene_id: shot for shot in board.shots}
        hook = shots.get(script_scenes[0].scene_id)
        candidates = []
        if hook is not None:
            existing = hook.illustration
            if existing is None or not existing.focal_detail.strip():
                hook.illustration = IllustrationBrief(
                    subject=f"대본의 첫 상황을 9:16 전체 화면 삽화로 표현한다. 화면의 주인공은 {hook.focus[:120]}.",
                    focal_detail=(hook.focus.strip() or script_scenes[0].narration)[:160],
                )
            candidates.append(hook.scene_id)
        used = len(candidates)
        for shot in board.shots:
            if used >= min(2, limit):
                break
            if hook and shot.scene_id == hook.scene_id:
                continue
            brief = shot.illustration
            if brief is None or not brief.focal_detail.strip():
                continue
            if brief.reuse_reference_id and illustration.reuse(job, shot.scene_id, brief.reuse_reference_id):
                used += 1
            elif brief.generation_reason.strip():
                candidates.append(shot.scene_id)
                used += 1
        pending = illustration.pending(job, candidates, limit)
        if not pending or job.total_cost() >= self.cfg["budget"]["per_video_usd"]:
            return
        specs = job.load_list("specs", SceneSpec)
        hook_id = hook.scene_id if hook else None
        project = self._html_build(job, baseline=True)[0] if any(sid != hook_id for sid in pending) else None
        script = {scene.scene_id: scene for scene in script_scenes}
        starts = {}
        start = 0.0
        for spec in specs:
            starts[spec.scene_id] = start
            start += spec.duration_sec

        for index, spec in enumerate(specs):
            sid = spec.scene_id
            if sid not in pending:
                continue
            if sid == hook_id:
                shot = shots[sid]
                brief = {
                    "video_topic": job.concept,
                    "situation": shot.relation.statement,
                    "scene_description": shot.illustration.subject,
                    "narration": script[sid].narration,
                    "subject": shot.focus,
                    "focal_detail": shot.illustration.focal_detail,
                }
                text = illustration.build_hook_prompt(brief)
                generate = partial(self.llm.generate_illustration,
                                   style_references=(illustration.STYLE_REFERENCE.read_bytes(),))
                illustration.generate_once(job, sid, limit, model, text, b"", generate)
                continue
            prev = shots[specs[index - 1].scene_id] if index else None
            following = specs[index + 1] if index + 1 < len(specs) else None
            next_shot = shots[following.scene_id] if following else None
            shot = shots[sid]
            reference = following or (specs[index - 1] if index else spec)
            assert project is not None
            try:
                frame = hyper.reference_frame(project, starts[reference.scene_id] +
                                              max(0, reference.duration_sec - 0.45))
            except (OSError, StopIteration, hyper.HyperError, subprocess.TimeoutExpired) as exc:
                log.warning("장면 %s 삽화 참조 추출 실패 (%s)", sid, type(exc).__name__)
                frame = b""
            brief = {
                **shot.illustration.model_dump(include={"subject", "focal_detail", "continuity"}),
                "video_topic": job.concept,
                "message": shot.relation.statement,
                "narration": script[sid].narration,
                "previous_end": prev.build[-1].what if prev and prev.build else "",
                "next_start": next_shot.build[0].what if next_shot and next_shot.build else "",
                "carry_to_next": next_shot.carry if next_shot else "",
                "html_overlays": shot.on_screen,
                "svg_objects": [motion.model_dump() for motion in spec.object_motions],
            }
            text = illustration.build_prompt(brief, *hyper.illustration_style(spec))
            references = illustration.reference_paths(shot.illustration.reference_ids)
            generate = partial(self.llm.generate_illustration,
                               style_references=tuple(path.read_bytes() for path in references))
            illustration.generate_once(job, sid, limit, model, text, frame, generate)

    def _html_video(self, job: Job, quality: str, out: Path) -> Path:
        """HTML 프로젝트를 렌더하고 자막(상자)과 음량 정규화를 입힌다."""
        from app.render import hyper

        project, specs, audios = self._html_build(job)
        raw = hyper.render(project, out.with_name(out.stem + "_raw.mp4"), quality)
        sa, durs = [audios[s.scene_id] for s in specs], [s.duration_sec for s in specs]
        compose.write_srt(sa, [], out.with_suffix(".srt"), durs)
        ass = compose.write_ass(sa, [], out.with_suffix(".ass"), self.cfg["video"]["font"], durs)
        return compose.finalize(raw, ass, out)

    def _html_preview(self, job: Job) -> State:
        """검사(무료) → 장면별 정지 화면(사람 검토용) → 저화질 미리보기 영상. 비전 Critic은 쓰지 않는다."""
        from app.render import hyper, illustration

        self._prepare_illustrations(job)
        project, specs, _ = self._html_build(job)
        errs = hyper.check(project)
        if errs and self.cfg.get("illustration", {}).get("max_per_video", 0) and illustration.assets(job):
            project, specs, _ = self._html_build(job, baseline=True)
            baseline_errors = hyper.check(project)
            if not baseline_errors:
                illustration.reject(job, set(illustration.assets(job)))
                errs = []
        if errs:
            self.approver.escalate(f"HTML 검사 오류: {errs[:5]}")
            return State.ESCALATED
        hyper.stills(project, specs, job.dir / "preview")
        self._html_video(job, "draft", job.dir / "preview" / "preview.mp4")
        return State.PREVIEWED

    def preview(self, job: Job, only: set[int] | None = None) -> State:
        """장면별 저화질 렌더 + Critic. 실패하면 재시도, 상한을 넘으면 사람에게 넘긴다."""
        if self._html():
            return self._html_preview(job)
        max_try = self.cfg["budget"]["max_repair_attempts"]
        narration = {s.scene_id: s.narration for s in job.load("script", Script).scenes}
        repairable = self.cfg["agents"]["director"]["mode"] != "stub"
        scene_ids = [s.scene_id for s in job.load_list("specs", SceneSpec)]
        for sid in scene_ids:
            if only and sid not in only:
                continue
            problems: list[str] = []
            for attempt in range(1, max_try + 1):
                spec = next(s for s in job.load_list("specs", SceneSpec) if s.scene_id == sid)
                try:
                    path = self._render_scene(job, spec, final=False)
                    # 배치 검사(겹침·안전 영역)는 렌더 중에 공짜로 나온다. 문제가 있으면 비전 Critic은 건너뛴다
                    problems = codegen.layout_issues(spec, job.dir / "scenes")
                    if not problems:
                        verdict = roles.critic(self.cfg, self.llm, job, spec, path, narration[sid])
                        problems = verdict.problems
                except codegen.RenderError as e:
                    problems = [f"렌더 에러: {str(e)[-500:]}"]
                if not problems:
                    break
                log.warning("장면 %d 시도 %d 실패: %s", sid, attempt, problems)
                if repairable and attempt < max_try:
                    # Coder는 템플릿에서 결정적으로 코드를 만들므로, 고칠 곳은 장면 명세다
                    self.direct(job, {sid: " / ".join(problems)})
            if problems:
                self.approver.escalate(f"장면 {spec.scene_id}이 {max_try}회 실패했습니다: {problems}")
                return State.ESCALATED
        return State.PREVIEWED

    def await_scene_review(self, job: Job) -> State:
        specs = job.load_list("specs", SceneSpec)
        ext = "png" if self._html() else "mp4"  # HTML 렌더러는 장면별 정지 화면 + 전체 미리보기(preview/preview.mp4)
        previews = {s.scene_id: job.dir / "preview" / f"scene_{s.scene_id:02d}.{ext}" for s in specs}
        feedback = self.approver.review_scenes(previews)
        if feedback is None:  # 사람 결정 대기
            self.paused = True
            return State.AWAIT_SCENE_REVIEW
        if feedback:
            if self._html():
                from app.render import illustration

                illustration.reject(job, set(feedback))
            self.direct(job, feedback)
            state = self.preview(job, only=set(feedback))
            return State.AWAIT_SCENE_REVIEW if state == State.PREVIEWED else state
        return self.final_render(job)

    def final_render(self, job: Job) -> State:
        if self._html():
            self._html_video(job, "standard", job.dir / "final.mp4")
            return State.FINAL_RENDERED
        specs = job.load_list("specs", SceneSpec)
        audios = {a.scene_id: a for a in job.load_list("audio", SceneAudio)}
        parts = []
        for spec in specs:
            video = self._render_scene(job, spec, final=True)
            parts.append(compose.mux_scene(video, Path(audios[spec.scene_id].path),
                                           job.dir / "final" / f"part_{spec.scene_id:02d}.mp4"))
        joined = compose.concat(parts, job.dir / "final" / "joined.mp4")
        scene_audios = [audios[s.scene_id] for s in specs]
        compose.write_srt(scene_audios, parts, job.dir / "final" / "subs.srt")  # 업로드용
        ass = compose.write_ass(scene_audios, parts, job.dir / "final" / "subs.ass", self.cfg["video"]["font"])
        compose.finalize(joined, ass, job.dir / "final.mp4")
        return State.FINAL_RENDERED

    def done(self, job: Job) -> State:
        try:
            compose.write_thumbnail(job.dir)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            log.warning("썸네일 생성 실패: %s", exc)
        plan = job.load("plan", Plan)
        # 완성된 영상의 비유만 기억한다. stub 실행(고정 결과)은 기억을 오염시키지 않게 건너뛴다.
        # 사람이 개요에서 승인한 비유만 기억한다(잘못된 비유가 이후 모든 영상에 퍼지지 않게).
        if plan.analogy and plan.analogy_approved and self.cfg["agents"]["outliner"]["mode"] != "stub":
            self.memory.record(concept_key(plan.concept), plan.concept, plan.analogy, plan.analogy_breaks, job.id)
        log.info("완성: %s (LLM 비용 $%.4f)", job.dir / "final.mp4", job.total_cost())
        return State.DONE
