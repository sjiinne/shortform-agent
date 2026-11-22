"""LLM 에이전트 역할들.

파이프라인은 네 단계다.
  1. 자료조사·정보정리·핵심 파악  researcher
  2. 개요 작성                    outliner
  3. 스크립트 작성                scriptwriter ↔ reviewer(편집장: 전달력 검토 + 팩트체크) → (사람 승인)
  4. 영상 생성                    (narrator) → director → (coder) → critic → (사람 장면 검토) → (composer)

각 역할은 (입력 스키마) → (출력 스키마) 함수다. 에이전트끼리 직접 대화하지 않고,
오케스트레이터가 정해진 순서로 호출한다. config.yaml의 mode가 stub이면 고정 결과,
llm이면 OpenRouter를 호출한다. 역할마다 따로 바꿀 수 있다.
"""

from __future__ import annotations

import base64
import json
import logging
import subprocess
import tempfile
from pathlib import Path

from pydantic import BaseModel

from app.adapters.llm import LLM, prompt
from app.adapters.tts import probe_duration
from app.agents import stub_data
from app.script_rules import check_mnemonic, check_script
from app.job import Job
from app.render.catalog import CATALOG, catalog_text, layout_of, validate_shot, validate_spec
from app.knowledge import concept_key, knowledge_brief
from app.memory import AnalogyMemory
from app.schemas import (
    CriticVerdict,
    FactReport,
    OutlineScene,
    Plan,
    Research,
    ResearchFact,
    ScriptReview,
    WebFindings,
    WebSource,
    Script,
    ScriptScene,
    SceneSpec,
    SourcePage,
    BuildStep,
    Relation,
    Shot,
    Storyboard,
)

log = logging.getLogger(__name__)

SOURCE_LIMIT = 12000  # 팩트체크에 넣을 참고자료 최대 글자 수


class SceneSpecs(BaseModel):
    scenes: list[SceneSpec]


def _mode(cfg: dict, role: str) -> str:
    return cfg["agents"][role]["mode"]


def _pages_mentioning(concept: str, pages: list[SourcePage]) -> list[SourcePage]:
    key = concept.lower().replace(" ", "")
    return [p for p in pages if key in p.markdown.lower().replace(" ", "")]


def source_excerpt(concept: str, pages: list[SourcePage], only: list[int] | None = None,
                   limit: int = SOURCE_LIMIT) -> str:
    chosen = [p for p in pages if p.page in only] if only else _pages_mentioning(concept, pages)
    if not chosen:
        chosen = pages
    out, n = [], 0
    for p in chosen:
        block = f"[p.{p.page}]\n{p.markdown}\n"
        if n + len(block) > limit:
            break
        out.append(block)
        n += len(block)
    return "\n".join(out) or "(강의자료에서 텍스트를 찾지 못함)"


# ================= 1단계: 자료조사·정보정리·핵심 파악 =================
RESEARCH_LIMIT = 20000  # 조사 단계는 자료를 넓게 읽는다


def researcher(cfg: dict, llm: LLM, job: Job, concept: str, pages: list[SourcePage]) -> Research:
    if _mode(cfg, "researcher") == "stub":
        if concept.strip() == "스택":
            return stub_data.STACK_RESEARCH
        hits = _pages_mentioning(concept, pages) or pages[:1]
        text = " ".join(p.markdown for p in hits).replace("\n", " ")
        first = next((s.strip() for s in text.split(".") if concept in s), f"{concept}의 정의")
        return Research(concept=concept, core_idea=first[:80], summary=first[:200], facts=[
            ResearchFact(id="F1", statement=first[:120], kind="definition",
                         source=f"p.{hits[0].page}" if hits else "개념지식", importance=3)])

    valid_pages = {p.page for p in pages}

    def check(r: Research) -> list[str]:
        errs = []
        if len(r.facts) < 4:
            errs.append("facts를 4개 이상 정리하세요.")
        ids = [f.id for f in r.facts]
        if len(set(ids)) != len(ids):
            errs.append("fact id가 겹칩니다.")
        if not any(f.importance == 3 for f in r.facts):
            errs.append("importance 3(핵심)인 사실이 하나 이상 있어야 합니다.")
        for f in r.facts:
            if f.source == "개념지식":
                continue
            num = f.source[2:].split(",")[0].strip() if f.source.startswith("p.") else ""
            if not num.isdigit() or int(num) not in valid_pages:
                errs.append(f"{f.id}: source '{f.source}'가 잘못됐습니다. 'p.페이지번호' 또는 '개념지식'만 씁니다.")
        return errs

    excerpt = source_excerpt(concept, pages, limit=RESEARCH_LIMIT)
    user = (f"개념: {concept}\n\n{knowledge_brief(concept, with_analogies=False)}\n\n"
            f"참고자료 발췌 (페이지 번호: {sorted(valid_pages)}):\n{excerpt}")
    return llm.structured(job, "researcher", prompt("researcher"), user, Research, validate=check)


