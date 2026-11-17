"""stub 모드에서 쓰는 고정 결과.

LLM 없이 파이프라인 전체를 확인하기 위한 것이다. "스택"은 손으로 쓴 완성본이고,
다른 개념은 강의자료 텍스트를 잘라 만든 최소 결과를 돌려준다.
"""

from __future__ import annotations

from app.schemas import (Beat, BuildStep, OutlineScene, Plan, Relation, Research, ResearchFact, Script, ScriptScene,
                         SceneSpec, Shot, Storyboard)

STACK_RESEARCH = Research(
    concept="스택",
    core_idea="스택은 마지막에 넣은 것을 가장 먼저 꺼내는 자료구조다.",
    summary="스택은 한쪽 끝에서만 넣고 뺀다. 넣기는 push, 빼기는 pop, 맨 위 확인은 peek이다. "
            "세 동작 모두 맨 위에서만 일어나서 빠르다. 뒤로 가기, 함수 호출, 실행 취소에 쓰인다.",
    facts=[
        ResearchFact(id="F1", statement="스택은 마지막에 넣은 것을 가장 먼저 꺼낸다(LIFO).", kind="definition",
                     source="p.1", importance=3),
        ResearchFact(id="F2", statement="넣는 동작은 push, 꺼내는 동작은 pop이다.", kind="key_point",
                     source="p.1", importance=3),
        ResearchFact(id="F3", statement="peek은 맨 위를 꺼내지 않고 확인만 한다.", kind="key_point",
                     source="p.1", importance=2),
        ResearchFact(id="F4", statement="push, pop, peek은 맨 위에서만 일어나 아주 빠르다.", kind="key_point",
                     source="p.1", importance=2),
        ResearchFact(id="F5", statement="뒤로 가기, 함수 호출, 실행 취소가 스택으로 동작한다.", kind="example",
                     source="p.1", importance=2),
    ],
)

STACK_PLAN = Plan(
    concept="스택",
    key_message="스택은 마지막에 넣은 것을 가장 먼저 꺼내는(LIFO) 자료구조다.",
    scope="push, pop, peek 동작과 대표 활용 사례",
    analogy="접시 쌓기",
    num_scenes=5,
    is_simple=False,
    target_chars=360,
    outline=[
        OutlineScene(scene_id=1, purpose="훅과 비유", points=["접시 쌓기 비유", "마지막 접시를 먼저 꺼냄"],
                     fact_ids=["F1"], visual_idea="제목 카드"),
        OutlineScene(scene_id=2, purpose="동작 설명", points=["push로 A, B, C를 넣음"], fact_ids=["F2"],
                     visual_idea="스택에 push"),
        OutlineScene(scene_id=3, purpose="동작 설명", points=["pop은 맨 위부터", "LIFO"], fact_ids=["F1", "F2"],
                     visual_idea="스택에서 pop"),
        OutlineScene(scene_id=4, purpose="동작 설명", points=["peek은 확인만", "모두 빠름"], fact_ids=["F3", "F4"],
                     visual_idea="peek 강조"),
        OutlineScene(scene_id=5, purpose="활용과 정리", points=["뒤로 가기, 함수 호출, 실행 취소"], fact_ids=["F5"],
                     visual_idea="활용 목록"),
    ],
)

