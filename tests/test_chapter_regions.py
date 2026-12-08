import unittest

from app.render import hyper
from app.render.catalog import validate_spec
from app.schemas import Beat, SceneSpec


class ChapterRegionTest(unittest.TestCase):
    def region(self, *beats):
        return SceneSpec(scene_id=1, duration_sec=6, template="Chapter", params={"stage": {
            "kind": "region", "label": "보관함", "capacity": 2,
            "items": [{"id": "first", "label": "처음"}, {"id": "second", "label": "다음"}],
        }}, beats=[Beat(action=action, args=args, at_sec=i, at_word=("보관함에", "처음", "다음")[i]) for i, (action, args) in enumerate(beats)])

    def test_insert_replace_and_remove(self):
        spec = self.region(("insert", {"id": "first", "slot": 0}),
                           ("replace", {"id": "first", "with": "second"}),
                           ("remove", {"id": "second"}))
        self.assertEqual(validate_spec(spec, "보관함에 처음 다음"), [])
        html = hyper._chapters().Scene(spec.model_dump(), 1, 1, hyper.HF_DIR).build()
        self.assertIn("c1-region", html)
        self.assertIn("c1-rslot0", html)
        self.assertIn("c1-ri1", html)

    def test_occupied_slot_and_missing_item_are_rejected(self):
        spec = self.region(("insert", {"id": "first", "slot": 0}),
                           ("insert", {"id": "second", "slot": 0}),
                           ("remove", {"id": "missing"}))
        errors = validate_spec(spec, "보관함에 처음 다음")
        self.assertTrue(any("이미 찬" in e for e in errors))
        self.assertTrue(any("missing" in e for e in errors))

    def test_board_transfer_uses_both_cards_and_consumes_source(self):
        spec = SceneSpec(scene_id=1, duration_sec=5, template="Chapter", params={"stage": {
            "kind": "board", "layout": "row", "items": [{"id": "file", "label": "파일"}, {"id": "tool", "label": "도구"}],
        }}, beats=[
            Beat(action="insert", args={"id": "file"}, at_sec=.1, at_word="파일을"),
            Beat(action="insert", args={"id": "tool"}, at_sec=.5, at_word="도구로"),
            Beat(action="transfer", args={"id": "file", "to": "tool"}, at_sec=1.1, at_word="이동"),
        ])
        self.assertEqual(validate_spec(spec, "파일을 도구로 이동"), [])
        html = hyper._chapters().Scene(spec.model_dump(), 1, 1, hyper.HF_DIR).build()
        self.assertIn('centerOf("c1-i1").x', html)
        spec.beats.append(Beat(action="remove", args={"id": "file"}, at_sec=2))
        self.assertTrue(any("화면에 없는" in e for e in validate_spec(spec, "파일을 도구로 이동")))
