from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from unittest.mock import patch

from app.cli import TerminalApprover
from app.job import ROOT, Job, State, load_config
from app.orchestrator import Pipeline
from app.schemas import Plan, Research, Script, ScriptReview


class DirectWriterTest(unittest.TestCase):
    def test_direct_draft_resumes_without_outline(self):
        with TemporaryDirectory() as directory:
            cfg = load_config()
            cfg["paths"].update(db=directory + "/jobs.db", jobs_dir=directory)
            for role in cfg["agents"].values():
                role["mode"] = "stub"
            pipe = Pipeline(TerminalApprover(auto=True), cfg)
            source = Path(directory) / "source"
            job_id = pipe.create(source, "임베딩", direct=True)
            job = Job(job_id, "임베딩", source, Path(directory))
            fixture = json.loads((ROOT / "tests/eval/embedding.json").read_text())
            research = Research.model_validate(fixture["research"])
            job.save("research", research)
            job.save("pages", [])
            self.assertEqual(pipe.outline(job), State.SCRIPTED)
            plan, script = job.load("plan", Plan), job.load("script", Script)
            self.assertEqual(plan.num_scenes, len(script.scenes))
            self.assertTrue(all(sc.fact_ids for sc in plan.outline))
            prior = ScriptReview(hook=4, clarity=4, flow=4, outline_fit=4, summary="직전 검토 문장")
            job.save("review", prior)
            with patch("app.orchestrator.roles.direct_script", return_value=(plan, script)) as draft, \
                    patch("app.orchestrator.roles.reviewer") as reviewer, \
                    patch.object(pipe.approver, "escalate") as notice:
                self.assertEqual(pipe.write_script(job, "마지막 검토대로 수정해"), State.SCRIPTED)
            self.assertIn("직전 검토 문장", draft.call_args.args[4])
            self.assertIn("마지막 검토대로 수정해", draft.call_args.args[4])
            reviewer.assert_not_called()
            notice.assert_called_once()
            self.assertEqual(job.load("review", ScriptReview), prior)

    def test_map_group_layout_and_legacy_coordinates(self):
        from app.render.catalog import _place_map_groups
        from math import dist
        for count in range(2, 7):
            stage = {"query": {"label": "질문"}, "points": [
                {"group": "far" if i == 0 else "near"} for i in range(count)]}
            _place_map_groups(stage)
            q = stage["query"]
            distances = [dist((q["x"], q["y"]), (p["x"], p["y"])) for p in stage["points"]]
            self.assertGreater(distances[0], max(distances[1:]))
        legacy = {"points": [{"x": 0.1, "y": 0.2}, {"x": 0.4, "y": 0.9}]}
        expected = json.loads(json.dumps(legacy))
        _place_map_groups(legacy)
        self.assertEqual(legacy, expected)

    def test_oversize_direct_draft_is_retried(self):
        from app.adapters.llm import LLM
        from app.agents.roles import direct_script
        from app.schemas import DirectDraft, DirectScene
        from unittest.mock import patch

        cfg = load_config()
        research = Research.model_validate(json.loads((ROOT / "tests/eval/embedding.json").read_text())["research"])
        sizes = [72, 72, 72, 71, 71, 71]
        draft = DirectDraft(key_message="뜻을 숫자로 표현해요.", example="휴학", scenes=[
            DirectScene(scene_id=i, narration=str(i) * size, fact_ids=["F1"], visual_intent="질문")
            for i, size in enumerate(sizes, 1)])
        shortened = draft.model_copy(update={"scenes": [
            scene.model_copy(update={"narration": scene.narration[:62]}) for scene in draft.scenes
        ]})
        with patch.object(LLM, "_call", side_effect=[draft.model_dump_json(), shortened.model_dump_json()]) as api:
            _, script = direct_script(cfg, LLM(cfg), None, research)
        self.assertEqual(api.call_count, 2)
        self.assertEqual(script.total_chars, 372)
        self.assertTrue(all(scene.fact_ids == ["F1"] for scene in script.scenes))

    def test_numeric_count_range_is_spoken(self):
        from app.schemas import DirectScene
        scene = DirectScene(scene_id=1, narration="문서 3~5개를 골라요.", visual_intent="문서", fact_ids=["F1"])
        self.assertEqual(scene.narration, "문서 3개에서 5개를 골라요.")


class ScriptLengthTest(unittest.TestCase):
    def test_checks_whole_script_even_when_each_scene_fits(self):
        from app.agents.roles import narration_length_errors

        self.assertTrue(narration_length_errors(["가" * 48] * 10))
        self.assertFalse(narration_length_errors(["가" * 40] * 10))
        self.assertTrue(narration_length_errors(["가" * 71]))
        self.assertTrue(narration_length_errors(["가" * 55] * 5, target_chars=230))