def needs_web(cfg: dict, research: Research) -> bool:
    """웹 보충 조사가 필요한가. 기본(auto)은 조사 결과가 '근거 부족'을 적었거나 사실이 적을 때만."""
    mode = cfg.get("research", {}).get("web", "auto")
    if mode is False:  # YAML은 따옴표 없는 off를 False로 읽는다
        mode = "off"
    if mode == "off" or _mode(cfg, "web_researcher") == "stub":
        return False
    if mode == "always":
        return True
    return any("근거 부족" in g for g in research.gaps) or len(research.facts) < 5


def web_supplement(cfg: dict, llm: LLM, job: Job, research: Research) -> tuple[Research, list[WebSource]]:
    """참고자료로 부족한 부분만 믿을 만한 도메인에서 웹 검색으로 보충한다.

    - 검색 도메인은 config의 agents.web_researcher.web.include_domains로 제한한다.
    - 모델이 쓴 URL은 실제 검색 결과(annotations)에 있는 것만 받는다(지어낸 출처 차단).
    - 웹 사실은 importance 최대 2. 영상의 핵심은 사람이 검토한 자료에서 나오게 한다.
    """
    allowed = cfg["agents"]["web_researcher"].get("web", {}).get("include_domains", [])
    known = "\n".join(f"- {f.statement}" for f in research.facts) or "(없음)"
    gaps = "\n".join(f"- {g}" for g in research.gaps) or "(없음)"
    user = (f"개념: {research.concept}\n\n이미 확인된 사실(다시 찾지 않는다):\n{known}\n\n"
            f"부족하거나 불확실한 부분:\n{gaps}\n\n"
            f"{knowledge_brief(research.concept, with_analogies=False)}")

    def domain_ok(url: str) -> bool:
        host = url.split("//", 1)[-1].split("/", 1)[0].lower()
        return any(host == d or host.endswith("." + d) for d in allowed)

    def check(w: WebFindings) -> list[str]:
        cited = {a.get("url") for a in llm.last_annotations}
        errs = []
        for f in w.facts:
            if cited and f.url not in cited:
                errs.append(f"'{f.url}'는 검색 결과에 없는 URL입니다. 검색 결과의 URL만 쓰세요.")
            elif not cited and not domain_ok(f.url):
                errs.append(f"'{f.url}'는 허용된 도메인이 아닙니다.")
        if len(w.facts) > 6:
            errs.append("facts는 6개 이하로.")
        return errs

    found = llm.structured(job, "web_researcher", prompt("researcher_web"), user, WebFindings, validate=check)
    sources = {a["url"]: WebSource(url=a["url"], title=a.get("title", ""), content=(a.get("content") or "")[:2000])
               for a in llm.last_annotations if a.get("url")}
    facts = list(research.facts)
    for i, f in enumerate(found.facts, 1):
        facts.append(ResearchFact(id=f"W{i}", statement=f.statement, kind=f.kind, source=f"web:{f.url}",
                                  importance=2))
        sources.setdefault(f.url, WebSource(url=f.url))
    used = {f.url for f in found.facts}
    return (research.model_copy(update={"facts": facts}),
            [s for u, s in sources.items() if u in used])


