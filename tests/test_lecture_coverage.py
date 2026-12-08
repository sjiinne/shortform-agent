import tempfile
import unittest
from pathlib import Path

from app.agents import roles
from app.cli import TerminalApprover
from app.job import Job
from app.memory import AnalogyMemory
from app.schemas import FactReport, LectureItem, OutlineScene, Plan, Research, Script, SourcePage


class LectureCoverageTest(unittest.TestCase):
    items = [LectureItem(id=f"L{i}", statement=text, page=11, quote=text) for i, text in enumerate(
        ["도구 안내", "모델 선택", "프로그램 실행", "결과 반환"], 1)]

    def plan(self, mappings):
        return Plan(concept="도구 호출", key_message="도구 사용", scope="강의", num_scenes=4, is_simple=True,
                    outline=[OutlineScene(scene_id=i, purpose="설명", points=["내용"], lecture_item_ids=ids)
                             for i, ids in enumerate(mappings, 1)])

    def test_schema_step_missing_and_first_mention_out_of_order(self):
        missing = self.plan([[], ["L2"], ["L3"], ["L4"]])
        self.assertIn("L1 p.11 도구 안내", roles.lecture_mapping_errors(self.items, missing.outline)[0])
        wrong_order = self.plan([["L2"], ["L1"], ["L3", "L4"], []])
        self.assertTrue(any("순서" in e for e in roles.lecture_mapping_errors(self.items, wrong_order.outline)))
        valid = self.plan([["L1", "L2"], [], ["L3"], ["L4", "L1"]])
        self.assertFalse(roles.lecture_mapping_errors(self.items, valid.outline))

    def test_outliner_recovers_items_in_existing_call_using_lecture_excerpt(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            job = Job("job", "도구 호출", folder/"source.pdf", folder)
            job.save("research_passages", [SourcePage(page=11, markdown="도구 안내\n모델 선택\n프로그램 실행\n결과 반환")])
            memory = AnalogyMemory(folder/"analogy.json")
            memory.record("도구 호출", "도구 호출", "OLD_ANALOGY", None, job.id)
            expected = self.plan([["L1"], ["L2"], ["L3"], ["L4"]])
            expected.lecture_items = self.items

            class OutlineStub:
                calls = 0

                def structured(self, job, role, prompt, user, out_cls, validate):
                    self.calls += 1
                    assert role == "outliner"
                    assert "도구 안내" in user and "OLD_ANALOGY" not in user
                    assert not validate(expected)
                    hallucinated = expected.model_copy(update={"lecture_items": [
                        *expected.lecture_items[:3], expected.lecture_items[3].model_copy(update={"page": 99}),
                    ]})
                    assert any("p.99" in issue for issue in validate(hallucinated))
                    return expected

            llm = OutlineStub()
            research = Research(concept="도구 호출", core_idea="도구", summary="강의", facts=[])
            result = roles.outliner({"agents": {"outliner": {"mode": "llm"}}}, llm, job, research, memory)
            self.assertEqual(llm.calls, 1)
            self.assertEqual(result.source_pages, [11])
            self.assertEqual(result.lecture_items, self.items)

    def test_auto_approval_waits_for_lecture_omission(self):
        result = TerminalApprover(auto=True).review_script(
            Script(concept="도구 호출", scenes=[]), FactReport(missing_lecture_item_ids=["L1"]),
        )
        self.assertEqual(result[0], "wait")
