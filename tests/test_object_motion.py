import unittest

from app.render import hyper
from app.render.catalog import shot_to_spec, validate_shot
from app.schemas import Shot


class ObjectMotionTest(unittest.TestCase):
    def shot(self, beat_index=0):
        return Shot.model_validate({
            "scene_id": 1, "layout": "Chapter:chat", "focus": "문서",
            "relation": {"type": "intro", "statement": "문서가 나타나는 장면"},
            "params": {"stage": {"messages": [{"who": "user", "text": "문서 찾아줘"}]}},
            "build": [{"at_word": "문서", "what": "질문 표시", "action": "show", "args": {"index": 0}}],
            "object_motions": [{"name": "찾은 문서", "shape": "document", "start": {"x": 780, "y": 970},
                                "end": {"x": 350, "y": 870}, "beat_index": beat_index, "starts_visible": False}],
        })

    def test_independent_svg_moves_at_resolved_beat_without_illustration(self):
        spec = shot_to_spec(self.shot(), 5)
        spec.beats[0].at_sec = 1.25
        rendered = hyper._chapters().Scene(spec.model_dump(), 1, 1, hyper.HF_DIR).build()
        self.assertIn('id="c1-object0"', rendered)
        self.assertIn('<svg', rendered)
        self.assertIn('x: -430, y: -100', rendered)
        self.assertIn('1.250', rendered)

    def test_missing_build_step_is_rejected(self):
        errors = validate_shot(self.shot(4), "문서 찾아줘", html=True)
        self.assertTrue(any("beat_index" in error for error in errors))

    def test_full_concept_name_is_rendered_without_shortening(self):
        shot = self.shot()
        shot.build[0].action = "keyword"
        shot.build[0].args = {"text": "컨텍스트 윈도우"}
        errors = validate_shot(shot, "문서 찾아줘", html=True)
        self.assertFalse(any("keyword" in error for error in errors))
        spec = shot_to_spec(shot, 5)
        rendered = hyper._chapters().Scene(spec.model_dump(), 1, 1, hyper.HF_DIR).build()
        self.assertIn("컨텍스트 윈도우", rendered)