# ================= 2단계: 개요 작성 =================
def outliner(cfg: dict, llm: LLM, job: Job, research: Research, memory: AnalogyMemory | None = None,
             feedback: str | None = None, previous: Plan | None = None) -> Plan:
    memory = memory or AnalogyMemory()
    concept = research.concept
    if _mode(cfg, "outliner") == "stub":
        if concept.strip() == "스택":
            plan = stub_data.STACK_PLAN
        else:
            plan = Plan(concept=concept, key_message=research.core_idea, scope="개요", num_scenes=2,
                        is_simple=True, outline=[
                            OutlineScene(scene_id=1, purpose="훅", points=[f"{concept} 소개"]),
                            OutlineScene(scene_id=2, purpose="정의", points=[research.core_idea],
                                         fact_ids=[research.facts[0].id] if research.facts else [])])
        return _finish_outline(plan, research, memory)

    key = concept_key(concept)
    remembered = memory.get(key)
    taken = {_norm_analogy(v["analogy"]): v["concept"] for k, v in memory.all().items() if k != key}
    fact_ids = {f.id for f in research.facts}
    core_ids = {f.id for f in research.facts if f.importance == 3}

    def check(p: Plan) -> list[str]:
        lo_n = 4 if p.is_simple else 6  # 장 하나 5~8초: 55초 영상이면 6~10장, 간단한 개념(약 35초)은 4장부터
        errs = [] if lo_n <= p.num_scenes <= 10 else [f"num_scenes는 {lo_n}~10 (장 하나는 메시지 하나, 5~8초)"]
        if len(p.outline) != p.num_scenes:
            errs.append(f"outline 장면이 {len(p.outline)}개입니다. num_scenes({p.num_scenes})와 같게 하세요.")
        if crowded := [s.scene_id for s in p.outline if len(s.points) > 2]:
            errs.append(f"장면 {crowded}의 points가 3개 이상입니다. 장 하나는 5~8초라 1~2개만 담고, 넘치면 장면을 나누세요.")
        if [s.scene_id for s in p.outline] != list(range(1, len(p.outline) + 1)):
            errs.append("outline의 scene_id는 1부터 순서대로 매기세요.")
        used = {fid for s in p.outline for fid in s.fact_ids}
        if bad := used - fact_ids:
            errs.append(f"없는 fact id를 썼습니다: {sorted(bad)}. 조사 결과의 id만 쓰세요.")
        # 사람이 수정을 요청했으면 그 요청이 우선이다(예: "임베딩은 빼 줘"로 핵심 사실을 일부러 빼는 경우).
        errs += check_mnemonic(p.mnemonic)
        if (missing := core_ids - used) and not feedback:
            errs.append(f"핵심 사실(importance 3) {sorted(missing)}이 개요에 빠졌습니다.")
        if not remembered and p.analogy and _norm_analogy(p.analogy) in taken:
            errs.append(f"'{p.analogy}' 비유는 이미 '{taken[_norm_analogy(p.analogy)]}'에 썼습니다. 다른 비유를 고르세요.")
        return errs

    user = (f"{outline_example_text(concept)}"
            f"조사 결과:\n{research.model_dump_json(indent=2)}\n\n"
            f"{knowledge_brief(concept, memory)}")
    if feedback:
        user += f"\n\n이전 개요:\n{previous.model_dump_json(indent=2) if previous else '(없음)'}"
        user += f"\n\n사람의 수정 요청(feedback): {feedback}"
        if remembered:
            user += f"\n(비유는 '{remembered['analogy']}'로 고정되어 있어 바꿀 수 없다. 나머지를 고친다.)"
    plan = llm.structured(job, "outliner", prompt("outliner"), user, Plan, validate=check)
    return _finish_outline(plan, research, memory)


def _finish_outline(plan: Plan, research: Research, memory: AnalogyMemory) -> Plan:
    """같은 개념에는 같은 비유(기억이 있으면 코드로 강제), 근거 페이지는 개요가 쓴 사실에서 계산."""
    remembered = memory.get(concept_key(plan.concept))
    update: dict = {"source_pages": research.pages([f for s in plan.outline for f in s.fact_ids]),
                    "analogy_is_new": bool(plan.analogy) and not remembered, "analogy_approved": False}
    if remembered:
        update |= {"analogy": remembered["analogy"], "analogy_breaks": remembered.get("breaks")}
    return plan.model_copy(update=update)


def _norm_analogy(s: str) -> str:
    return "".join(ch for ch in s if ch.isalnum())


def _facts_for(plan: Plan, research: Research) -> str:
    used = {f for s in plan.outline for f in s.fact_ids}
    lines = [f"[{f.id}] ({f.kind}, {f.source}) {f.statement}" for f in research.facts
             if f.id in used or f.importance == 3]
    if research.gaps:
        lines.append("다루지 말 것(자료에 없거나 불확실): " + "; ".join(research.gaps))
    return "\n".join(lines)