STACK_SCRIPT = Script(
    concept="스택",
    scenes=[
        ScriptScene(scene_id=1, visual_intent="제목 카드와 접시 비유",
                    narration="스택은 접시를 쌓는 것과 같아요. 마지막에 올린 접시를 가장 먼저 꺼내죠. "
                              "이 규칙 하나가 스택의 전부입니다."),
        ScriptScene(scene_id=2, visual_intent="빈 스택에 A, B, C를 차례로 push",
                    narration="스택에 데이터를 넣는 동작을 push라고 합니다. A를 넣고, B를 넣고, C를 넣으면 "
                              "항상 맨 위에 차곡차곡 쌓입니다."),
        ScriptScene(scene_id=3, visual_intent="맨 위에서부터 pop, LIFO 강조",
                    narration="꺼내는 동작은 pop입니다. 맨 위의 C가 먼저 나오고, 그다음 B가 나옵니다. "
                              "나중에 들어온 것이 먼저 나온다고 해서 LIFO라고 부릅니다."),
        ScriptScene(scene_id=4, visual_intent="peek으로 맨 위만 확인, O(1) 표시",
                    narration="맨 위를 꺼내지 않고 확인만 하는 것은 peek입니다. push, pop, peek 모두 "
                              "맨 위에서만 일어나서 아주 빠르게 끝납니다."),
        ScriptScene(scene_id=5, visual_intent="활용 사례 세 가지 목록",
                    narration="브라우저의 뒤로 가기, 프로그램의 함수 호출, 편집기의 실행 취소가 모두 스택으로 "
                              "동작합니다. 마지막 것부터 되돌린다, 이것만 기억하세요."),
    ],
)


def stack_specs() -> list[SceneSpec]:
    """duration_sec는 Narrator 이후 실제 음성 길이로 덮어쓴다."""
    return [
        SceneSpec(scene_id=1, duration_sec=0, template="TitleCard",
                  relation=Relation(type="intro", statement="스택은 마지막에 올린 것을 먼저 꺼낸다",
                                    elements=["스택은", "접시를"]),
                  params={"title": "스택 (Stack)", "subtitle": "마지막에 넣은 것이 먼저 나온다"}),
        SceneSpec(scene_id=2, duration_sec=0, template="StackViz",
                  relation=Relation(type="state", statement="push로 A, B, C가 차례로 쌓인다", elements=["push라고"]),
                  params={"items": [], "label": "push"},
                  beats=[Beat(at_word="A를", action="push", args={"value": "A"}),
                         Beat(at_word="B를", action="push", args={"value": "B"}),
                         Beat(at_word="C를", action="push", args={"value": "C"})]),
        SceneSpec(scene_id=3, duration_sec=0, template="StackViz",
                  relation=Relation(type="state", statement="pop하면 맨 위부터 나온다", elements=["pop입니다."]),
                  params={"items": ["A", "B", "C"], "label": "pop"},
                  beats=[Beat(at_word="C가", action="pop"),
                         Beat(at_word="B가", action="pop")]),
        SceneSpec(scene_id=4, duration_sec=0, template="StackViz",
                  relation=Relation(type="state", statement="peek은 꺼내지 않고 맨 위를 본다", elements=["peek입니다."]),
                  params={"items": ["A", "B"], "label": "peek"},
                  beats=[Beat(at_word="peek입니다.", action="peek")]),
        SceneSpec(scene_id=5, duration_sec=0, template="TitleCard",
                  relation=Relation(type="summary", statement="뒤로 가기, 함수 호출, 실행 취소가 스택이다",
                                    elements=["뒤로", "함수", "실행"]),
                  params={"title": "어디에 쓰일까?", "bullets": ["브라우저 뒤로 가기", "함수 호출", "실행 취소"]},
                  beats=[Beat(at_word="뒤로", action="show_bullet", args={"index": 0}),
                         Beat(at_word="함수", action="show_bullet", args={"index": 1}),
                         Beat(at_word="실행", action="show_bullet", args={"index": 2})]),
    ]


def stack_storyboard() -> Storyboard:
    """스택 예시 콘티. stack_specs의 관계·구도·파라미터·비트를 콘티 형태로 옮긴 것."""
    shots = []
    for sp in stack_specs():
        build = [BuildStep(at_word=b.at_word, what=f"{b.action} {b.args}".strip(), action=b.action, args=b.args)
                 for b in sp.beats]
        shots.append(Shot(scene_id=sp.scene_id, relation=sp.relation, layout=sp.template, params=sp.params,
                          focus=sp.params.get("title") or sp.params.get("label") or "스택", build=build))
    return Storyboard(concept="스택", shots=shots)
