"""새 템플릿마다 예시 명세를 검증하고 미리보기 해상도로 렌더해 마지막 프레임을 PNG로 뽑는다.

실행: uv run python -W ignore tests/render_templates.py [출력 폴더]
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.render.catalog import validate_spec  # noqa: E402
from app.render.codegen import layout_issues, render  # noqa: E402
from app.schemas import Beat, SceneSpec  # noqa: E402

N = "질문이 오면 자료를 찾고 그 자료를 읽은 뒤 답을 하고 다시 확인합니다 그리고 끝"


def B(word, action, **args):
    return Beat(at_word=word, action=action, args=args)


SAMPLES = {
    "FlowDiagram": (SceneSpec(scene_id=1, duration_sec=6, template="FlowDiagram", params={
        "title": "RAG의 흐름",
        "nodes": [{"id": "q", "icon": "person", "label": "질문"},
                  {"id": "s", "icon": "search", "label": "검색"},
                  {"id": "d", "icon": "archive", "label": "자료"},
                  {"id": "a", "icon": "robot", "label": "답변"}],
        "edges": [["q", "s"], ["s", "d"], ["d", "a"], ["a", "q"]]},
        beats=[B("질문이", "show_node", id="q"), B("자료를", "show_node", id="s"), B("찾고", "show_node", id="d"),
               B("읽은", "send", **{"from": "s", "to": "d"}), B("답을", "show_node", id="a"),
               B("확인합니다", "highlight", id="a")]), N),
    "Compare": (SceneSpec(scene_id=2, duration_sec=5, template="Compare", params={
        "title": "RAG vs 파인튜닝",
        "left": {"icon": "archive", "label": "RAG"}, "right": {"icon": "school", "label": "파인튜닝"}},
        beats=[B("질문이", "show_item", side="left", text="찾아서 읽기"),
               B("자료를", "show_item", side="right", text="추가로 학습"),
               B("찾고", "show_item", side="left", text="최신 자료 OK"), B("자료를", "mark", side="left", kind="check"),
               B("읽은", "show_item", side="right", text="사실 암기 약함"), B("뒤", "mark", side="right", kind="wrong")]),
        "질문이 자료를 찾고 그 자료를 읽은 뒤"),
    "TokenSplit": (SceneSpec(scene_id=3, duration_sec=4, template="TokenSplit", params={
        "title": "토큰으로 쪼개기", "sentence": "안녕하세요 반가워요",
        "tokens": ["안녕", "하세요", " 반", "가워", "요"]},
        beats=[B("자료를", "split"), B("읽은", "highlight", index=1), B("답을", "count")]), N),
    "MeaningMap": (SceneSpec(scene_id=4, duration_sec=5, template="MeaningMap", params={
        "title": "뜻 지도", "points": [
            {"label": "강아지", "x": -0.6, "y": 0.6}, {"label": "고양이", "x": -0.25, "y": 0.75},
            {"label": "햄스터", "x": -0.55, "y": 0.25}, {"label": "자동차", "x": 0.6, "y": -0.5},
            {"label": "버스", "x": 0.75, "y": -0.15}, {"label": "기차", "x": 0.35, "y": -0.75}]},
        beats=[B("자료를", "show_all"), B("읽은", "add_query", label="반려견", x=-0.15, y=0.4),
               B("답을", "nearest", k=2)]), N),
    "ChatBubbles": (SceneSpec(scene_id=5, duration_sec=6, template="ChatBubbles", params={"title": "AI에게 물어보면"},
        beats=[B("질문이", "user", text="우리 회사 휴가 규정 알려줘"),
               B("찾고", "ai", text="죄송해요, 그 문서는 본 적이 없어요"),
               B("읽은", "user", text="그럼 이 규정집을 보고 답해줘"),
               B("답을", "ai", text="12페이지에 따르면 연차는 15일이에요"),
               B("확인합니다", "user", text="고마워!")]), N),
    "IconStage": (SceneSpec(scene_id=7, duration_sec=6, template="IconStage", params={
        "title": "외우지 않고 찾아 읽기", "layout": "hub",
        "actors": [{"id": "ai", "icon": "robot", "label": "AI"},
                   {"id": "mem", "icon": "brain", "label": "외운 기억"},
                   {"id": "docs", "icon": "archive", "label": "자료"}]},
        beats=[B("질문이", "appear", id="ai"), B("오면", "appear", id="mem"), B("자료를", "cross", id="mem"),
               B("찾고", "appear", id="docs"), B("읽은", "send", **{"from": "docs", "to": "ai"}),
               B("답을", "check", id="ai"), B("끝", "focus", id="ai")]), N),
    "IconStage_focus": (SceneSpec(scene_id=8, duration_sec=5, template="IconStage", params={
        "title": "임베딩이란?", "layout": "focus",
        "actors": [{"id": "map", "icon": "map", "label": "뜻 지도"},
                   {"id": "a", "icon": "person", "label": "사람"},
                   {"id": "b", "icon": "people", "label": "사람들"}]},
        beats=[B("질문이", "appear", id="map"), B("자료를", "appear", id="a"), B("찾고", "appear", id="b"),
               B("읽은", "focus", id="map"), B("답을", "highlight", id="map")]), N),
    "IconStage_before": (SceneSpec(scene_id=9, duration_sec=5, template="IconStage", params={
        "title": "닫힌 책에서 펼친 책으로", "layout": "before_after",
        "actors": [{"id": "x", "icon": "books", "label": "외워서 답"},
                   {"id": "y", "icon": "open_book", "label": "찾아서 답"}]},
        beats=[B("질문이", "appear", id="x"), B("자료를", "cross", id="x"), B("찾고", "appear", id="y"),
               B("답을", "check", id="y")]), N),
    "IconStage_pipeline": (SceneSpec(scene_id=10, duration_sec=5, template="IconStage", params={
        "title": "찾고 읽고 답하기", "layout": "pipeline",
        "actors": [{"id": "q", "icon": "question", "label": "질문"},
                   {"id": "s", "icon": "search", "label": "검색"},
                   {"id": "d", "icon": "document", "label": "자료"},
                   {"id": "a", "icon": "robot", "label": "답변"}]},
        beats=[B("질문이", "appear", id="q"), B("자료를", "appear", id="s"), B("찾고", "appear", id="d"),
               B("답을", "appear", id="a")]), N),
    "TitleCard": (SceneSpec(scene_id=6, duration_sec=3, template="TitleCard", params={
        "title": "RAG", "subtitle": "찾아서 읽고 답하는 AI", "icon": "archive"}), N),
}


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "jobs/template_check")
    (out / "scenes").mkdir(parents=True, exist_ok=True)
    failed = False
    for name, (spec, narration) in SAMPLES.items():
        errs = validate_spec(spec, narration)
        if errs:
            print(name, "검증 실패:", errs)
            failed = True
            continue
        # 단어 위치를 균등 시간으로 바꿔 at_sec를 채운다(실제 파이프라인은 TTS 단어 타이밍 사용)
        words = narration.split()
        step = (spec.duration_sec - 1.5) / max(1, len(words))
        cursor = 0
        for b in spec.beats:
            idx = words.index(b.at_word, cursor)
            cursor = idx + 1
            b.at_sec = round(idx * step, 2)
        mp4 = render(spec, out / "scenes", out / f"{name}.mp4", 540, 960, 15, "Pretendard")
        png = out / f"{name}.png"
        # 끝 0.3초는 퇴장(페이드아웃)이라 그 직전 프레임을 뽑는다
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.5", "-i", str(mp4), "-frames:v", "1", str(png)],
                       check=True)
        issues = layout_issues(spec, out / "scenes")
        print(name, "OK" if not issues else f"배치 문제 {issues}", png)
        failed = failed or bool(issues)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