# ================= 3단계: 스크립트 작성 =================
def scene_budgets(plan: Plan) -> dict[int, int]:
    """장면별 글자 예산. 말할 내용(points)이 많은 장면에 더 준다."""
    weights = {s.scene_id: max(1, len(s.points)) + 1 for s in plan.outline} or \
        {i: 1 for i in range(1, plan.num_scenes + 1)}
    total = sum(weights.values())
    return {sid: round(plan.target_chars * w / total) for sid, w in weights.items()}


EXEMPLARS_DIR = Path(__file__).resolve().parents[2] / "concepts" / "exemplars"


EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "concepts" / "examples"
EXAMPLES_MAX = 4  # 단계마다 보여 줄 예시 세트 상한. 지금은 있는 예시를 다 보여 준다(같은 개념 제외)


def example_sets(concept: str, n: int = 1) -> list[dict]:
    """예시 세트(개요·대본·콘티, concepts/examples/<개념>/) 중 n개를 고른다.
    같은 개념은 빼고, 같은 유형(과정형 등)을 먼저, 그다음 사람이 검토한 것을 먼저."""
    from app.knowledge import concept_key, concept_type

    key, ctype = concept_key(concept), concept_type(concept)
    sets = []
    for d in sorted(EXAMPLES_DIR.glob("*/meta.json")):
        meta = json.loads(d.read_text(encoding="utf-8"))
        if meta.get("concept_key") == key:
            continue
        files = {f: d.parent / f"{f}.json" for f in ("plan", "script", "storyboard")}
        if not all(p.exists() for p in files.values()):
            continue
        sets.append({"meta": meta, **{f: json.loads(p.read_text(encoding="utf-8")) for f, p in files.items()}})
    sets.sort(key=lambda s: (s["meta"].get("type") != ctype, not s["meta"].get("reviewed", False)))
    for s in sets:
        s["same_type"] = bool(ctype) and s["meta"].get("type") == ctype
    return sets[:n]


def _example_tag(s: dict) -> str:
    """예시마다 같은 유형인지 알려 준다. 다른 유형은 장 구성이 다를 수 있어 형식만 참고하게 한다."""
    t = s["meta"].get("type", "")
    return f"같은 유형({t})" if s.get("same_type") else f"다른 유형({t}): 장 구성은 다를 수 있으니 형식만 참고"


def outline_example_text(concept: str) -> str:
    """개요 에이전트용: 예시 개요들(같은 유형 먼저). 구조와 공식·예시 정하는 방식만 참고."""
    blocks = []
    for st in example_sets(concept, EXAMPLES_MAX):
        p = st["plan"]
        lines = [f"[{s['scene_id']}] {s['purpose']}: {' / '.join(s['points'])}" for s in p["outline"]]
        blocks.append(f"예시: {p['concept']}, {_example_tag(st)}\n"
                      f"핵심 메시지: {p['key_message']}\n외우기 공식: {' · '.join(p.get('mnemonic') or [])}"
                      f"{' (' + p['mnemonic_source'] + ')' if p.get('mnemonic_source') else ''}\n관통 예시: {p.get('example', '')}\n"
                      + "\n".join(lines))
    if not blocks:
        return ""
    return ("좋은 개요 예시. 구조와 공식·예시 정하는 방식만 참고하고 내용은 베끼지 않는다:\n\n"
            + "\n\n".join(blocks) + "\n\n")


def storyboard_example_text(concept: str) -> str:
    """콘티 에이전트용: 예시 콘티들(같은 유형 먼저). 무대 고르기, 장 사이 연결, 핵심어 쓰는 법 참고."""
    blocks = []
    for st in example_sets(concept, EXAMPLES_MAX):
        narr = {s["scene_id"]: s["narration"] for s in st["script"]["scenes"]}
        b = st["storyboard"]
        out = []
        for sh in b["shots"]:
            steps = "; ".join(f"'{x['at_word']}' {x['action']}{x['args'] or ''} ({x['what']})" for x in sh["build"])
            out.append(f"[{sh['scene_id']}] {narr.get(sh['scene_id'], '')}\n"
                       f"  관계 {sh['relation']['type']}: {sh['relation']['statement']} → {sh['layout']}, 주인공: {sh['focus']}\n"
                       f"  params: {json.dumps(sh['params'], ensure_ascii=False)}\n  build: {steps}"
                       + (f"\n  이어짐: {sh['carry']}" if sh.get("carry") else ""))
        blocks.append(f"예시: {b['concept']}, {_example_tag(st)}, 관통 예시 화면 문구: {b.get('example_on_screen', '')}\n"
                      + "\n".join(out))
    if not blocks:
        return ""
    return ("좋은 콘티 예시. 무대 고르기와 장 사이 연결 방식만 참고하고 내용은 베끼지 않는다:\n\n"
            + "\n\n".join(blocks) + "\n\n")


