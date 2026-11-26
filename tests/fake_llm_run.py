"""API 키 없이 LLM 경로 전체를 시험한다.

LLM._call만 가짜로 바꿔서 역할별로 정해 둔 JSON을 돌려준다. Director의 첫 응답은 일부러
틀리게 해서 '검증 실패 → 오류를 보여주고 재요청' 경로도 확인한다.
실행: uv run python -W ignore tests/fake_llm_run.py
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.adapters.llm import LLM  # noqa: E402
from app.agents import stub_data  # noqa: E402
from app.cli import TerminalApprover  # noqa: E402
from app.job import ROOT, load_config  # noqa: E402
from app.orchestrator import Pipeline  # noqa: E402

calls: list[str] = []
outliner_inputs: list[str] = []
fix_calls: list[list[int]] = []


def fake_call(self, job, role, model, messages, out_cls, use_schema):
    calls.append(role)
    job.add_cost(role, 0.0)
    if role == "researcher":  # 근거 부족을 적어 웹 보충 조사가 일어나게 한다
        return stub_data.STACK_RESEARCH.model_copy(update={"gaps": ["활용 사례는 참고자료 근거 부족"]}).model_dump_json()
    if role == "web_researcher":
        if calls.count("web_researcher") == 1:  # 허용되지 않은 도메인 → 검증 실패 후 재요청
            return json.dumps({"facts": [{"statement": "x", "kind": "example", "url": "https://blog.example.com/a"}]})
        return json.dumps({"facts": [{"statement": "웹 브라우저의 뒤로 가기는 스택으로 구현할 수 있다.",
                                      "kind": "example", "url": "https://ko.wikipedia.org/wiki/스택"}]},
                          ensure_ascii=False)
    if role == "outliner":
        outliner_inputs.append(messages[1]["content"])
        plan = stub_data.STACK_PLAN.model_dump()
        plan["is_simple"] = True  # 스택 예시는 5장이라 간단한 개념(4~6장)으로 검증받는다
        if calls.count("outliner") == 1:  # 첫 개요는 핵심 사실 F2를 빠뜨려 검증 재요청을 확인
            for s in plan["outline"]:
                s["fact_ids"] = [f for f in s["fact_ids"] if f != "F2"]
        return json.dumps(plan, ensure_ascii=False)
    if role == "scriptwriter" and "고칠 장 scene_id: [" in messages[1]["content"]:  # 길이 맞추기: 고른 장만 짧게
        ids = [int(x) for x in messages[1]["content"].split("고칠 장 scene_id: [")[1].split("]")[0].split(",")]
        import re
        orig = {s.scene_id: s.narration for s in stub_data.STACK_SCRIPT.scenes}
        want = {int(m.group(1)): int(m.group(3)) for m in re.finditer(r"- (\d+)번 \(지금 \d+자\) → (\d+)~(\d+)자", messages[1]["content"])}
        fix_calls.append(ids)
        return json.dumps({"scenes": [{"scene_id": i, "narration": orig[i][:want[i] - 3].rstrip(" ,") + "예요."} for i in ids]},
                          ensure_ascii=False)
    if role == "scriptwriter":
        return "```json\n" + stub_data.STACK_SCRIPT.model_dump_json() + "\n```"  # 코드블록도 처리되는지
    if role == "reviewer":
        if calls.count("reviewer") == 1:  # 첫 검토는 훅을 불합격시켜 작가 재작성 루프 확인
            return json.dumps({"hook": 2, "clarity": 4, "flow": 4, "outline_fit": 4, "summary": "훅이 약함",
                               "issues": [{"scene_id": 1, "aspect": "hook", "problem": "정의로 시작",
                                           "suggestion": "일상 장면으로 시작"}],
                               "hook_alternatives": ["뒤로 가기 버튼은 어떻게 직전 페이지를 기억할까요?"]},
                              ensure_ascii=False)
        return json.dumps({"hook": 4, "clarity": 5, "flow": 4, "outline_fit": 5, "summary": "좋음",
                           "fact_issues": [{"scene_id": 1, "sentence": "접시 비유", "grounding": "model_knowledge",
                                            "note": "비유"}]}, ensure_ascii=False)
    if role == "storyboarder":
        board = stub_data.stack_storyboard().model_dump()
        content = messages[1]["content"]
        wanted = [int(x) for x in content.split("콘티를 짤 장면 scene_id: [")[1].split("]")[0].split(",")]
        if calls.count("storyboarder") == 1:  # 첫 콘티는 관계와 맞지 않는 구도 → 검증 재요청
            board["shots"][1]["layout"] = "MeaningMap"
        board["shots"] = [s for s in board["shots"] if s["scene_id"] in wanted]
        return json.dumps(board, ensure_ascii=False)
    if role == "director":
        specs = [s.model_dump() for s in stub_data.stack_specs()]
        if calls.count("director") == 1:
            specs[1]["beats"][0]["at_word"] = "없는단어"  # 첫 응답은 일부러 틀림
        wanted = [int(x) for x in messages[1]["content"].split("만들 장면 scene_id: [")[1].split("]")[0].split(",")]
        return json.dumps({"scenes": [s for s in specs if s["scene_id"] in wanted]}, ensure_ascii=False)
    if role == "critic":
        n_images = sum(1 for c in messages[1]["content"] if c.get("type") == "image_url")
        assert n_images >= 1, "키프레임이 첨부되지 않았습니다"
        if calls.count("critic") == 2:  # 장면 2를 한 번 불합격시켜 수정 루프 확인
            return json.dumps({"scene_id": 2, "passed": False, "problems": ["상자 글자가 잘림"]},
                              ensure_ascii=False)
        return json.dumps({"scene_id": 0, "passed": True, "problems": []})
    raise AssertionError(role)


class FakeApprover(TerminalApprover):
    """개요를 한 번 수정 요청한 뒤 승인한다. 나머지는 자동 승인."""

    outline_reviews = 0

    def review_outline(self, plan, research):
        FakeApprover.outline_reviews += 1
        if FakeApprover.outline_reviews == 1:
            assert plan.analogy_is_new and not plan.analogy_approved
            return "revise", "훅을 더 일상적인 장면으로 바꿔 줘"
        return super().review_outline(plan, research)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    LLM._call = fake_call
    cfg = load_config()
    cfg["paths"]["db"] = "jobs/test.sqlite3"
    cfg["paths"]["memory"] = "jobs/test_memory.json"
    cfg.setdefault("research", {})["web"] = "auto"  # 운영 설정과 상관없이 웹 보충 경로도 시험한다
    cfg["video"]["renderer"] = "manim"  # 가짜 콘티(스택)가 Manim 템플릿 기준이다. HTML 경로는 예시 세트 렌더로 확인한다
    (ROOT / "jobs" / "test_memory.json").unlink(missing_ok=True)
    pipe = Pipeline(FakeApprover(auto=True), cfg)
    job_id = pipe.create(ROOT / "samples" / "stack_lecture.pdf", "스택")
    state = pipe.run(job_id)
    print("\n결과:", state.value)
    print("호출 순서:", calls)
    assert state.value == "DONE", state
    # 콘티가 있으면 명세는 코드로 바뀐다: Director 호출 없음
    assert calls.count("director") == 0, "콘티가 있는데 Director가 호출됐습니다"
    assert calls.count("critic") == 6
    # 콘티: 첫 응답 검증 실패로 재요청(2) + Critic 불합격 장면만 다시 짜기(1)
    assert fix_calls, "길이 맞추기(고른 장만 다시 쓰기) 경로가 일어나지 않았습니다"
    print("길이 맞추기 호출:", fix_calls)
    assert calls.count("storyboarder") == 3, "콘티 재요청/장면 수정 경로가 일어나지 않았습니다"
    assert calls.index("storyboarder") > calls.index("reviewer"), "콘티는 대본 확정 뒤에 와야 합니다"
    assert (ROOT / "jobs" / job_id / "storyboard.json").exists(), "콘티가 저장되지 않았습니다"
    # 편집장: 첫 검토 불합격 → 작가 재작성 → 재검토 통과
    # 대본 작가 호출 = 전체 쓰기 2번(첫 대본, 편집장 반려 후 재작성) + 길이 맞추기(고른 장만)
    assert calls.count("reviewer") == 2 and calls.count("scriptwriter") - len(fix_calls) == 2, "편집장 루프가 일어나지 않았습니다"
    assert "factchecker" not in calls, "팩트체크는 편집장 검토에 합쳐졌습니다"
    fc = json.loads(next((ROOT / "jobs").glob(f"{job_id}/factcheck.json")).read_text(encoding="utf-8"))
    assert fc["issues"] and fc["issues"][0]["grounding"] == "model_knowledge", "편집장의 사실 지적이 승인 화면에 안 넘어갔습니다"
    assert calls[:5] == ["researcher", "web_researcher", "web_researcher", "outliner", "outliner"], calls[:5]
    jd = ROOT / "jobs" / job_id
    research = json.loads((jd / "research.json").read_text(encoding="utf-8"))
    web = json.loads((jd / "web_sources.json").read_text(encoding="utf-8"))
    assert any(f["source"] == "web:https://ko.wikipedia.org/wiki/스택" for f in research["facts"]), "웹 사실이 안 합쳐짐"
    assert web and web[0]["url"].startswith("https://ko.wikipedia.org"), "웹 출처가 저장되지 않음"
    # 개요: 첫 응답 검증 실패로 재요청(2) + 사람 수정 요청으로 다시 작성(1)
    assert calls.count("outliner") == 3, "개요 재요청/사람 수정 경로가 일어나지 않았습니다"
    assert "사람의 수정 요청" in outliner_inputs[-1], "사람 피드백이 개요 작성자에게 전달되지 않았습니다"
    mem = json.loads((ROOT / "jobs" / "test_memory.json").read_text(encoding="utf-8"))
    assert mem["스택"]["analogy"] == "접시 쌓기", mem  # 완성된 영상의 비유가 기억됨
    print("OK")


if __name__ == "__main__":
    main()
