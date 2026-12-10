"""템플릿 카탈로그와 scene_spec 검증기.

- CATALOG는 Visual Director 프롬프트에 그대로 들어간다(LLM이 쓸 수 있는 부품 목록).
- validate_spec은 렌더 전에 결정적으로 오류를 잡는다. 오류 메시지는 LLM에게 돌려줘서
  고치게 한다. 렌더하고 비전 모델로 검사하는 것보다 훨씬 싸고 확실하다.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from app.schemas import SceneSpec, Shot

ICON_INDEX = Path(__file__).resolve().parents[2] / "assets" / "icons" / "index.json"


CATALOG: dict[str, dict] = {
    "Chapter": {
        "html_only": True,
        "use": "장(chapter) 하나: 화면은 무대 하나. 제목, 꼬리표, 진행 표시는 두지 않는다. 핵심어(개념 이름 등)는 keyword 동작으로 "
               "말하는 순간 무대 가운데에 크게 띄워 강조한다. 무대 종류(stage.kind)는 관계에 맞춰 고른다. "
               "외우기 공식의 단계 장이면 step(1~3)을 적어 그 단계 색으로 칠한다. 같은 예시(질문 문장)를 장을 건너 똑같이 쓴다",
        "params": {
            "step": "int 1~3, 선택. 외우기 공식의 몇 번째 단계 장인지",
            "stage": "{kind, ...}. kind별 필드: "
                     "chat{messages:[{who: user|ai, text: 22자 이내}], 1~3개} | "
                     "blocked{from:{icon,label}, to:{icon,label}} (A가 B에 닿지 못함) | "
                     "steps{steps:[2~3개 단계 이름], mode: rows(세로 절차)|flow(가로 흐름)|acronym(약어 풀이), source:[뜻, 선택], letters:[약어 글자, 선택], english:[영어 원어, 선택], arrows: 선택 bool} "
                     "(약어 이름 풀이에는 acronym, letters·source 필수, english는 선택. 이름을 풀 때 같은 뜻의 동사를 화면에 반복하지 않음) | "
                     "search{query: 14자 이내, docs: 3~6, hit: 0부터, miss: 선택 bool(엉뚱한 조각을 찾은 경우 빨강+X)} (자료 더미에서 찾기) | "
                     "attach{query, piece: 14자 이내} (찾은 조각을 질문에 붙여 건넴) | "
                     "answer{query, piece, answer: 16자 이내, source: 16자 이내} (근거 보고 답함) | "
                     "myth{mode: text(기본)|icons, wrong:{label,icon: 선택}, right:{label,icon: 선택}} (오해와 실제 동작은 기본적으로 문구·취소선·체크로 표시) | "
                     "fill{sentence: 14자 이내, 빈칸은 ___, options:[{text: 6자 이내, likely: bool}] 2~4개} "
                     "(문장 빈칸에 들어갈 말 후보 중 그럴듯한 것을 골라 채움. AI가 다음 말을 고르는 방식) | "
                     "split{sentence: 14자 이내(선택), tokens: [조각들] 2~8개, 각 5자 이내, label: 선택, "
                     "alt: 선택 {label, sentence, tokens} (두 문장을 위아래로 놓고 조각 수 비교. 동작 alt로 아래 줄을 쪼갬)} "
                     "(문장이 조각으로 쪼개지거나, 조각이 하나씩 이어 붙어 문장이 됨. 개수 세기) | "
                     "map{points:[{label: 7자 이내, x: -1~1, y: -1~1(위가 +)}] 2~6개, query: 선택 {label: 8자 이내, x, y}, "
                     "coords: 선택 bool(점마다 숫자 좌표 [x, y, …]를 함께 표시)} "
                     "(뜻 지도: 글마다 뜻에 따라 좌표가 정해지고, 뜻이 비슷한 글끼리 가까이 놓인다. 질문 점에서 가까운 글을 찾는다. "
                     "관계 설명용은 모든 point에 x,y 대신 group: near 또는 far를 지정한다. query 좌표도 자동 배치한다. 실제 좌표 설명에는 x,y를 쓴다) | "
                     "meter{label: 1~12자, maximum: 양의 정수, levels: 0~maximum 수치 1~5개, unit: 선택 1~4자, mode: bar(기본)|cells} "
                     "(비율은 연속 막대, 셀 수가 의미 있는 1~12개의 개별 자원은 cells. 수치는 승인된 대본·자료의 값만 사용) | "
                     "compare{left,right: 비교 대상 각각 1~8자, rows:[{label,left,right}] 1~3개, 각 1~9자, mode: table(기본)|spotlight} "
                     "(공통 기준을 한 번에 보거나, 내레이션의 현재 비교 기준만 크게 표시) | "
                     "trace{parts:[구간 이름] 2~5개, 각 1~8자, mode: 선택 cards(기본)|document|track} "
                     "(카드, 한 문서, 또는 한 시간축 위에서 처리한 구간과 건너뛴 구간 표시) | "
                     "surface{items:[{label: 1~7자, shape: message|document|card}] 1~4개} (책상 상판에 자료가 올라옴) | "
                     "tree{nodes:[{label: 1~7자, parent: 앞 노드의 번호}], mode: 선택 branches(기본)|outline} "
                     "(2~6개, 루트 0번은 parent 생략, 최대 3층. 가지를 한눈에 비교하거나 들여쓰기로 경로를 읽음) | "
                     "layers{layers:[층 이름 1~10자], mode: 선택 stack(기본)|nested} "
                     "(2~4개. 층을 위아래로 쌓거나, 실제로 서로 감싼 층을 바깥부터 안으로 표시) | "
                     "exchange{sender,receiver,request,result: 각 1~8자, mode: 선택 lanes(기본)|vertical} "
                     "(요청·응답 카드 왕복. 좌우 주체와 가로 레인, 또는 위아래 주체 사이의 세로 레인) | "
                     "select{options:[후보 이름 1~7자] 2~4개, destination: 1~8자, mode: 선택 move(기본)|spotlight} "
                     "(고른 카드가 목적지로 이동하거나, 이동 없이 후보 줄에서 두드러짐. spotlight에서는 destination 생략 가능) | "
                     "parts{whole: 1~10자, parts:[조각 이름 1~6자] 2~4개, mode: 선택 strip(기본)|pages} "
                     "(가로 블록이나 위아래 문서 구간으로 분리하고 필요하면 다시 합침) | "
                     "branch{condition: 1~14자, paths:[두 경로 이름] 각 1~12자, mode: fork(기본)|gate} "
                     "(둘 중 선택한 가지 강조, 또는 움직이는 표시가 실제로 한 경로를 통과) | "
                     "region{label: 영역 이름 1~12자, capacity: 슬롯 수 1~4, items:[{id,label: 1~8자}] 1~6개, mode: column(기본)|tray} "
                     "(세로 목록과 가로 트레이 중 선택. 카드는 insert 전까지 숨김) | "
                     "board{layout: row|column|grid|ring, mode: cards(기본)|nodes(필요할 때 원형 아이콘), items:[{id, label: 8자 이내, icon: 선택}] 1~6개, "
                     "groups: 선택 [{label: 8자 이내, ids:[item id]}] 2개까지, links: 선택 [{from, to, label: 6자 이내 선택}] 6개까지} "
                     "(범용 무대: 카드, 점선 묶음 상자, 화살표. 전용 무대가 없는 관계에만 쓴다. "
                     "포함·구성은 groups, 흐름·전달은 links, 반복은 layout ring + 고리처럼 이어지는 links, 비교는 row 두 카드)",
        },
        "actions": {
            "wrong": {"index": "chat: 틀린 말풍선에 ✕"},
            "right": {"index": "chat: 맞는 말풍선에 ✓"},
            "show_from": {}, "show_to": {}, "block": {"_": "blocked"},
            "slots": {"_": "steps: 빈 자리를 먼저 깔기"}, "step": {"index": "steps: 몇 번째 단계"},
            "all": {"_": "steps: 전체를 한 번 짚기(정리)"},
            "query": {"_": "search/attach/answer: 질문 카드, map: 질문 점"}, "docs": {"_": "search: 자료 더미"},
            "scan": {"_": "search: 돋보기가 훑고 맞는 조각 표시"}, "piece": {"_": "attach: 조각 등장"},
            "attach": {"_": "attach: 조각을 질문에 붙임"}, "send": {"_": "attach: AI에게 건넴"},
            "answer": {"_": "answer: 답변 카드"}, "source": {"_": "answer: 출처"},
            "cross": {"_": "myth: 틀린 쪽에 줄", "id": "board: 그 카드에 ✕"}, "check": {"_": "myth: 맞는 쪽 ✓", "id": "board: 그 카드에 ✓"},
            "sentence": {"_": "fill: 빈칸 있는 문장"}, "options": {"_": "fill: 후보들(그럴듯할수록 막대가 김)"},
            "pick": {"index": "fill: 빈칸에 채울 후보 번호"},
            "split": {"_": "split: 문장에서 조각들이 떨어져 나옴"}, "build": {"_": "split: 조각이 하나씩 이어 붙음(답을 쓸 때)"},
            "count": {"_": "split: 조각 개수 표시(비교면 위 줄 개수 강조)"}, "alt": {"_": "split: 비교 문장(아래 줄)을 쪼갬"}, "highlight": {"index": "split: 조각 하나 강조", "id": "board: 카드 하나 강조"},
            "map": {"_": "map: 빈 지도(좌표 격자) 등장. 쓰지 않으면 지도가 처음부터 보인다"},
            "place": {"index": "map: 글 하나가 자기 좌표에 꽂힘"}, "places": {"_": "map: 모든 글이 차례로 꽂힘"},
            "near": {"index": "map: query 이후, 질문에서 그 글까지 실선, 가까운 글 강조"},
            "far": {"index": "map: query 이후, 질문에서 그 글까지 점선, 먼 글은 흐려짐"},
            "cluster": {"indices": "map: 뜻이 비슷한 글 번호들(2개 이상)을 감싸는 동네가 번짐"},
            "show": {"index": "chat: 몇 번째 말풍선", "id": "board: 카드 하나 등장(묶음 안 카드면 묶음 상자도 함께)"},
            "show_all": {"_": "board: 카드 전부 차례로 등장"}, "group": {"index": "board: 묶음 상자 등장"},
            "link": {"index": "board: links의 몇 번째 화살표가 뻗음(두 카드를 먼저 보여 준 뒤)"},
            "level": {"index": "meter: levels의 수치 번호(0부터)"},
            "compare_row": {"index": "compare: 양쪽에서 함께 강조할 기준 번호(0부터)"},
            "place_item": {"index": "surface: 상판에 놓을 자료 번호(0부터)"},
            "show_units": {"_": "surface: 놓인 자료 아래에 단위를 도식으로 표시(숫자 없음)"},
            "reveal_node": {"index": "tree: 부모가 보이는 자식 번호(1부터), 연결선과 함께 펼침"},
            "reveal_layer": {"index": "layers: 위에서부터 세는 층 번호(0부터)"},
            "send_request": {"_": "exchange: 요청 카드가 왼쪽에서 오른쪽으로 이동"},
            "return_result": {"_": "exchange: 요청 뒤에 결과 카드가 오른쪽에서 왼쪽으로 이동"},
            "show_candidates": {"_": "select: 후보 카드들을 한 장씩 펼침"},
            "move_choice": {"index": "select: 0부터 고를 후보 번호. 먼저 후보를 펼치고, spotlight에서는 제자리 강조"},
            "separate": {"_": "parts: 한 덩어리를 서로 떨어진 조각으로 분리"},
            "rejoin": {"_": "parts: 분리된 조각이 이동해 다시 한 덩어리가 됨"},
            "visit": {"index": "trace: 읽거나 처리한 구간 번호(0부터)"},
            "skip": {"index": "trace: 건너뛴 구간 번호(0부터)"},
            "frame_all": {"_": "trace document continuous: 글 전체의 범위 테두리를 강조"},
            "scan_all": {"_": "trace document continuous: 한 문서 전체를 위에서 아래로 훑음"},
            "outcome": {"index": "trace document: 문서 아래에서 증가하는 지표 번호(0부터)"},
            "choose_path": {"index": "branch: 선택 경로 0 또는 1"},
            "insert": {"id": "들어오는 카드 ID", "slot": "region에서만 0부터 세는 빈 슬롯 번호"},
            "remove": {"id": "빠지는 카드 ID"},
            "replace": {"id": "화면에서 빠질 카드 ID", "with": "같은 자리에 들어올 숨겨진 카드 ID"},
            "transfer": {"id": "이동해 사라질 출발 카드 ID", "to": "도착 후 반응하는 카드 ID (board)"},
            "keyword": {"text": "모든 무대: 핵심어(한글 폭 기준 14자 이내)를 무대 가운데 크게 띄웠다가 무대 위쪽 작은 칩으로 남긴다. "
                                "개념 이름처럼 꼭 기억할 말을 처음 말하는 순간에만, 영상에서 1~2번"},
        },
    },
    "TitleCard": {
        "use": "도입 제목, 핵심 정리처럼 그림보다 글이 중심인 장면. 위에 큰 아이콘 하나를 둘 수 있다",
        "params": {
            "title": "str, 필수, 12자 이내",
            "subtitle": "str, 선택, 20자 이내",
            "bullets": "list[str], 선택, 최대 4개, 각 12자 이내",
            "icon": "str, 선택, 아이콘 이름",
        },
        "actions": {
            "show_bullet": {"index": "int, bullets의 0부터 시작하는 번호. 순서대로 하나씩"},
        },
    },
    "FlowDiagram": {
        "use": "무엇이 어디로 가는지 보여주는 흐름. RAG(질문→검색→자료→답), 도구 호출, 에이전트 반복 고리 등",
        "params": {
            "title": "str, 12자 이내",
            "nodes": "list[{id: 영문 소문자 짧은 이름, icon: 아이콘 이름, label: 6자 이내}], 2~5개, 위에서 아래 순서",
            "edges": "list[[from_id, to_id]], 선택. 생략하면 nodes 순서대로 잇는다. 아래에서 위로 되돌아가는 고리도 가능",
        },
        "actions": {
            "show_node": {"id": "str, 노드를 나타낸다. 양 끝이 나타난 화살표는 자동으로 나타난다"},
            "highlight": {"id": "str, 이미 나타난 노드를 강조"},
            "send": {"from": "str", "to": "str", "icon": "str, 선택, 화살표를 따라 움직일 아이콘(기본 document)"},
        },
    },
    "IconStage": {
        "use": "아이콘 배우들이 한 무대에서 움직이며 과정이나 대비를 보여준다. 무엇이 아닌지(cross)와 무엇인지(check), "
               "어디서 어디로 가는지(send), 무엇이 무엇으로 바뀌는지(swap). 좌우 2분할 비교보다 이쪽을 우선한다",
        "params": {
            "title": "str, 12자 이내",
            "layout": "구도. 좌표는 고르지 않는다. 배우 순서대로 자리와 크기가 정해진다. "
                      "focus(주인공 1 크게 + 아래 조연 0~2, 1~3명) | "
                      "hub(가운데 주인공 + 주변 조연, 점선 연결, 2~5명. 중심과 주변 관계) | "
                      "pipeline(위→아래 단계, 화살표 자동, 2~4명) | "
                      "before_after(위 '전' → 아래 '후', 화살표 자동, 정확히 2명)",
            "actors": "list[{id: 영문 소문자, icon: 아이콘 이름, label: 6자 이내}], 순서가 곧 자리. "
                      "focus·hub에서는 첫 배우가 주인공(가장 크게, 뒤에 빛)",
        },
        "actions": {
            "appear": {"id": "str, 배우를 등장시킨다. 다른 동작보다 먼저"},
            "send": {"from": "str", "to": "str", "icon": "str, 선택, 날아갈 작은 아이콘(기본 document)"},
            "swap": {"id": "str", "icon": "바꿀 아이콘", "label": "선택, 6자 이내"},
            "cross": {"id": "str, X 표시하고 흐리게 (이게 아니에요)"},
            "check": {"id": "str, 체크 표시 (이게 맞아요)"},
            "highlight": {"id": "str"},
            "focus": {"id": "str, 지금 말하는 배우만 선명하게, 나머지는 흐리게. all이면 모두 다시 선명하게"},
        },
    },
    "Compare": {
        "use": "두 가지를 표처럼 나란히 놓고 항목별로 비교할 때만. 영상에서 최대 1번. 과정이나 대비는 IconStage를 쓴다",
        "params": {
            "title": "str, 12자 이내",
            "left": "{icon: 아이콘 이름, label: 6자 이내}",
            "right": "{icon: 아이콘 이름, label: 6자 이내}",
        },
        "actions": {
            "show_item": {"side": "left|right", "text": "str, 8자 이내. 한쪽에 최대 4개"},
            "mark": {"side": "left|right", "kind": "check|wrong, 그쪽 마지막 항목 옆에 표시"},
        },
    },
    "TokenSplit": {
        "use": "문장이 토큰 블록으로 쪼개지는 장면. 토큰 개념, 요금이나 분량이 토큰 수로 정해지는 이야기",
        "params": {
            "title": "str, 12자 이내",
            "sentence": "str, 14자 이내",
            "tokens": "list[str], 2~10개. 이어 붙이면(띄어쓰기 무시) sentence와 같아야 한다",
        },
        "actions": {
            "split": {},
            "highlight": {"index": "int, split 이후에만, 0부터"},
            "count": {},
        },
    },
    "MeaningMap": {
        "use": "뜻이 비슷한 말끼리 가까이 모인 지도. 임베딩, 의미 검색, RAG의 검색 단계",
        "params": {
            "title": "str, 12자 이내",
            "points": "list[{label: 5자 이내, x: -1~1, y: -1~1}], 3~8개. 뜻이 비슷하면 가깝게 둔다",
        },
        "actions": {
            "show_point": {"label": "str"},
            "show_all": {},
            "add_query": {"label": "str, 5자 이내", "x": "-1~1", "y": "-1~1"},
            "nearest": {"k": "int, add_query 이후에만, 가장 가까운 k개를 잇는다"},
        },
    },
    "ChatBubbles": {
        "use": "사용자와 AI가 말풍선으로 주고받는 장면. 훅 질문, 환각 예시, 프롬프트 전후 비교",
        "params": {
            "title": "str, 선택, 12자 이내",
            "user_icon": "str, 선택, 기본 person",
            "ai_icon": "str, 선택, 기본 robot",
        },
        "actions": {
            "user": {"text": "str, 30자 이내"},
            "ai": {"text": "str, 30자 이내"},
        },
    },
    "StackViz": {
        "use": "스택(LIFO) 상태 변화: push, pop, peek",
        "params": {
            "items": "list[str], 장면 시작 시 바닥부터 쌓인 값. 최대 6개, 각 3자 이내",
            "label": "str, 화면 위 제목, 10자 이내",
        },
        "actions": {"push": {"value": "str, 3자 이내"}, "pop": {}, "peek": {}},
    },
}


CHAPTER_KINDS = {
    "chat": {"show", "wrong", "right"},
    "blocked": {"show_from", "show_to", "block"},
    "steps": {"slots", "step", "all"},
    "search": {"query", "docs", "scan"},
    "attach": {"query", "piece", "attach", "send"},
    "answer": {"query", "answer", "source"},
    "myth": {"wrong", "cross", "right", "check"},
    "fill": {"sentence", "options", "pick"},
    "split": {"sentence", "split", "build", "count", "highlight", "alt"},
    "map": {"map", "place", "places", "query", "near", "far", "cluster"},
    "region": {"insert", "remove", "replace"},
    "meter": {"level"},
    "compare": {"compare_row"},
    "trace": {"visit", "skip", "frame_all", "scan_all", "outcome"},
    "surface": {"place_item", "show_units"},
    "tree": {"reveal_node"},
    "layers": {"reveal_layer"},
    "exchange": {"send_request", "return_result"},
    "select": {"show_candidates", "move_choice"},
    "parts": {"separate", "rejoin"},
    "branch": {"choose_path"},
    "board": {"show", "show_all", "group", "link", "highlight", "cross", "check", "insert", "remove", "replace", "transfer"},
}
CHAPTER_MODES = {
    "steps": ("rows", "flow", "acronym"),
    "myth": ("text", "icons"),
    "board": ("cards", "nodes"),
    "meter": ("bar", "cells"),
    "compare": ("table", "spotlight"),
    "trace": ("cards", "document", "track"),
    "branch": ("fork", "gate"),
    "region": ("column", "tray"),
    "tree": ("branches", "outline"),
    "layers": ("stack", "nested"),
    "exchange": ("lanes", "vertical"),
    "select": ("move", "spotlight"),
    "parts": ("strip", "pages"),
}
# 전용 장 무대가 없는 관계를 그리는 범용 무대. 쓰일 때마다 기록해 다음에 만들 전용 무대를 정한다
FALLBACK_LAYOUT = "Chapter:board"

# ---------- 의미 관계 → 구도 ----------
# 연출은 "어떤 템플릿을 쓸까"가 아니라 "요소들이 어떤 관계인가"에서 출발한다.
# layouts: 지금 렌더러에서 쓸 수 있는 구도("템플릿" 또는 "IconStage:구도").
# planned: 이 관계에 가장 맞지만 아직 만들지 않은 구도(HTML 렌더러에서 추가 예정). 그전에는 layouts로 대체.
RELATIONS: dict[str, dict] = {
    "intro": {"desc": "소개·정의: 한 대상과 그 특징", "example": "RAG는 자료를 찾아 읽고 답하게 하는 방법",
              "layouts": ["IconStage:focus", "TitleCard", "Chapter:steps", "Chapter:region"]},
    "transfer": {"desc": "전달·작용: A가 B에게 무언가를 주거나 B를 다룬다", "example": "AI가 자료를 찾아 읽는다",
                 "layouts": ["IconStage:pipeline", "Chapter:blocked", "Chapter:search", "Chapter:attach", "Chapter:answer", "Chapter:exchange", "Chapter:board"]},
    "sequence": {"desc": "흐름·순서: 세 단계 이상이 차례로 이어진다", "example": "나눠 넣고 → 꺼내 건네고 → 답한다",
                 "layouts": ["FlowDiagram", "IconStage:pipeline", "Chapter:steps", "Chapter:split", "Chapter:trace"]},
    "change": {"desc": "변화: 같은 대상이 전에서 후로 바뀐다", "example": "닫힌 책이 펼친 책이 된다",
               "layouts": ["IconStage:before_after", "Chapter:board", "Chapter:region", "Chapter:trace", "Chapter:meter"]},
    "correction": {"desc": "정정: A가 아니라 B다 (오해 바로잡기)", "example": "외우는 게 아니라 찾아 읽는다",
                   "layouts": ["IconStage:before_after", "Chapter:myth"], "planned": "contrast"},
    "compare": {"desc": "비교: 두 대상을 같은 기준 여러 개로 나란히 견준다", "example": "오픈북은 내가, RAG는 검색기가 찾는다",
                "layouts": ["Compare", "Chapter:board", "Chapter:compare"]},
    "composition": {"desc": "중심과 구성: 하나의 중심이 여러 요소를 거느리거나 쓴다", "example": "에이전트가 검색·계산·메일 도구를 쓴다",
                    "layouts": ["IconStage:hub", "Chapter:board", "Chapter:surface", "Chapter:layers"]},
    "hierarchy": {"desc": "계층: 루트에서 상위 항목과 그 아래 자식 항목이 이어진다",
                  "example": "폴더 안에 하위 폴더가 있고 그 아래에 문서가 있다", "layouts": ["Chapter:tree"]},
    "cycle": {"desc": "반복: 단계들이 고리처럼 다시 처음으로 돌아간다", "example": "생각 → 행동 → 확인 → 다시 생각",
              "layouts": ["FlowDiagram", "Chapter:board"], "planned": "cycle"},
    "containment": {"desc": "포함: A 안에 B들이 들어간다, 담을 수 있는 양이 정해져 있다", "example": "컨텍스트 창 안에 토큰이 들어간다",
                    "layouts": ["IconStage:focus", "Chapter:board", "Chapter:region", "Chapter:surface"]},
    "quantity": {"desc": "양·한계: 많고 적음, 줄어듦, 0이 되지 않음", "example": "실수가 줄지만 사라지진 않는다",
                 "layouts": ["IconStage:focus", "Chapter:split", "Chapter:region", "Chapter:meter"]},
    "decomposition": {"desc": "분해: 하나가 작은 조각들로 쪼개진다", "example": "문장이 토큰으로 쪼개진다",
                      "layouts": ["TokenSplit", "Chapter:steps", "Chapter:split", "Chapter:parts"]},
    "selection": {"desc": "고르기: 여러 후보 중 가장 그럴듯한 하나를 고른다", "example": "AI가 빈칸에 가장 그럴듯한 다음 말을 고른다",
                  "layouts": ["Chapter:fill", "Chapter:branch", "Chapter:select"]},
    "conditional": {"desc": "조건 분기: 같은 입력이 조건에 따라 다른 경로로 간다",
                    "example": "결과가 있으면 사용하고 없으면 다시 조회한다", "layouts": ["Chapter:branch"]},
    "coverage": {"desc": "읽기·처리 범위: 전체 순서에서 실제로 처리되거나 누락된 구간이 드러난다",
                 "example": "처음과 끝을 읽고 가운데를 건너뛴다", "layouts": ["Chapter:trace", "Chapter:region"]},
    "similarity": {"desc": "유사성: 뜻이 비슷할수록 가깝다", "example": "강아지와 고양이는 가깝고 자동차는 멀다",
                   "layouts": ["MeaningMap", "Chapter:map"]},
    "dialogue": {"desc": "예시 대화: 사람과 AI가 실제로 주고받는 말", "example": "휴가 규정을 물었더니 지어냈다",
                 "layouts": ["ChatBubbles", "Chapter:chat"]},
    "summary": {"desc": "이전 콘티 호환용. 새 마무리는 visual_intent.role을 closing으로 두고 실제 화면의 관계(조건 분기·비교·대화 등)를 선택한다", "example": "결국 찾은 근거로 답하는 것",
                "layouts": ["TitleCard", "Chapter:steps"]},
    "state": {"desc": "자료구조의 상태 변화 (스택 등)", "example": "A를 넣고 B를 넣고 B를 꺼낸다",
              "layouts": ["StackViz", "Chapter:board"]},
}


def layout_of(spec: SceneSpec) -> str:
    """명세가 실제로 쓰는 구도 이름. IconStage는 'IconStage:구도', Chapter는 'Chapter:무대종류'."""
    if spec.template == "Chapter":
        return f"Chapter:{(spec.params.get('stage') or {}).get('kind')}"
    if spec.template != "IconStage":
        return spec.template
    actors = spec.params.get("actors") or []
    lay = spec.params.get("layout") or ("free" if any("at" in a for a in actors) else
                                        "focus" if len(actors) == 1 else "hub")
    return f"IconStage:{lay}"


def relations_text(html: bool = False) -> str:
    rows = []
    for k, r in RELATIONS.items():
        # HTML 렌더러는 장(Chapter) 무대만 그린다. 장 무대가 없는 관계는 아직 쓸 수 없다고 알린다
        lays = [x for x in r["layouts"] if x.startswith("Chapter:") == html]
        rows.append(f"- {k}: {r['desc']} (예: {r['example']}) → "
                    + (", ".join(lays) if lays else "아직 장 무대 없음. 이 관계는 쓰지 말고 문장의 다른 관계로 보여준다"))
    return "\n".join(rows)


def _related(word: str, narration: str) -> bool:
    """라벨·요소 낱말이 내레이션에 나오는지 느슨하게 본다(한국어 활용 때문에 첫 음절로 비교).
    예: '답변' ↔ '답하죠', '자료 창고' ↔ '자료를'. 영문은 대소문자 무시 부분 일치."""
    for w in str(word).split():
        w = _norm(w)
        if not w:
            continue
        if re.fullmatch(r"[A-Za-z0-9]+", w):
            if w.lower() in narration.lower():
                return True
        elif any(_norm(n).startswith(w[0]) for n in narration.split()):
            return True
    return False


def _check_relation(spec: SceneSpec, narration: str, err) -> None:
    rel = spec.relation
    if rel is None:
        return
    r = RELATIONS.get(rel.type)
    if r is None:
        err(f"relation.type '{rel.type}'이 없습니다. {list(RELATIONS)} 중 하나")
        return
    lay = layout_of(spec)
    if lay not in r["layouts"]:
        err(f"relation '{rel.type}'({r['desc']})에는 {r['layouts']} 구도를 씁니다. 지금은 {lay}. "
            "관계를 다시 보거나 맞는 구도로 바꾸세요")
    if not rel.statement.strip():
        err("relation.statement(관계 한 문장)가 비어 있습니다")
    for e in rel.elements:
        if not _related(e, narration):
            err(f"relation.elements '{e}'는 내레이션에 없습니다. 내레이션의 낱말을 그대로 쓰세요")
    # 화면에 나오는 요소는 모두 내레이션에 나와야 한다(말하지 않는 대상은 보여주지 않는다)
    p = spec.params
    labels = []
    if spec.template == "IconStage":
        labels = [(a.get("id"), a.get("label", "")) for a in p.get("actors") or []]
    elif spec.template == "FlowDiagram":
        labels = [(n.get("id"), n.get("label", "")) for n in p.get("nodes") or []]
    elif spec.template == "Compare":
        labels = [(side, (p.get(side) or {}).get("label", "")) for side in ("left", "right")]
    elif spec.template == "Chapter":
        st = p.get("stage") or {}
        fields = {"blocked": ("from", "to"), "myth": ("wrong", "right")}.get(st.get("kind"), ())
        labels = [(key, value.get("label", "")) for key in fields
                  if isinstance(value := st.get(key), dict)]
    for i, lab in labels:
        if lab and not _related(lab, narration):
            err(f"'{i}'의 라벨 '{lab}'은 이 장면 내레이션에 나오지 않습니다. 말하지 않는 대상은 화면에서 빼거나, "
                "내레이션의 낱말로 라벨을 붙이세요")
    if rel.type == "cycle" and spec.template == "FlowDiagram":
        order = [n.get("id") for n in p.get("nodes") or []]
        back = [e for e in p.get("edges") or [] if len(e) == 2 and e[0] in order and e[1] in order
                and order.index(e[1]) < order.index(e[0])]
        if not back:
            err("cycle 관계는 처음으로 되돌아가는 edge가 있어야 합니다")


MAX_STACK = 7
STAGE_SLOTS = {"top-left", "top", "top-right", "left", "center", "right",
               "bottom-left", "bottom", "bottom-right"}
# 구도별 배우 수 (app/render/templates/stage.py의 LAYOUT_COUNTS와 같다)
STAGE_LAYOUTS = {"focus": (1, 3), "hub": (2, 5), "pipeline": (2, 4), "before_after": (2, 2),
                 "free": (1, 5)}


@lru_cache
def icon_names() -> dict[str, str]:
    return {d["name"]: d["desc"] for d in json.loads(ICON_INDEX.read_text(encoding="utf-8"))}


def catalog_text(html: bool = False) -> str:
    """연출 에이전트에게 주는 카탈로그. html=False(Manim 렌더러)면 HTML 전용 템플릿(Chapter)은 뺀다."""
    icons = ", ".join(f"{k}({v})" for k, v in icon_names().items())
    cat = {k: {kk: vv for kk, vv in v.items() if kk != "html_only"} for k, v in CATALOG.items()
           if html or not v.get("html_only")}
    return (f"의미 관계 → 쓸 수 있는 구도:\n{relations_text(html)}\n\n"
            f"템플릿:\n{json.dumps(cat, ensure_ascii=False, indent=2)}"
            f"\n\n아이콘 이름(이 목록에서만 고른다): {icons}")


def _norm(s: str) -> str:
    return re.sub(r"[\s.,!?·~\"'()]", "", s)


def _width(s: str) -> float:
    """한글 1, 영문·숫자 0.6 정도로 화면 폭을 대략 계산."""
    return sum(1.0 if ord(c) > 0x2E80 else 0.6 for c in str(s))


def _num(v) -> bool:
    return isinstance(v, (int, float)) and -1 <= v <= 1


# ---------- 템플릿별 파라미터 검사 ----------
def _chapter_label(value, limit: int) -> bool:
    return isinstance(value, str) and bool(value.strip()) and _width(value) <= limit


def _check_params(t: str, p: dict, err) -> None:
    def short(key, n, required=False, obj=p):
        v = obj.get(key)
        if v is None or v == "":
            if required:
                err(f"{key}가 필요합니다")
            return
        if _width(v) > n:
            err(f"{key} '{v}'가 너무 깁니다({n}자 이내)")

    def check_icon(name, where):
        if name not in icon_names():
            err(f"{where}의 아이콘 '{name}'은 없습니다. 아이콘 목록에서 고르세요")

    if "title" in CATALOG[t]["params"]:
        short("title", 12, required=t in ("TitleCard",))
    if t == "TitleCard":
        short("subtitle", 20)
        bullets = p.get("bullets") or []
        if len(bullets) > 4 or any(_width(b) > 12 for b in bullets):
            err("bullets는 최대 4개, 각 12자 이내")
        if p.get("icon"):
            check_icon(p["icon"], "icon")
    elif t == "FlowDiagram":
        nodes = p.get("nodes") or []
        if not 2 <= len(nodes) <= 5:
            err("nodes는 2~5개")
        ids = [n.get("id") for n in nodes]
        if len(set(ids)) != len(ids) or not all(ids):
            err("node id는 비어 있지 않고 서로 달라야 합니다")
        for n in nodes:
            check_icon(n.get("icon"), f"노드 {n.get('id')}")
            short("label", 6, obj=n)
        for e in p.get("edges") or []:
            if len(e) != 2 or e[0] not in ids or e[1] not in ids or e[0] == e[1]:
                err(f"edge {e}가 잘못됐습니다(존재하는 서로 다른 두 id)")
    elif t == "Compare":
        for side in ("left", "right"):
            s = p.get(side) or {}
            if not s:
                err(f"{side}가 필요합니다")
                continue
            check_icon(s.get("icon"), side)
            short("label", 6, required=True, obj=s)
    elif t == "TokenSplit":
        short("sentence", 14, required=True)
        toks = p.get("tokens") or []
        if not 2 <= len(toks) <= 10:
            err("tokens는 2~10개")
        if "".join(toks).replace(" ", "") != str(p.get("sentence", "")).replace(" ", ""):
            err("tokens를 이어 붙이면(띄어쓰기 무시) sentence와 같아야 합니다")
    elif t == "MeaningMap":
        pts = p.get("points") or []
        if not 3 <= len(pts) <= 8:
            err("points는 3~8개")
        labels = [q.get("label") for q in pts]
        if len(set(labels)) != len(labels):
            err("points의 label이 겹칩니다")
        for q in pts:
            short("label", 5, required=True, obj=q)
            if not (_num(q.get("x")) and _num(q.get("y"))):
                err(f"point '{q.get('label')}'의 x, y는 -1~1 숫자")
        for i, a in enumerate(pts):  # 너무 가까우면 글자가 겹친다
            for b in pts[i + 1:]:
                if _num(a.get("x")) and _num(b.get("x")) and _num(a.get("y")) and _num(b.get("y")):
                    if abs(a["x"] - b["x"]) < 0.35 and abs(a["y"] - b["y"]) < 0.2:
                        err(f"point '{a['label']}'와 '{b['label']}'가 너무 가까워 글자가 겹칩니다")
    elif t == "Chapter":
        if "headline" in p:
            err("장에는 제목(headline)을 두지 않습니다. 핵심어는 keyword 동작으로 강조하세요")
        if p.get("step") not in (None, 1, 2, 3):
            err("step은 1~3")
        st = p.get("stage") or {}
        kind = st.get("kind")
        modes = CHAPTER_MODES.get(kind)
        if modes and st.get("mode", modes[0]) not in modes:
            err(f"{kind}: mode는 {' 또는 '.join(modes)}")
        if kind not in CHAPTER_KINDS:
            err(f"stage.kind '{kind}'가 없습니다. {sorted(CHAPTER_KINDS)} 중 하나")
        elif kind == "chat":
            ms = st.get("messages") or []
            if not 1 <= len(ms) <= 3 or any(m.get("who") not in ("user", "ai") or not m.get("text")
                                              or _width(m["text"]) > 22 for m in ms):
                err("chat: messages 1~3개, who는 user|ai, text 22자 이내")
        elif kind in ("blocked", "myth"):
            for k in (("from", "to") if kind == "blocked" else ("wrong", "right")):
                o = st.get(k) or {}
                if kind == "blocked" or st.get("mode") == "icons":
                    check_icon(o.get("icon"), f"stage.{k}")
                if not o.get("label") or _width(o["label"]) > 8:
                    err(f"stage.{k}.label은 1~8자")
        elif kind == "steps":
            ss = st.get("steps") or []
            if not 2 <= len(ss) <= 3 or any(_width(x) > 6 for x in ss):
                err("steps: 단계 2~3개, 각 6자 이내")
            for k in ("source", "letters", "english"):
                if st.get(k) and len(st[k]) != len(ss):
                    err(f"steps: {k}는 steps와 개수가 같아야 합니다")
            if st.get("mode") == "acronym" and (not st.get("letters") or not st.get("source")):
                err("steps: acronym 모드는 letters와 source가 필요합니다")
            if st.get("mode") == "flow" and st.get("letters"):
                err("steps: 약어를 표시하려면 acronym 또는 rows 모드를 쓰세요")
            if st.get("english") and any(_width(x) > 11 for x in st["english"]):
                err("steps: english 각 11자 이내")
        elif kind in ("search", "attach", "answer"):
            if not st.get("query") or _width(st["query"]) > 14:
                err(f"{kind}: query 1~14자")
            if kind == "search" and not (3 <= int(st.get("docs", 6)) <= 6 and 0 <= int(st.get("hit", 0)) < int(st.get("docs", 6))):
                err("search: docs 3~6, hit은 0부터 docs-1")
            if kind in ("attach", "answer") and (not st.get("piece") or _width(st["piece"]) > 14):
                err(f"{kind}: piece 1~14자")
            if kind == "answer" and any(not st.get(k) or _width(st[k]) > 16 for k in ("answer", "source")):
                err("answer: answer, source 각 1~16자")
        elif kind == "split":
            for row in [st] + ([st["alt"]] if st.get("alt") else []):
                toks = row.get("tokens") or []
                if not 2 <= len(toks) <= 8 or any(not str(x).strip() or _width(x.strip()) > 5 for x in toks):
                    err("split: tokens 2~8개, 각 1~5자")
                if row.get("sentence") and (_width(row["sentence"]) > 14 or
                                            "".join(toks).replace(" ", "") != row["sentence"].replace(" ", "")):
                    err("split: sentence는 14자 이내, tokens를 이어 붙이면(띄어쓰기 무시) sentence와 같아야 합니다")
            if st.get("alt") and not st.get("sentence"):
                err("split: 비교(alt)를 쓰면 위 줄 sentence도 필요합니다")
        elif kind == "map":
            pts = st.get("points") or []
            q = st.get("query")
            if not 2 <= len(pts) <= 6:
                err("map: points 2~6개")
            if len({x.get("label") for x in pts}) != len(pts):
                err("map: points의 label이 겹칩니다")
            allp = [(x, 7) for x in pts] + ([(q, 8)] if q else [])
            for x, lim in allp:
                if not x.get("label") or _width(x["label"]) > lim:
                    err(f"map: label '{x.get('label')}'은 1~{lim}자")
                if not (_num(x.get("x")) and _num(x.get("y"))):
                    err(f"map: '{x.get('label')}'의 x, y는 -1~1 숫자")
            ok = [x for x, _ in allp if _num(x.get("x")) and _num(x.get("y"))]
            for i, u in enumerate(ok):  # 너무 가까우면 이름표가 겹친다
                for v in ok[i + 1:]:
                    if abs(u["x"] - v["x"]) < 0.55 and abs(u["y"] - v["y"]) < 0.3:
                        err(f"map: '{u.get('label')}'와 '{v.get('label')}'가 너무 가까워 이름표가 겹칩니다(x 0.55, y 0.3 이상 떨어뜨리기)")
        elif kind == "meter":
            maximum, levels = st.get("maximum"), st.get("levels")
            if not _chapter_label(st.get("label"), 12):
                err("meter: label은 1~12자")
            if st.get("unit") and not _chapter_label(st["unit"], 4):
                err("meter: unit은 4자 이내")
            if type(maximum) is not int or not 0 < maximum <= 9999:
                err("meter: maximum은 1~9999 정수")
            elif (not isinstance(levels, list) or not 1 <= len(levels) <= 5
                  or any(type(value) is not int or not 0 <= value <= maximum for value in levels)):
                err("meter: levels는 0~maximum 정수 1~5개")
            if st.get("mode") == "cells" and type(maximum) is int and maximum > 12:
                err("meter: cells의 maximum은 1~12")
        elif kind == "compare":
            rows = st.get("rows")
            if not all(_chapter_label(st.get(side), 8) for side in ("left", "right")):
                err("compare: left, right는 각각 1~8자")
            if (not isinstance(rows, list) or not 1 <= len(rows) <= 3
                    or any(not isinstance(row, dict) or not all(_chapter_label(row.get(k), 9)
                           for k in ("label", "left", "right")) for row in rows)):
                err("compare: rows는 label, left, right가 각각 1~9자인 행 1~3개")
        elif kind == "surface":
            items = st.get("items")
            if (not isinstance(items, list) or not 1 <= len(items) <= 4
                    or any(not isinstance(item, dict) or not _chapter_label(item.get("label"), 7)
                           or item.get("shape") not in ("message", "document", "card") for item in items)):
                err("surface: items 1~4개, label 1~7자 및 shape는 message, document, card 중 하나")
        elif kind == "tree":
            nodes = st.get("nodes")
            if not isinstance(nodes, list) or not 2 <= len(nodes) <= 6:
                err("tree: nodes는 2~6개")
                return
            depths = [0]
            for index, node in enumerate(nodes):
                if not isinstance(node, dict) or not _chapter_label(node.get("label"), 7):
                    err("tree: 각 node의 label은 1~7자")
                    return
                parent = node.get("parent")
                if index == 0:
                    if parent is not None:
                        err("tree: 루트에는 parent를 쓰지 않습니다")
                elif type(parent) is not int or not 0 <= parent < index:
                    err("tree: parent는 앞에 있는 노드의 번호여야 합니다")
                    return
                else:
                    depths.append(depths[parent] + 1)
            if max(depths) > 2:
                err("tree: 루트를 포함해 최대 3층")
        elif kind in {"layers", "select", "parts"}:
            field, width, extra = {"layers": ("layers", 10, None),
                                   "select": ("options", 7, ("destination", 8)),
                                   "parts": ("parts", 6, ("whole", 10))}[kind]
            values = st.get(field)
            if (not isinstance(values, list) or not 2 <= len(values) <= 4
                    or not all(_chapter_label(value, width) for value in values)):
                err(f"{kind}: {field}는 각 1~{width}자, 2~4개")
            optional_destination = kind == "select" and st.get("mode") == "spotlight" and "destination" not in st
            if extra and not optional_destination and not _chapter_label(st.get(extra[0]), extra[1]):
                err(f"{kind}: {extra[0]}는 1~{extra[1]}자")
        elif kind == "exchange":
            if not all(_chapter_label(st.get(key), 8) for key in ("sender", "receiver", "request", "result")):
                err("exchange: sender, receiver, request, result는 각각 1~8자")
        elif kind in {"trace", "branch"}:
            trace = kind == "trace"
            labels = st.get("parts" if trace else "paths")
            if (not isinstance(labels, list) or not 2 <= len(labels) <= (5 if trace else 2)
                    or any(not _chapter_label(label, 8 if trace else 12) for label in labels)):
                err("trace: parts는 1~8자 구간 2~5개" if trace else "branch: paths는 1~12자 경로 2개")
            if not trace and not _chapter_label(st.get("condition"), 14):
                err("branch: condition은 1~14자")
        elif kind == "region":
            items = st.get("items") or []
            ids = [item.get("id") for item in items]
            if type(st.get("capacity")) is not int or not 1 <= st["capacity"] <= 4:
                err("region: capacity는 1~4 사이의 슬롯 수")
            if not st.get("label") or _width(st["label"]) > 12:
                err("region: label은 1~12자")
            if (not 1 <= len(ids) <= 6 or not all(isinstance(i, str) and i for i in ids)
                    or len(set(ids)) != len(ids)):
                err("region: items 1~6개, id는 비어 있지 않고 서로 달라야 합니다")
            if any(not item.get("label") or _width(item["label"]) > 8 for item in items):
                err("region: 카드 label은 1~8자")
        elif kind == "board":
            items, groups, links = st.get("items") or [], st.get("groups") or [], st.get("links") or []
            ids = [x.get("id") for x in items]
            if st.get("layout", "row") not in ("row", "column", "grid", "ring"):
                err("board: layout은 row, column, grid, ring 중 하나")
            if not 1 <= len(items) <= 6 or len(set(ids)) != len(ids) or not all(ids):
                err("board: items 1~6개, id는 비어 있지 않고 서로 달라야 합니다")
            for x in items:
                if not x.get("label") or _width(x["label"]) > 8:
                    err(f"board: item '{x.get('id')}'의 label은 1~8자")
                if x.get("icon"):
                    check_icon(x["icon"], f"board item '{x.get('id')}'")
            if st.get("layout") == "ring" and (groups or not 3 <= len(items) <= 6):
                err("board: ring은 카드 3~6개, groups 없이")
            if len(groups) > 2:
                err("board: groups는 2개까지")
            grouped = [i for g in groups for i in g.get("ids") or []]
            if len(grouped) != len(set(grouped)) or not set(grouped) <= set(ids):
                err("board: groups의 ids는 items의 id이고, 카드 하나는 묶음 하나에만")
            for g in groups:
                if not g.get("label") or _width(g["label"]) > 8 or not g.get("ids"):
                    err("board: group은 label 1~8자와 ids 1개 이상")
            if len(links) > 6:
                err("board: links는 6개까지")
            for l in links:
                if l.get("from") not in ids or l.get("to") not in ids or l.get("from") == l.get("to"):
                    err(f"board: link {l.get('from')}→{l.get('to')}의 from, to는 서로 다른 item id")
                if l.get("label") and _width(l["label"]) > 6:
                    err("board: link label은 6자 이내")
        elif kind == "fill":
            if not st.get("sentence") or "___" not in st["sentence"] or _width(st["sentence"]) > 14:
                err("fill: sentence는 빈칸(___)이 있는 14자 이내 문장")
            ops = st.get("options") or []
            if not 2 <= len(ops) <= 4 or any(not o.get("text") or _width(o["text"]) > 6 for o in ops):
                err("fill: options 2~4개, text 각 6자 이내")
    elif t == "IconStage":
        actors = p.get("actors") or []
        if not 1 <= len(actors) <= 5:
            err("actors는 1~5명")
        ids = [a.get("id") for a in actors]
        if len(set(ids)) != len(ids) or not all(ids):
            err("actor id는 비어 있지 않고 서로 달라야 합니다")
        for a in actors:
            check_icon(a.get("icon"), f"배우 {a.get('id')}")
            short("label", 6, obj=a)
        layout = p.get("layout") or ("free" if any("at" in a for a in actors) else
                                     "focus" if len(actors) == 1 else "hub")
        if layout not in STAGE_LAYOUTS:
            err(f"layout '{layout}'가 없습니다. {sorted(k for k in STAGE_LAYOUTS if k != 'free')} 중 하나")
        else:
            lo, hi = STAGE_LAYOUTS[layout]
            if not lo <= len(actors) <= hi:
                err(f"layout {layout}은 배우 {lo}~{hi}명" if lo != hi else f"layout {layout}은 배우 정확히 {lo}명")
        if layout == "free":  # 예전 명세 호환: 배우마다 at 자리
            spots = [a.get("at") for a in actors]
            for a in actors:
                if a.get("at") not in STAGE_SLOTS:
                    err(f"배우 {a.get('id')}의 자리 '{a.get('at')}'가 없습니다. {sorted(STAGE_SLOTS)} 중 하나")
            if len(set(spots)) != len(spots):
                err("배우들의 처음 자리가 겹칩니다")
    elif t == "ChatBubbles":
        for k in ("user_icon", "ai_icon"):
            if p.get(k):
                check_icon(p[k], k)
    elif t == "StackViz":
        items = p.get("items") or []
        if len(items) > 6 or any(_width(v) > 3 for v in items):
            err("items는 최대 6개, 각 3자 이내")
        short("label", 10)


# ---------- 비트(동작) 검사: 상태를 따라가며 ----------
def _check_card_motion(kind: str, st: dict, action: str, args: dict, state: dict, err) -> None:
    ids = {item.get("id") for item in st.get("items") or []}
    shown = state.setdefault("shown", set())
    slots = state.setdefault("slots", {})
    item = args.get("id")
    if not isinstance(item, str) or item not in ids:
        err(f"{kind}: {action}의 id '{item}'가 items에 없습니다")
        return
    if action == "insert":
        if item in shown:
            err(f"{kind}: '{item}' 카드가 이미 화면에 있습니다")
            return
        if kind == "region":
            slot = args.get("slot")
            capacity = st.get("capacity")
            if type(slot) is not int or type(capacity) is not int or not 0 <= slot < capacity:
                err("region: insert의 slot은 capacity보다 작은 0부터의 번호")
                return
            if slot in slots.values():
                err(f"region: 이미 찬 슬롯 {slot}에는 replace를 사용하세요")
                return
            slots[item] = slot
        shown.add(item)
        return
    if item not in shown:
        err(f"{kind}: 화면에 없는 카드 '{item}'를 {action}할 수 없습니다")
        return
    if action in {"replace", "transfer"}:
        other = args.get("with" if action == "replace" else "to")
        if (not isinstance(other, str) or other not in ids or other == item
                or (other in shown) == (action == "replace")):
            err(f"{kind}: {action}의 대상은 {'숨겨진 카드' if action == 'replace' else '보이는 다른 카드'}여야 합니다")
            return
        if action == "replace":
            shown.add(other)
            if kind == "region":
                slots[other] = slots[item]
    shown.remove(item)
    slots.pop(item, None)


def _check_reusable_stage(kind: str, stage: dict, action: str, args: dict, state: dict, err) -> None:
    shown = state.setdefault("revealed", {0} if kind == "tree" else set())
    field = {"reveal_node": "nodes", "reveal_layer": "layers", "move_choice": "options"}.get(action)
    if field:
        values, index = stage.get(field), args.get("index")
        if not isinstance(values, list) or type(index) is not int or not 0 <= index < len(values):
            err(f"{kind}: {action}의 index가 {field} 범위를 벗어났습니다")
            return
        if action == "reveal_node" and index != 0:
            node = values[index]
            parent = node.get("parent") if isinstance(node, dict) else None
            if type(parent) is not int or parent not in shown:
                err("tree: 자식 노드의 부모를 먼저 보여 주세요")
                return
        if index in shown:
            err(f"{kind}: 이미 표시한 번호 {index}입니다")
            return
        shown.add(index)
    prerequisite = {"return_result": "send_request", "move_choice": "show_candidates", "rejoin": "separate"}.get(action)
    done = state.setdefault("stage_actions", set())
    if prerequisite and prerequisite not in done:
        err(f"{kind}: {action} 전에 {prerequisite}을 먼저 쓰세요")
    elif action in done and not action.startswith("reveal_"):
        err(f"{kind}: {action}은 한 번만 쓰세요")
    else:
        done.add(action)


def _check_beat(t: str, p: dict, b, state: dict, err, *, storyboard: bool = False) -> None:
    a = b.action
    args = b.args
    if a == "caption":
        err("caption 동작은 없앴습니다(자막과 겹칩니다). 핵심 단어는 highlight나 focus로 짚으세요")
    if t == "Chapter":
        kind = (p.get("stage") or {}).get("kind")
        if a == "motion":
            return
        if a == "keyword":
            if not args.get("text") or _width(args["text"]) > 14:
                err("keyword: text는 한글 폭 기준 1~14자")
            return
        if kind in CHAPTER_KINDS and a not in CHAPTER_KINDS[kind]:
            err(f"stage.kind {kind}에서 쓸 수 있는 동작은 {sorted(CHAPTER_KINDS[kind])}입니다 ('{a}' 불가)")
        n = len((p.get("stage") or {}).get({"chat": "messages", "fill": "options", "split": "tokens",
                                             "map": "points"}.get(kind, "steps")) or [])
        if a in ("show", "wrong", "right", "step", "pick", "highlight", "place", "near", "far") \
                and kind in ("chat", "steps", "fill", "split", "map") \
                and not (isinstance(args.get("index"), int) and 0 <= args["index"] < n):
            err(f"{a}: index는 0~{n - 1}")
        if kind == "surface":
            placed = state.setdefault("surface_placed", set())
            if a == "place_item":
                items = (p.get("stage") or {}).get("items")
                index = args.get("index")
                if type(index) is not int or not isinstance(items, list) or not 0 <= index < len(items):
                    err("surface: place_item의 index가 items 범위를 벗어났습니다")
                elif index in placed:
                    err("surface: 같은 자료를 두 번 놓을 수 없습니다")
                else:
                    placed.add(index)
            elif a == "show_units" and not placed:
                err("surface: show_units 전에 자료를 하나 이상 놓으세요")
            return
        if kind in {"tree", "layers", "exchange", "select", "parts"}:
            if a in CHAPTER_KINDS[kind]:
                _check_reusable_stage(kind, p["stage"], a, args, state, err)
            return
        if kind == "trace" and a == "outcome":
            stage = p["stage"]
            outcomes = stage.get("outcomes")
            index = args.get("index")
            if (stage.get("mode") != "document" or not isinstance(outcomes, list)
                    or not 1 <= len(outcomes) <= 2 or not all(_chapter_label(label, 8) for label in outcomes)
                    or type(index) is not int or not 0 <= index < len(outcomes)):
                err("trace: outcome은 document 모드에서 유효한 지표 번호를 지정해야 합니다")
            return
        if kind == "trace" and a in {"frame_all", "scan_all"}:
            stage = p["stage"]
            if stage.get("mode") != "document" or stage.get("continuous") is not True:
                err(f"trace: {a}는 연속 문서 모드에서만 사용할 수 있습니다")
            return
        indexed = {"meter": "levels", "compare": "rows", "trace": "parts", "branch": "paths"}
        if kind in indexed and a in CHAPTER_KINDS[kind]:
            stage = p["stage"]
            values = stage.get(indexed[kind])
            index = args.get("index")
            if not isinstance(values, list) or type(index) is not int or not 0 <= index < len(values):
                err(f"{kind}: {a}의 index가 {indexed[kind]} 범위를 벗어났습니다")
            elif storyboard and kind in {"meter", "compare", "branch"}:
                current = values[index] if kind == "meter" else index
                if "displayed_state" in state and state["displayed_state"] == current:
                    err(f"{a}: '{b.at_word}'의 비트는 이미 표시 중인 상태입니다. 실제로 달라지는 순간만 남기세요")
                state["displayed_state"] = current
                if kind == "meter" and b.at_word:
                    maximum = str(stage.get("maximum"))
                    spoken = re.findall(r"(?<![\d.])\d+(?![\d.])", b.at_word.replace(",", ""))
                    if maximum in spoken and str(current) not in spoken:
                        err(f"level: '{b.at_word}'는 전체 용량을 말합니다. 사용량 {current}을 말하는 낱말에 맞추세요")
            return
        if kind in {"board", "region"} and a in {"insert", "remove", "replace", "transfer"}:
            _check_card_motion(kind, p.get("stage") or {}, a, args, state, err)
            return
        if kind == "board":
            st = p.get("stage") or {}
            ids = {x.get("id") for x in st.get("items") or []}
            shown = state.setdefault("shown", set())
            if a in ("show", "highlight", "cross", "check"):
                if args.get("id") not in ids:
                    err(f"board: {a}의 id '{args.get('id')}'가 items에 없습니다")
                elif a == "show":
                    shown.add(args["id"])
                elif args["id"] not in shown:
                    err(f"board: {a} 전에 '{args['id']}' 카드를 show 하세요")
            if a == "show_all":
                shown.update(ids)
            if a == "group" and not (isinstance(args.get("index"), int) and 0 <= args["index"] < len(st.get("groups") or [])):
                err("board: group index가 groups 범위를 벗어났습니다")
            if a == "link":
                links = st.get("links") or []
                k = args.get("index")
                if not (isinstance(k, int) and 0 <= k < len(links)):
                    err("board: link index가 links 범위를 벗어났습니다")
                elif not {links[k].get("from"), links[k].get("to")} <= shown:
                    err(f"board: link {k} 전에 두 카드를 show 하세요")
        if kind == "map":
            st = p.get("stage") or {}
            if a == "query":
                if not st.get("query"):
                    err("map: query 동작을 쓰려면 stage.query가 있어야 합니다")
                state["query"] = True
            if a in ("near", "far") and not state.get("query"):
                err(f"map: {a}는 query 다음에만")
            if a == "cluster":
                idx = args.get("indices")
                if not (isinstance(idx, list) and len(idx) >= 2 and all(isinstance(i, int) and 0 <= i < n for i in idx)):
                    err(f"map: cluster의 indices는 0~{n - 1} 번호 2개 이상")
        return
    if t == "TitleCard" and a == "show_bullet":
        i, n = args.get("index"), len(p.get("bullets") or [])
        shown = state.setdefault("shown", set())
        if not isinstance(i, int) or not 0 <= i < n or i in shown:
            err(f"show_bullet index {i}가 잘못됐습니다(0~{n - 1}, 중복 불가)")
        shown.add(i)
    elif t == "FlowDiagram":
        ids = {n.get("id") for n in p.get("nodes") or []}
        shown = state.setdefault("shown", set())
        if a in ("show_node", "highlight"):
            if args.get("id") not in ids:
                err(f"{a}: 없는 노드 id '{args.get('id')}'")
            elif a == "highlight" and args["id"] not in shown:
                err(f"highlight: '{args['id']}'는 아직 show_node 하지 않았습니다")
            if a == "show_node":
                shown.add(args.get("id"))
        if a == "send":
            nodes = p.get("nodes") or []
            edges = p.get("edges") or [[x.get("id"), y.get("id")] for x, y in zip(nodes, nodes[1:])]
            if [args.get("from"), args.get("to")] not in [list(e) for e in edges]:
                err(f"send: {args.get('from')}→{args.get('to')} 화살표가 없습니다")
            elif not {args["from"], args["to"]} <= shown:
                err("send: 두 노드를 먼저 show_node 하세요")
            if args.get("icon") and args["icon"] not in icon_names():
                err(f"send: 아이콘 '{args['icon']}'은 없습니다")
    elif t == "Compare":
        if a in ("show_item", "mark") and args.get("side") not in ("left", "right"):
            err(f"{a}: side는 left 또는 right")
            return
        if a == "show_item":
            if _width(args.get("text", "")) > 8:
                err("show_item text는 8자 이내")
            cnt = state.setdefault(args["side"], 0) + 1
            state[args["side"]] = cnt
            if cnt > 4:
                err(f"{args['side']} 항목이 4개를 넘습니다")
        if a == "mark" and args.get("kind", "check") not in ("check", "wrong"):
            err("mark kind는 check 또는 wrong")
    elif t == "TokenSplit":
        if a == "split":
            if state.get("split"):
                err("split은 한 번만")
            state["split"] = True
        if a in ("highlight", "count") and not state.get("split"):
            err(f"{a}는 split 다음에만")
        if a == "highlight":
            i, n = args.get("index"), len(p.get("tokens") or [])
            if not isinstance(i, int) or not 0 <= i < n:
                err(f"highlight index {i}가 잘못됐습니다(0~{n - 1})")
    elif t == "MeaningMap":
        labels = {q.get("label") for q in p.get("points") or []}
        if a == "show_point" and args.get("label") not in labels:
            err(f"show_point: 없는 label '{args.get('label')}'")
        if a == "add_query":
            if _width(args.get("label", "")) > 5 or not (_num(args.get("x")) and _num(args.get("y"))):
                err("add_query: label 5자 이내, x·y는 -1~1")
            else:
                for q in p.get("points") or []:
                    if _num(q.get("x")) and _num(q.get("y")) and \
                            abs(q["x"] - args["x"]) < 0.35 and abs(q["y"] - args["y"]) < 0.2:
                        err(f"add_query 위치가 point '{q['label']}'와 너무 가까워 글자가 겹칩니다")
            state["query"] = True
        if a == "nearest":
            k = args.get("k", 2)
            if not state.get("query"):
                err("nearest는 add_query 다음에만")
            if not isinstance(k, int) or not 1 <= k <= len(labels):
                err(f"nearest k는 1~{len(labels)}")
    elif t == "IconStage":
        ids = {x.get("id") for x in p.get("actors") or []}
        shown = state.setdefault("shown", set())
        if "pos" not in state:
            state["pos"] = {x.get("id"): x.get("at") for x in p.get("actors") or []}
        targets = ([args.get("from"), args.get("to")] if a == "send" else [] if a == "caption"
                   or (a == "focus" and args.get("id") == "all") else [args.get("id")])
        for i in targets:
            if i not in ids:
                err(f"{a}: 없는 배우 id '{i}'")
            elif a != "appear" and i not in shown:
                err(f"{a}: '{i}'는 아직 appear 하지 않았습니다")
        if a == "appear":
            shown.add(args.get("id"))
        if a == "move" and (p.get("layout") or "free") != "free":
            err("move는 free 구도(예전 명세)에서만 쓸 수 있습니다")
        elif a == "move":
            to = args.get("to")
            if to not in STAGE_SLOTS:
                err(f"move: 자리 '{to}'가 없습니다")
            elif to in {v for k, v in state["pos"].items() if k != args.get("id")}:
                err(f"move: '{to}'에는 이미 다른 배우가 있습니다")
            else:
                state["pos"][args.get("id")] = to
        for k in ("icon",):
            if a in ("send", "swap") and args.get(k) and args[k] not in icon_names():
                err(f"{a}: 아이콘 '{args[k]}'은 없습니다")
        if a == "swap" and not args.get("icon"):
            err("swap: icon이 필요합니다")
        if a == "swap" and _width(args.get("label", "")) > 6:
            err("swap: label은 6자 이내")
    elif t == "ChatBubbles" and a in ("user", "ai"):
        if not args.get("text") or _width(args["text"]) > 30:
            err(f"{a} text는 1~30자")
    elif t == "StackViz":
        depth = state.setdefault("depth", len(p.get("items") or []))
        if a == "push":
            state["depth"] = depth + 1
            if depth + 1 > MAX_STACK:
                err(f"스택이 {MAX_STACK}개를 넘습니다")
            if _width(args.get("value", "")) > 3:
                err("push value는 3자 이내")
        if a in ("pop", "peek") and depth == 0:
            err(f"빈 스택에 {a}를 할 수 없습니다")
        if a == "pop":
            state["depth"] = max(0, depth - 1)


def effective_narration(shot, narration: str) -> str:
    """콘티의 문장 교체 제안을 반영한 내레이션(제안이 없으면 원문)."""
    if shot.rewrite and shot.rewrite.old in narration:
        return narration.replace(shot.rewrite.old, shot.rewrite.new, 1)
    return narration


def _place_map_groups(stage: dict) -> None:
    """관계로 지정한 두 무리를 고정 배치한다. 숫자 좌표가 있는 기존 지도는 그대로 쓴다."""
    points = stage.get("points")
    if not isinstance(points, list) or not 2 <= len(points) <= 6:
        return
    if not all(isinstance(p, dict) and p.get("group") in ("near", "far") for p in points):
        return
    for group, x in (("near", -0.30), ("far", 0.78)):
        members = [p for p in points if p["group"] == group]
        for i, point in enumerate(members):
            point.update(x=x, y=(i - (len(members) - 1) / 2) * 0.34)
    if isinstance(stage.get("query"), dict):
        stage["query"].update(x=-0.9, y=0.0)


def vary_step_layouts(shots: list[Shot], editable: set[int] | None = None) -> list[Shot]:
    """Alternate consecutive step designs while keeping their semantic content and beats."""
    result = []
    previous_mode = None
    for index, shot in enumerate(shots):
        if shot.layout != "Chapter:steps":
            previous_mode = None
            result.append(shot)
            continue
        stage = shot.params.get("stage", {})
        has_letters = bool(stage.get("letters"))
        can_spell = has_letters and bool(stage.get("source"))
        mode = stage.get("mode", "acronym" if can_spell else "rows")
        alternatives = ("acronym", "rows") if can_spell else ("rows",) if has_letters else ("rows", "flow")
        if editable is None or shot.scene_id in editable:
            following = shots[index + 1] if index + 1 < len(shots) else None
            next_mode = None
            if editable is not None and following and following.scene_id not in editable and following.layout == shot.layout:
                next_stage = following.params.get("stage", {})
                default = "acronym" if next_stage.get("letters") and next_stage.get("source") else "rows"
                next_mode = next_stage.get("mode", default)
            blocked = {previous_mode, next_mode}
            if mode in blocked:
                mode = next((option for option in alternatives if option not in blocked), mode)
            if mode != stage.get("mode", "rows"):
                shot = shot.model_copy(update={"params": {**shot.params, "stage": {**stage, "mode": mode}}})
        result.append(shot)
        previous_mode = shot.params.get("stage", {}).get("mode", "rows")
    return result


def shot_to_spec(shot, duration: float = 0.0) -> SceneSpec:
    """승인된 콘티 한 장을 템플릿 명세로 바꾼다. LLM 없이 그대로 옮긴다."""
    from app.schemas import Beat

    template, _, sub = shot.layout.partition(":")
    params = json.loads(json.dumps(shot.params))  # 깊은 복사
    if template == "IconStage" and sub:
        params["layout"] = sub
    if template == "Chapter":
        stage = params.setdefault("stage", {})
        stage["kind"] = sub
        if sub == "map":
            _place_map_groups(stage)
    beats = [Beat(at_word=b.at_word, action=b.action, args=b.args) for b in shot.build]
    return SceneSpec(scene_id=shot.scene_id, duration_sec=duration, template=template, params=params,
                     beats=beats, relation=shot.relation,
                     object_motions=shot.object_motions if template == "Chapter" else [])


def validate_shot(shot, narration: str, html: bool = False) -> list[str]:
    """콘티 한 장 검사: 관계 → 구도 짝, 화면 요소가 내레이션에 있는지, 그리고 명세로 바꿨을 때의 카탈로그 검사."""
    errs: list[str] = []
    sid = shot.scene_id

    def err(msg: str) -> None:
        errs.append(f"콘티 {sid}: {msg}")

    if shot.rewrite and shot.rewrite.old not in narration:
        err(f"rewrite.old '{shot.rewrite.old}'가 내레이션에 그대로 없습니다. 바꿀 부분을 그대로 복사하세요")
    narration = effective_narration(shot, narration)
    r = RELATIONS.get(shot.relation.type)
    if r is None:
        err(f"relation.type '{shot.relation.type}'이 없습니다. {list(RELATIONS)} 중 하나")
    else:
        allowed = [x for x in r["layouts"] if x.startswith("Chapter:") == html]
        if not allowed:
            err(f"relation '{shot.relation.type}'은 아직 쓸 수 있는 구도가 없습니다. 장면의 다른 관계를 고르세요")
        elif shot.layout not in allowed:
            err(f"relation '{shot.relation.type}'에는 {allowed} 구도를 씁니다. 지금은 {shot.layout}")
    template = shot.layout.partition(":")[0]
    if html and template != "Chapter":  # HTML 렌더러(render-html/chapters.py)는 장 템플릿만 그린다
        err(f"HTML 렌더러에서는 모든 장면을 Chapter 구도로 만듭니다. 지금은 {shot.layout}")
        return errs
    if template not in CATALOG or (CATALOG[template].get("html_only") and not html):
        err(f"구도 '{shot.layout}'의 템플릿을 쓸 수 없습니다")
        return errs
    for e in shot.on_screen:
        if not _related(e, narration):
            err(f"'{e}'는 이 장면 내레이션에 없습니다. 말하지 않는 대상은 화면에 넣지 않습니다")
    if shot.object_motions and not html:
        err("object_motions는 Chapter에서만 사용할 수 있습니다")
    for motion in shot.object_motions:
        if motion.beat_index is not None and motion.beat_index >= len(shot.build):
            err(f"'{motion.name}'의 beat_index는 실제 build 항목을 가리켜야 합니다")
        if motion.start == motion.end and motion.starts_visible and motion.end_scale == 1:
            err(f"'{motion.name}'의 이동, 크기 또는 등장 상태 중 하나는 바뀌어야 합니다")
    if len(shot.build) > 5:
        err("build는 5개까지")
    errs += [e.replace(f"장면 {sid} ", f"콘티 {sid} ")
             for e in validate_spec(shot_to_spec(shot), narration, storyboard=True)]
    return errs


def validate_spec(spec: SceneSpec, narration: str, *, storyboard: bool = False) -> list[str]:
    errs: list[str] = []
    sid = spec.scene_id
    entry = CATALOG.get(spec.template)
    if entry is None:
        return [f"장면 {sid}: 템플릿 '{spec.template}'은 없습니다. 사용 가능: {list(CATALOG)}"]

    def err(msg: str) -> None:
        errs.append(f"장면 {sid} ({spec.template}): {msg}")

    for key in spec.params:
        if key not in entry["params"]:
            err(f"없는 파라미터 '{key}'")
    try:
        _check_params(spec.template, spec.params, err)
    except (AttributeError, TypeError, KeyError) as e:
        err(f"파라미터 형식이 잘못됐습니다: {e!r}")

    _check_relation(spec, narration, err)

    stage = spec.params.get("stage")
    if spec.template == "Chapter" and isinstance(stage, dict) and stage.get("kind") == "meter":
        levels = stage.get("levels")
        if isinstance(levels, list):
            stated = set(re.findall(r"(?<![\d.])\d+(?![\d.])", narration.replace(",", "")))
            maximum = stage.get("maximum")
            required = {str(level) for level in levels if type(level) is int}
            if type(maximum) is int and not (maximum == 100 and stage.get("unit") == "%"):
                required.add(str(maximum))
            if missing := sorted(required - stated):
                err(f"meter: 이 장 내레이션에 근거가 없는 수치 {', '.join(missing)}. 숫자 없는 구도를 쓰세요")

    words = narration.split()
    cursor = 0
    state: dict = {}
    for b in spec.beats:
        if b.action not in entry["actions"]:
            err(f"없는 동작 '{b.action}'")
            continue
        if not b.at_word:
            err(f"'{b.action}' 비트에 at_word가 없습니다")
        else:
            target = _norm(b.at_word)
            # Two visual beats can intentionally start on the same spoken word.
            if target and cursor and target == _norm(words[cursor - 1]):
                idx = cursor - 1
            else:
                idx = next((i for i in range(cursor, len(words)) if target and target == _norm(words[i])), None)
            if idx is None:
                err(f"at_word '{b.at_word}'가 내레이션에 띄어쓰기 단위로 그대로 없거나 앞 비트보다 앞에 있습니다. "
                    f"내레이션 단어 중 하나를 그대로 복사하세요.")
            else:
                cursor = idx + 1
        try:
            _check_beat(spec.template, spec.params, b, state, err, storyboard=storyboard)
        except (AttributeError, TypeError, KeyError) as e:
            err(f"'{b.action}' 인자 형식이 잘못됐습니다: {e!r}")
    return errs