def exemplars_text(concept: str, n: int = EXAMPLES_MAX) -> str:
    """대본 작가용 예시 대본 n편: 같은 유형의 예시 세트를 먼저, 모자라면 concepts/exemplars/의 검토된 대본."""
    from app.knowledge import concept_key

    key = concept_key(concept)
    picked = [{"concept": s["script"]["concept"], "analogy": s["plan"].get("analogy"), "mnemonic": s["plan"].get("mnemonic"),
               "scenes": s["script"]["scenes"], "tag": _example_tag(s)} for s in example_sets(concept, n)]
    seen = {p["concept"] for p in picked}
    if len(picked) < n:
        cands = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(EXEMPLARS_DIR.glob("*.json")) if f.stem != key]
        cands.sort(key=lambda ex: not ex.get("reviewed", False))
        picked += [ex for ex in cands if ex["concept"] not in seen][: n - len(picked)]
    if not picked:
        return ""
    blocks = []
    for ex in picked:
        lines = [f"[{s['scene_id']}] {s['narration']}" for s in ex["scenes"]]
        extra = f", 외우기 공식: {' · '.join(ex['mnemonic'])}" if ex.get("mnemonic") else ""
        tag = f", {ex['tag']}" if ex.get("tag") else ""
        blocks.append(f"예시: {ex['concept']} (비유: {ex.get('analogy') or '-'}{extra}{tag})\n" + "\n".join(lines))
    return ("좋은 대본 예시(말투, 훅, 문장 길이, 오해를 짚는 방식을 참고하되 내용과 표현은 베끼지 않는다):\n"
            + "\n\n".join(blocks) + "\n\n")


def scriptwriter(cfg: dict, llm: LLM, job: Job, plan: Plan, research: Research,
                 feedback: str | None = None, previous: Script | None = None) -> Script:
    if _mode(cfg, "scriptwriter") == "stub":
        if plan.concept == "스택":
            return stub_data.STACK_SCRIPT
        return Script(concept=plan.concept, scenes=[
            ScriptScene(scene_id=s.scene_id, visual_intent=s.visual_idea or s.purpose,
                        narration=" ".join(s.points)[:120] or f"{plan.concept}의 핵심입니다.")
            for s in plan.outline])

    lo, hi = int(plan.target_chars * 0.9), int(plan.target_chars * 1.1)  # 지침과 같은 ±10%

    def check(s: Script) -> list[str]:
        errs = []
        if len(s.scenes) != plan.num_scenes:
            errs.append(f"장면 수가 {len(s.scenes)}개입니다. 개요대로 {plan.num_scenes}개로 맞추세요.")
        if not lo <= s.total_chars <= hi:
            per = ", ".join(f"{sc.scene_id}번 {len(sc.narration)}자" for sc in s.scenes)
            how = "줄이세요" if s.total_chars > hi else "늘리세요"
            errs.append(f"전체 글자 수가 {s.total_chars}자입니다. {lo}~{hi}자로 맞추세요. 현재 장면별: {per}. "
                        f"장면별 예산과 차이가 큰 장면부터 {how}. 나머지 장면은 그대로 두세요.")
        for sc in s.scenes:
            if any(c in sc.narration for c in "()[]\n\"“”"):
                errs.append(f"장면 {sc.scene_id}: 괄호, 따옴표, 줄바꿈을 쓰지 마세요.")
        if [sc.scene_id for sc in s.scenes] != list(range(1, len(s.scenes) + 1)):
            errs.append("scene_id는 1부터 순서대로 매기세요.")
        # 사람 검토로 확정한 말투·연결 규칙 중 코드로 확실히 잡히는 것 (편집장에게 가기 전에 거른다)
        errs += check_script([sc.narration for sc in s.scenes], plan.mnemonic, cfg.get("tts", {}).get("pronounce"))
        return errs

    budget = scene_budgets(plan)
    user = (f"개요:\n{plan.model_dump_json(indent=2)}\n\n"
            f"장면별 글자 예산(띄어쓰기 포함, ±10자): "
            + ", ".join(f"{sid}번 {n}자" for sid, n in budget.items())
            + f" / 합계 {plan.target_chars}자. 쓰고 나서 장면마다 글자 수를 세어 맞춘다.\n\n"
            f"{exemplars_text(plan.concept)}"
            f"조사한 사실(대본은 이 사실만 근거로 쓴다):\n{_facts_for(plan, research)}\n\n"
            f"{knowledge_brief(plan.concept, with_analogies=False)}")
    if feedback:
        user += f"\n\n이전 대본:\n{previous.model_dump_json(indent=2) if previous else '(없음)'}"
        user += f"\n\n수정 요청(feedback): {feedback}"
    return llm.structured(job, "scriptwriter", prompt("scriptwriter"), user, Script, validate=check)


