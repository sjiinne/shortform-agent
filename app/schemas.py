"""에이전트 사이에서 주고받는 데이터 스키마.

모든 에이전트는 이 모델을 입력으로 받고 이 모델을 출력한다.
LLM 출력도 여기서 검증되므로, 스키마가 곧 에이전트 간 계약이다.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class SourcePage(BaseModel):
    """Ingestor 출력: 강의자료 한 페이지."""

    page: int
    markdown: str


class ResearchFact(BaseModel):
    """조사 단계에서 정리한 사실 하나. 대본은 여기 있는 사실만 쓴다."""

    id: str = Field(description="F1, F2 ... 처럼 고유한 번호")
    statement: str = Field(description="비전공자도 읽을 수 있게 정리한 사실 한 문장")
    kind: Literal["definition", "key_point", "example", "misconception", "limit", "prerequisite"]
    source: str = Field(description="근거 위치: 'p.3'처럼 참고자료 페이지, '개념지식', 또는 웹 보충은 'web:<URL>'")
    importance: int = Field(2, ge=1, le=3, description="3=핵심, 2=있으면 좋음, 1=참고")
    quote: str = Field("", description="웹 검색 발췌에 포함된 원문 인용")


class LectureItem(BaseModel):
    id: str = Field(pattern=r"^L[1-9][0-9]*$")
    statement: str = Field(min_length=1, max_length=220)
    page: int = Field(ge=1)
    quote: str = Field(min_length=4, max_length=220, description="해당 페이지에서 그대로 옮긴 짧은 근거")


class Research(BaseModel):
    """1단계 Researcher 출력: 자료조사·정보정리·핵심 내용 파악."""

    concept: str
    core_idea: str = Field(description="이 개념의 핵심을 한 문장으로")
    summary: str = Field(description="자료에서 파악한 내용 요약, 3~5문장")
    facts: list[ResearchFact]
    lecture_items: list[LectureItem] = Field(default_factory=list, max_length=8, description="강의가 명시한 필수 항목을 원래 순서대로")
    lecture_coverage_uncertain: bool = False
    prerequisites: list[str] = Field(default_factory=list, description="이해에 필요한 전제 개념")
    gaps: list[str] = Field(default_factory=list, description="자료에 없거나 불확실해서 영상에서 피해야 할 것")

    def pages(self, fact_ids: list[str] | None = None) -> list[int]:
        out = set()
        for f in self.facts:
            if (fact_ids is None or f.id in fact_ids) and f.source.startswith("p."):
                num = f.source[2:].split(",")[0].strip()
                if num.isdigit():
                    out.add(int(num))
        return sorted(out)


class WebSource(BaseModel):
    """웹 보충 조사로 찾은 출처. 편집장 팩트체크와 사람 확인에 쓴다."""

    url: str
    title: str = ""
    content: str = Field("", description="검색 엔진이 돌려준 본문 발췌")


class WebResearchFinding(BaseModel):
    statement: str = Field(description="비전공자도 읽을 수 있게 정리한 사실 한 문장")
    kind: Literal["definition", "key_point", "example", "misconception", "limit", "prerequisite"]
    url: str = Field(description="이 사실의 근거가 된 검색 결과 URL")
    quote: str = Field(min_length=12, max_length=350, description="출처의 발췌에서 그대로 옮긴 문장")


class WebResearchFindings(BaseModel):
    facts: list[WebResearchFinding] = Field(max_length=6)


class OutlineScene(BaseModel):
    scene_id: int
    purpose: str = Field(description="이 장면의 역할: 훅, 정의, 비유, 동작 설명, 오해 바로잡기, 정리 등")
    points: list[str] = Field(description="이 장면에서 말할 핵심. 보통 1개, 많아야 2개. 짧은 구절로")
    fact_ids: list[str] = Field(default_factory=list, description="근거로 쓰는 Research.facts의 id")
    lecture_item_ids: list[str] = Field(default_factory=list, description="이 장면에서 실제 설명할 필수 강의 항목 ID")
    visual_idea: str = Field("", description="화면 아이디어 한 줄")


class Plan(BaseModel):
    """2단계 Outliner 출력: 영상 개요."""

    concept: str
    key_message: str = Field(description="영상이 남길 핵심 메시지 한 문장")
    scope: str = Field(description="이번 영상에서 다루는 범위")
    analogy: str | None = None
    analogy_breaks: str | None = Field(None, description="비유가 실제 동작과 달라지는 지점")
    mnemonic: list[str] = Field(default_factory=list,
                                description="외우기 공식: 개념의 동작을 2~3개 동사로. 예: ['찾고', '참고하고', '답하고']")
    mnemonic_source: str | None = Field(None, description="공식이 나온 이름 풀이. 예: '검색·증강·생성'. 없으면 null")
    example: str = Field("", description="영상 전체를 관통하는 구체적 예시 하나. 예: '회사 휴가 규정을 묻는 질문'")
    num_scenes: int = Field(ge=1, le=10)
    is_simple: bool = Field(False, description="간단한 개념이면 40초 미만도 허용")
    target_chars: int = Field(370, description="내레이션 목표 글자 수")
    outline: list[OutlineScene] = Field(default_factory=list)
    lecture_items: list[LectureItem] = Field(default_factory=list, max_length=8)
    source_pages: list[int] = Field(default_factory=list, description="시스템이 개요의 fact_ids에서 채운다")
    analogy_is_new: bool = Field(False, description="시스템이 채운다. 비유 기억에 없던 새 비유인지")
    analogy_approved: bool = Field(False, description="시스템이 채운다. 사람이 개요를 승인하면 True")


class ScriptScene(BaseModel):
    scene_id: int
    narration: str
    visual_intent: str
    fact_ids: list[str] = Field(default_factory=list, description="장면 내용의 근거가 되는 조사 사실 ID")


class DirectScene(ScriptScene):
    lecture_item_ids: list[str] = Field(default_factory=list)
    fact_ids: list[str] = Field(min_length=1)


    @field_validator("narration")
    @classmethod
    def spell_count_range(cls, value: str) -> str:
        return re.sub(r"(?<![\d.,-])(\d+)\s*~\s*(\d+)개", r"\1개에서 \2개", value)


class DirectDraft(BaseModel):
    key_message: str = Field(min_length=1)
    example: str = Field(min_length=1)
    scenes: list[DirectScene] = Field(min_length=1, max_length=10)


class NarrationFix(BaseModel):
    scene_id: int
    narration: str


class NarrationFixes(BaseModel):
    """길이 맞추기: 고르라고 한 장만 다시 쓴 내레이션. 나머지 장은 코드가 원문 그대로 둔다."""

    scenes: list[NarrationFix]


class Script(BaseModel):
    """Scriptwriter 출력."""

    concept: str
    scenes: list[ScriptScene]

    @property
    def total_chars(self) -> int:
        return sum(len(s.narration) for s in self.scenes)


class ReviewIssue(BaseModel):
    scene_id: int
    aspect: Literal["hook", "clarity", "jargon", "flow", "outline", "tone", "feedback", "visual"]
    severity: Literal["must", "nice"] = Field(
        "nice", description="must: 오해를 부르거나 개요·사람 요청을 어기거나 이해가 안 되는 문제. nice: 다듬으면 좋은 것")
    problem: str
    suggestion: str = Field(description="구체적인 고친 문장이나 방향")


class ScriptReview(BaseModel):
    """Reviewer(편집장) 출력. 대본 작가보다 상위 모델이 비전공자 시청자 입장에서 검토한다."""

    hook: int = Field(ge=1, le=5, description="첫 3초 안에 계속 보고 싶게 만드는가")
    clarity: int = Field(ge=1, le=5, description="비전공자가 한 번 듣고 이해하는가")
    flow: int = Field(ge=1, le=5, description="장면 사이가 자연스럽게 이어지는가")
    outline_fit: int = Field(ge=1, le=5, description="승인된 개요와 사람의 수정 요청을 지켰는가")
    summary: str = Field(description="총평 한두 문장")
    issues: list[ReviewIssue] = Field(default_factory=list)
    hook_alternatives: list[str] = Field(default_factory=list, description="더 나은 첫 문장 후보 최대 3개")
    missing_lecture_item_ids: list[str] = Field(default_factory=list, description="실제 내레이션에서 빠지거나 뜻이 흐려진 필수 강의 항목 ID")
    fact_issues: list["FactIssue"] = Field(
        default_factory=list, description="팩트체크: 참고자료에 근거가 없는 문장(model_knowledge)이나 틀린 문장(error)")

    def passed(self, threshold: int = 4) -> bool:
        """점수가 모두 기준 이상이고, 반드시 고쳐야 할(must) 지적과 사실 오류(error)가 없어야 통과."""
        return (min(self.hook, self.clarity, self.flow, self.outline_fit) >= threshold
                and not self.missing_lecture_item_ids
                and not any(i.severity == "must" for i in self.issues)
                and not any(f.grounding == "error" for f in self.fact_issues))


class FactIssue(BaseModel):
    scene_id: int
    sentence: str
    grounding: Literal["source", "model_knowledge", "error"]
    note: str = ""


class FactReport(BaseModel):
    """FactChecker 출력."""

    issues: list[FactIssue] = Field(default_factory=list)
    missing_lecture_item_ids: list[str] = Field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return any(i.grounding == "error" for i in self.issues)


class WordTiming(BaseModel):
    word: str
    start: float
    end: float


class SceneAudio(BaseModel):
    """Narrator 출력 (장면 1개)."""

    scene_id: int
    path: str
    duration: float
    words: list[WordTiming] = Field(default_factory=list)


class Beat(BaseModel):
    """장면 안에서 특정 단어가 나올 때 실행할 동작."""

    at_word: str | None = None
    at_sec: float | None = Field(None, description="Narrator 이후 at_word로부터 계산")
    action: str
    args: dict[str, Any] = Field(default_factory=dict)


class Relation(BaseModel):
    """장면이 전달하는 요소들 사이의 의미 관계. 구도는 이 관계에서 정해진다(catalog.RELATIONS)."""

    type: str = Field(description="catalog.RELATIONS의 키: intro, transfer, sequence, change, correction ...")
    statement: str = Field(description="관계를 한 문장으로. 예: 'AI가 자료를 찾아 읽는다'")
    elements: list[str] = Field(default_factory=list, description="관계에 등장하는 요소. 내레이션의 낱말을 그대로")


class BuildStep(BaseModel):
    """콘티의 한 순간: 내레이션의 이 낱말에서 화면에 무엇이 나타나거나 바뀌는지. 그대로 비트(Beat)가 된다."""

    at_word: str = Field(description="그 장면 내레이션을 띄어쓰기로 나눈 낱말 하나(문장부호 포함 그대로)")
    what: str = Field(description="그 순간 화면에서 일어나는 일 한 줄(사람이 읽는 설명). 예: 틀린 답 말풍선에 X")
    action: str = Field(description="카탈로그에 있는 그 템플릿의 동작 이름. 예: wrong")
    args: dict[str, Any] = Field(default_factory=dict, description="동작 인자. 예: {\"index\": 1}")


class Rewrite(BaseModel):
    """콘티 작가의 대본 수정 제안: 화면으로 보여줄 수 없는 문장을 바꾸자는 것. 사람이 승인할 때 고른다."""

    old: str = Field(description="바꿀 원래 문장(내레이션에 그대로 있는 부분)")
    new: str = Field(description="바꿀 문장")
    reason: str = Field(description="왜 바꾸면 보여줄 수 있는지 한 줄")


class IllustrationBrief(BaseModel):
    subject: str = Field(min_length=1, max_length=240, description="삽화에 실제로 그릴 핵심 소재와 배치")
    reference_ids: list[str] = Field(default_factory=list, max_length=2, description="화풍 또는 구도가 맞는 갤러리 이미지 ID")
    reuse_reference_id: str = Field("", max_length=40, description="기존 이미지 내용과 고정 글자까지 정확히 맞을 때 그대로 쓸 갤러리 ID")
    focal_detail: str = Field("", max_length=160, description="시청자가 첫눈에 읽어야 할 시각 단서 하나")
    generation_reason: str = Field("", max_length=240, description="템플릿으로 전달하기 어려운 단서와 삽화가 추가하는 정보")
    continuity: str = Field("", max_length=300, description="다음 장면과 이어지는 요소의 색·형태·방향, 그리고 HTML 합성 여부")


class ObjectPosition(BaseModel):
    x: int = Field(ge=140, le=940, description="물체 중심 x, 1080px 기준")
    y: int = Field(ge=180, le=1280, description="물체 중심 y, 1920px 기준")


class ObjectMotion(BaseModel):
    """한 장면의 독립 SVG 소품과 이동."""

    name: str = Field(min_length=1, max_length=60)
    shape: Literal["phone", "laptop", "document", "folder", "book", "robot", "search", "parcel", "desk", "paper_sheet"]
    start: ObjectPosition
    end: ObjectPosition
    beat_index: int | None = Field(None, ge=0, le=4, description="0부터 세는 build 항목. null이면 장 시작")
    starts_visible: bool = Field(False, description="동작이 시작되기 전에도 물체를 보일지")
    size: int = Field(180, ge=80, le=760, description="SVG 물체 크기(px). 책상은 화면 폭의 약 65~70%까지 사용 가능")
    duration_sec: float = Field(.65, ge=.2, le=1.5)
    end_scale: float = Field(1, ge=.35, le=1.5)


class VisualIntent(BaseModel):
    """Why this shot needs its chosen visual, independent of the renderer."""

    role: Literal["hook", "definition", "mechanism", "example", "application", "comparison", "caution", "closing"]
    takeaway: str = Field(min_length=1, max_length=120, description="시청자가 이 장면에서 알아야 할 핵심 하나")
    evidence: str = Field(min_length=1, max_length=160, description="확정 대본에서 그대로 옮긴 근거 구절")
    visual_action: str = Field(min_length=1, max_length=120, description="이 메시지를 전달하는 화면의 관계나 동작")
    continues_scene_id: int | None = Field(None, ge=1, description="같은 대상의 위치나 상태가 직전 장면에서 이어질 때만 기입")


class Shot(BaseModel):
    """콘티 한 장(화면 하나). 대본이 확정된 뒤, 장면 내레이션에 맞춰 화면 구성을 계획한다."""

    scene_id: int
    visual_intent: VisualIntent | None = Field(None, description="템플릿을 고르기 전에 결정한 장면 역할과 근거")
    relation: Relation = Field(description="이 화면이 보여줄 요소들의 의미 관계")
    layout: str = Field(description="관계에 맞는 구도. 예: Chapter:search, IconStage:pipeline, FlowDiagram")
    focus: str = Field(description="시선이 가야 할 주인공 하나")
    params: dict[str, Any] = Field(default_factory=dict,
                                   description="템플릿 파라미터(카탈로그대로). IconStage의 layout, Chapter의 stage.kind는 "
                                               "layout에서 채워지므로 생략해도 된다")
    on_screen: list[str] = Field(default_factory=list, description="화면에 나오는 요소들(내레이션 낱말로)")
    build: list[BuildStep] = Field(default_factory=list, description="말하는 순간마다 쌓이는 순서, 2~5개")
    carry: str = Field("", description="앞 화면에서 이어지는 요소(같은 질문 카드 등). 없으면 빈칸")
    illustration: IllustrationBrief | None = None
    object_motions: list[ObjectMotion] = Field(default_factory=list, max_length=3)
    rewrite: Rewrite | None = Field(None, description="보여줄 수 없는 문장이 있을 때만. build는 바뀐 문장 기준으로 쓴다")


class Storyboard(BaseModel):
    """콘티 단계 출력: 장면마다 화면 하나의 구성 계획. 사람이 승인한 뒤 Director가 템플릿 명세로 옮긴다."""

    concept: str
    example_on_screen: str = Field("", description="장을 건너 이어지는 예시를 화면에 쓰는 문구. 예: 연차 며칠이에요?")
    shots: list[Shot]


class SceneSpec(BaseModel):
    """Visual Director 출력. 템플릿이 있으면 LLM이 코드를 짜지 않는다."""

    scene_id: int
    relation: Relation | None = None
    duration_sec: float
    template: str = Field(description="StackViz, TitleCard ... 또는 custom")
    params: dict[str, Any] = Field(default_factory=dict)
    beats: list[Beat] = Field(default_factory=list)
    object_motions: list[ObjectMotion] = Field(default_factory=list, max_length=3)
    caption_keywords: list[str] = Field(default_factory=list)
    fallback_custom: str | None = None


class CriticVerdict(BaseModel):
    """Critic 출력 (장면 1개)."""

    scene_id: int
    passed: bool
    problems: list[str] = Field(default_factory=list)


ScriptReview.model_rebuild()  # fact_issues가 아래에 정의된 FactIssue를 참조
