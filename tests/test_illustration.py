import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

from PIL import Image

from app.job import Job
from app.render import illustration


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