# ---------------- Reviewer (편집장) ----------------
def reviewer(cfg: dict, llm: LLM, job: Job, plan: Plan, script: Script, pages: list[SourcePage],
             human_feedback: str | None = None, web_sources: list[WebSource] | None = None) -> ScriptReview:
    """전달력 검토와 팩트체크를 한 번에 한다. 팩트체크는 조사 결과가 아니라 원본 참고자료와 대조한다
    (조사 단계에서 잘못 정리한 내용도 여기서 걸러지게)."""
    if _mode(cfg, "reviewer") == "stub":
        return ScriptReview(hook=4, clarity=4, flow=4, outline_fit=4, summary="stub: 검토 생략")
    web = ""
    if web_sources:
        web = "웹 보충 출처(팩트체크 기준):\n" + "\n".join(
            f"[{s.url}] {s.title}\n{s.content[:1500]}" for s in web_sources) + "\n\n"
    user = (f"승인된 개요:\n{plan.model_dump_json(indent=2)}\n\n"
            f"{knowledge_brief(plan.concept, with_analogies=False)}\n\n"
            f"참고자료 발췌(팩트체크 기준):\n{source_excerpt(plan.concept, pages, plan.source_pages or None)}\n\n"
            f"{web}"
            f"대본:\n{script.model_dump_json(indent=2)}")
    if human_feedback:
        user += f"\n\n사람의 수정 요청(대본이 반영해야 함): {human_feedback}"
    return llm.structured(job, "reviewer", prompt("reviewer"), user, ScriptReview)


def review_to_feedback(review: ScriptReview, human_feedback: str | None) -> str:
    """편집장 검토를 대본 작가에게 줄 수정 요청으로 바꾼다. 사람 요청은 계속 함께 전달한다."""
    lines = []
    if human_feedback:
        lines.append(f"사람의 수정 요청(최우선): {human_feedback}")
    lines.append(f"편집장 총평: {review.summary}")
    lines += [f"- 장면 {f.scene_id} [사실 오류] {f.sentence} → {f.note}" for f in review.fact_issues
              if f.grounding == "error"]
    lines += [f"- 장면 {i.scene_id} [{i.aspect}] {i.problem} → {i.suggestion}" for i in review.issues]
    if review.hook_alternatives:
        lines.append("첫 문장 후보(참고): " + " / ".join(review.hook_alternatives))
    return "\n".join(lines)


