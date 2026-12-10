import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image, ImageDraw

from app.job import Job
from app.orchestrator import Pipeline
from app.render import hyper, illustration
from app.schemas import Relation, SceneSpec, Script, ScriptScene, Shot, Storyboard


class IllustrationTest(unittest.TestCase):
    def test_request_includes_style_and_scene_context(self):
        text = illustration.build_prompt(
            {"subject": "가게", "previous_end": "거리", "next_start": "질문 카드",
             "continuity": "빨간 핀은 HTML에서 합성"},
            (0, 0, 1080, 1920), "#F1E7D6", "#E2505A",
        )
        for expected in ("가게", "거리", "질문 카드", "빨간 핀", "1080", "9:16", "#E2505A", "말풍선"):
            self.assertIn(expected, text)

    def test_failed_call_consumes_slot_and_success_is_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = Job("job", "concept", Path("source"), Path(tmp))
            generate = Mock(side_effect=RuntimeError("timeout"))
            self.assertIsNone(illustration.generate_once(job, 1, 1, "model", "brief", b"ref", generate))
            self.assertIsNone(illustration.generate_once(job, 2, 1, "model", "brief", b"ref", generate))
            generate.assert_called_once()

            generate.side_effect = None
            png = BytesIO()
            Image.new("RGB", (720, 1280)).save(png, format="PNG")
            generate.return_value = png.getvalue()
            asset = illustration.generate_once(job, 2, 2, "model", "brief", b"ref", generate)
            self.assertEqual(asset, illustration.generate_once(job, 2, 2, "model", "brief", b"ref", generate))
            self.assertEqual(generate.call_count, 2)
            illustration.reject(job, {2})
            self.assertEqual(illustration.assets(job), {})

    def test_gallery_ids_are_bounded_and_unknown_ids_are_ignored(self):
        gallery = illustration.gallery()
        self.assertEqual(len(gallery), 24)
        selected = illustration.reference_paths(["01_weather", "../other", "01_weather", "10_laptop", "12_map"])
        self.assertEqual([p.stem for p in selected], ["01_weather", "10_laptop"])
        self.assertEqual(illustration.reference_paths([]), [illustration.STYLE_REFERENCE])

    def test_gallery_asset_reuse_has_no_generation_request_and_can_be_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = Job("job", "concept", Path("source"), Path(tmp))
            self.assertFalse(illustration.reuse(job, 1, "missing"))
            self.assertTrue(illustration.reuse(job, 1, "01_weather"))
            self.assertEqual(illustration.assets(job)[1].read_bytes(),
                             illustration.gallery()["01_weather"].read_bytes())
            self.assertEqual(job.total_cost(), 0)
            self.assertFalse(list((job.dir / "illustrations").glob("*.request.json")))
            illustration.reject(job, {1})
            illustration.reuse(job, 1, "01_weather")
            self.assertEqual(illustration.assets(job), {})

    def test_first_hook_generates_even_when_old_storyboard_omits_illustration(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = Job("job", "날씨", Path("source"), Path(tmp))
            job.save("script", Script(concept="날씨", scenes=[
                ScriptScene(scene_id=4, narration="지금 비가 올까요?", visual_intent="날씨"),
            ]))
            job.save("storyboard", Storyboard(concept="날씨", shots=[
                Shot(scene_id=4, relation=Relation(type="dialogue", statement="날씨 질문"),
                     layout="Chapter:chat", focus="창밖을 보는 사람"),
            ]))
            spec = SceneSpec(scene_id=4, duration_sec=5, template="Chapter",
                             params={"stage": {"kind": "chat"}})
            pipe = Pipeline.__new__(Pipeline)
            pipe.cfg = {"illustration": {"model": "model", "max_per_video": 1},
                        "agents": {"storyboarder": {"mode": "llm"}}, "budget": {"per_video_usd": .55}}
            pipe.llm = Mock()
            job.save("specs", [spec])
            pipe._html_build = Mock(return_value=(job.dir, [spec], {}))
            with patch.object(hyper, "reference_frame", side_effect=OSError) as reference_frame, patch.object(
                    illustration, "generate_once") as call:
                pipe._prepare_illustrations(job)
            self.assertEqual(call.call_count, 1)
            self.assertEqual(call.call_args.args[1], 4)
            self.assertIn("창밖을 보는 사람", call.call_args.args[4])

            self.assertIn("구도", call.call_args.args[4])
            self.assertNotIn("y=0", call.call_args.args[4])
            self.assertEqual(call.call_args.args[5], b"")
            reference_frame.assert_not_called()
            pipe._html_build.assert_not_called()

    def test_hook_dialogue_prefers_the_less_busy_band(self):
        chapters = hyper._chapters()
        with tempfile.TemporaryDirectory() as tmp:
            asset = Path(tmp) / "art.png"
            picture = Image.new("RGB", (108, 192), "#f1e7d6")
            draw = ImageDraw.Draw(picture)
            for x in range(10, 100, 6):
                draw.line((x, 12, x, 60), fill="#2c4845", width=2)
            picture.save(asset)
            self.assertEqual(chapters.hook_dialogue_top(asset), 890)
            picture.transpose(Image.Transpose.FLIP_TOP_BOTTOM).save(asset)
            self.assertEqual(chapters.hook_dialogue_top(asset), 120)
