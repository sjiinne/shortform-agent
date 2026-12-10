import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image

from app.render import compose


class ThumbnailTest(unittest.TestCase):
    def test_existing_hook_art_and_title_produce_a_portrait_cover(self):
        with TemporaryDirectory() as directory:
            job = Path(directory)
            art = job / "illustrations"
            art.mkdir()
            image = Image.new("RGB", (540, 960), "#EFE5D2")
            image.save(art / "1.png")
            (job / "thumbnail.json").write_text(
                json.dumps({"title": "RAG", "hook": "없는 연차 규정, 어떻게 막을까?"}), encoding="utf-8")
            with patch.object(compose, "_ff") as ff:
                thumbnail = compose.write_thumbnail(job)
                self.assertEqual(compose.write_thumbnail(job), thumbnail)
                ff.assert_not_called()
            with Image.open(thumbnail) as cover:
                self.assertEqual(cover.size, (540, 960))
                dark_pixels = sum(cover.convert("L").histogram()[:80])
                self.assertGreater(dark_pixels, 10_000)
                before = thumbnail.read_bytes()
            self.assertEqual(compose.write_thumbnail(job).read_bytes(), before)

    def test_a_verified_hook_is_the_headline_and_the_topic_is_secondary(self):
        self.assertEqual(
            compose._cover_copy({"title": "RAG", "hook": "AI가 연차 규정을 지어냈다?"}, {}, {}),
            ("AI가 연차 규정을 지어냈다?", "RAG"),
        )
        self.assertEqual(
            compose._cover_copy({}, {"concept": "RAG", "example": "회사 규정 문서"}, {}),
            ("RAG", ""),
        )
        self.assertEqual(
            compose._cover_copy({}, {"concept": "RAG"},
                                {"scenes": [{"narration": "AI는 왜 규정을 지어낼까요? 이유를 알아봐요."}]}),
            ("AI는 왜 규정을 지어낼까요?", "RAG"),
        )