# ---------------- Visual Director ----------------
def storyboarder(cfg: dict, llm: LLM, job: Job, plan: Plan, script: Script,
                 feedback: str | None = None, previous: Storyboard | None = None) -> Storyboard:
    """대본이 확정된 뒤, 장면마다 화면 구성(관계, 구도, 주인공, 쌓이는 순서)을 계획한다. 사람이 이 콘티를 승인한다."""
    html = cfg["video"].get("renderer", "manim") == "html"
    if _mode(cfg, "storyboarder") == "stub":
        if script.concept == "스택":
            return stub_data.stack_storyboard()
        return Storyboard(concept=script.concept, shots=[
            Shot(scene_id=s.scene_id, relation=Relation(type="summary", statement=s.narration[:30]),
                 layout="TitleCard", focus=script.concept,
                 params={"title": script.concept if s.scene_id == 1 else "", "subtitle": s.narration[:20]})
            for s in script.scenes])
    narr = {s.scene_id: s.narration for s in script.scenes}
    targets = sorted(int(k) for k in feedback) if isinstance(feedback, dict) else list(narr)

    def check(out: Storyboard) -> list[str]:
        errs = []
        got = sorted(s.scene_id for s in out.shots)
        if got != targets:
            errs.append(f"scene_id {targets}에 대한 콘티를 정확히 하나씩 만드세요. (받은 것: {got})")
        for sh in out.shots:
            if sh.scene_id in narr:
                errs += validate_shot(sh, narr[sh.scene_id], html)
        return errs

    plan_brief = {k: getattr(plan, k) for k in ("concept", "key_message", "analogy", "mnemonic",
                                                 "mnemonic_source", "example")}
    scenes = [{"scene_id": s.scene_id, "narration": s.narration, "hint": s.visual_intent} for s in script.scenes]
    user = (f"템플릿 카탈로그:\n{catalog_text(html)}\n\n"
            f"{storyboard_example_text(script.concept)}"
            f"개요 요약:\n{json.dumps(plan_brief, ensure_ascii=False, indent=2)}\n\n"
            f"확정된 대본:\n{json.dumps(scenes, ensure_ascii=False, indent=2)}\n\n"
            f"콘티를 짤 장면 scene_id: {targets}")
    if feedback:
        user += (f"\n\n이전 콘티(previous):\n{previous.model_dump_json(indent=2) if previous else '(없음)'}"
                 f"\n\n수정 요청(feedback):\n{json.dumps(feedback, ensure_ascii=False) if isinstance(feedback, dict) else feedback}")
    out = llm.structured(job, "storyboarder", prompt("storyboarder"), user, Storyboard, validate=check)
    if previous and isinstance(feedback, dict):  # 고친 장면만 바꿔 끼운다
        keep = {s.scene_id: s for s in previous.shots}
        keep.update({s.scene_id: s for s in out.shots})
        out = previous.model_copy(update={"shots": [keep[k] for k in sorted(keep)]})
    log_fallback_stages(job, out, narr)
    return out


def log_fallback_stages(job: Job, board: Storyboard, narr: dict[int, str]) -> None:
    """범용 무대(전용 무대가 없는 관계)를 쓴 장을 기록한다. 자주 나오는 관계부터 전용 무대를 만든다.
    작업 폴더의 fallback_stages.json(이 작업)과 jobs/fallback_stages.jsonl(전체 누적)에 남긴다."""
    from app.render.catalog import FALLBACK_LAYOUT

    rows = [{"job": job.id, "concept": board.concept, "scene_id": sh.scene_id, "relation": sh.relation.type,
             "statement": sh.relation.statement, "narration": narr.get(sh.scene_id, ""),
             "layout": sh.params.get("stage", {}).get("layout", "row")}
            for sh in board.shots if sh.layout == FALLBACK_LAYOUT]
    job.dir.mkdir(parents=True, exist_ok=True)
    (job.dir / "fallback_stages.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    if rows:
        log.info("범용 무대를 쓴 장 %d개: %s", len(rows), ", ".join(f"{r['scene_id']}장({r['relation']})" for r in rows))
        with (job.dir.parent / "fallback_stages.jsonl").open("a", encoding="utf-8") as fh:
            fh.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def director(cfg: dict, llm: LLM, job: Job, script: Script, durations: dict[int, float],
             previous: list[SceneSpec] | None = None,
             feedback: dict[int, str] | None = None,
             storyboard: Storyboard | None = None) -> list[SceneSpec]:
    if _mode(cfg, "director") == "stub":
        if script.concept == "스택":
            specs = stub_data.stack_specs()
        else:
            specs = [SceneSpec(scene_id=s.scene_id, duration_sec=0, template="TitleCard",
                               params={"title": script.concept if s.scene_id == 1 else "",
                                       "subtitle": s.narration[:40]})
                     for s in script.scenes]
        for s in specs:
            s.duration_sec = durations[s.scene_id]
        return specs

    targets = sorted(feedback) if feedback else [s.scene_id for s in script.scenes]
    narr = {s.scene_id: s.narration for s in script.scenes}
    scenes_in = [{"scene_id": s.scene_id, "duration_sec": round(durations[s.scene_id], 2),
                  "narration": s.narration, "visual_intent": s.visual_intent}
                 for s in script.scenes]

    shots = {sh.scene_id: sh for sh in storyboard.shots} if storyboard else {}

    def check(out: SceneSpecs) -> list[str]:
        errs = []
        got = sorted(s.scene_id for s in out.scenes)
        if got != targets:
            errs.append(f"scene_id {targets}에 대한 명세를 정확히 하나씩 만드세요. (받은 것: {got})")
        for s in out.scenes:
            sh = shots.get(s.scene_id)
            if sh is not None:  # 콘티의 관계·구도를 그대로 따른다
                if s.relation is None:
                    s.relation = sh.relation
                if layout_of(s) != sh.layout:
                    errs.append(f"장면 {s.scene_id}: 콘티의 구도는 {sh.layout}인데 명세는 {layout_of(s)}입니다. 콘티대로 만드세요")
            if s.relation is None:
                errs.append(f"장면 {s.scene_id}: relation(의미 관계)을 먼저 적으세요. 구도는 관계에서 정합니다")
            if s.scene_id in narr:
                errs += validate_spec(s, narr[s.scene_id])
        return errs

    html = cfg["video"].get("renderer", "manim") == "html"
    board = (f"승인된 콘티(이대로 옮긴다):\n{storyboard.model_dump_json(indent=2)}\n\n" if storyboard else "")
    user = (f"템플릿 카탈로그:\n{catalog_text(html)}\n\n{board}"
            f"전체 장면(상태 연속성 참고용):\n{json.dumps(scenes_in, ensure_ascii=False, indent=2)}\n\n"
            f"만들 장면 scene_id: {targets}")
    if feedback:
        prev = [p.model_dump() for p in (previous or []) if p.scene_id in feedback]
        user += (f"\n\n이전 명세(previous):\n{json.dumps(prev, ensure_ascii=False, indent=2)}"
                 f"\n\n수정 요청(feedback):\n{json.dumps(feedback, ensure_ascii=False, indent=2)}")
    out = llm.structured(job, "director", prompt("director"), user, SceneSpecs, validate=check)
    for s in out.scenes:
        s.duration_sec = durations[s.scene_id]
        for b in s.beats:
            b.at_sec = None  # 음성 단어 타이밍으로 다시 계산
    return out.scenes


# ---------------- Critic ----------------
def _keyframes(video: Path, spec: SceneSpec, max_frames: int = 4) -> list[str]:
    """비트 직후와 장면 끝에서 프레임을 뽑아 data URL로 돌려준다."""
    dur = probe_duration(video)
    times = [min((b.at_sec or 0) + 0.8, dur - 0.1) for b in spec.beats][: max_frames - 1]
    times.append(max(dur - 0.15, 0))
    urls = []
    with tempfile.TemporaryDirectory() as d:
        for i, t in enumerate(times):
            png = Path(d) / f"{i}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(video),
                            "-frames:v", "1", "-vf", "scale=360:-1", str(png)], check=True)
            urls.append("data:image/png;base64," + base64.b64encode(png.read_bytes()).decode())
    return urls


def critic(cfg: dict, llm: LLM, job: Job, spec: SceneSpec, preview: Path,
           narration: str = "") -> CriticVerdict:
    problems = []
    if not preview.exists():
        return CriticVerdict(scene_id=spec.scene_id, passed=False, problems=["미리보기 파일이 없습니다"])
    got = probe_duration(preview)
    if abs(got - spec.duration_sec) > 0.5:
        problems.append(f"길이 불일치: 명세 {spec.duration_sec:.1f}s, 렌더 {got:.1f}s. 비트 사이 간격을 늘리세요.")
    if _mode(cfg, "critic") == "stub" or problems:
        return CriticVerdict(scene_id=spec.scene_id, passed=not problems, problems=problems)

    content = [{"type": "text", "text": f"내레이션: {narration}\n\n장면 명세:\n{spec.model_dump_json(indent=2)}"}]
    content += [{"type": "image_url", "image_url": {"url": u}} for u in _keyframes(preview, spec)]
    verdict = llm.structured(job, "critic", prompt("critic"), content, CriticVerdict)
    verdict.scene_id = spec.scene_id
    return verdict
