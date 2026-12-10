import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

from app.web.agent import ChatAction, ChatAgent
from app.web.sources import SourceLibrary


class SourceLibraryTest(unittest.TestCase):
    def test_original_bytes_and_duplicate_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lib = SourceLibrary(root / "library")
            contents = b"%PDF-1.7\nfirst document"
            original = root / "기존 강의.pdf"
            original.write_bytes(contents)
            first = lib.import_file(original)
            duplicate = lib.add("다른 이름.pdf", io.BytesIO(contents))
            same_name = lib.add(original.name, io.BytesIO(b"%PDF-1.7\na second document"))
            self.assertEqual(duplicate, first)
            self.assertNotEqual(same_name["id"], first["id"])
            self.assertEqual(lib.path(first["id"]).read_bytes(), contents)
            self.assertEqual(original.read_bytes(), contents)
            self.assertEqual(len(lib.list()), 2)
            self.assertIsNone(lib.path("../기존 강의.pdf"))

    def test_invalid_upload_does_not_leave_a_library_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = SourceLibrary(Path(tmp))
            with self.assertRaises(ValueError):
                lib.add("가짜.pdf", io.BytesIO(b"<html>"))
            self.assertEqual(lib.list(), [])

    def test_pptx_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = SourceLibrary(Path(tmp))
            stream = io.BytesIO()
            with zipfile.ZipFile(stream, "w") as pptx:
                pptx.writestr("ppt/presentation.xml", "<presentation/>")
                pptx.writestr("ppt/slides/slide1.xml",
                              '<slide xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                              '<a:t>검색 증강 생성</a:t></slide>')
            stream.seek(0)
            source = library.add("발표.pptx", stream)
            self.assertEqual(library.path(source["id"]).read_bytes(), stream.getvalue())
            self.assertIn("p.1 검색 증강 생성", library.search_context("검색"))

    def test_attaching_the_same_document_again_can_start_another_job(self):
        with tempfile.TemporaryDirectory() as tmp, patch("app.web.agent.LLM"):
            root = Path(tmp)
            source = root / "saved.pdf"
            source.touch()
            with patch("app.web.agent.WebDB", create=True) as db:
                agent = ChatAgent({}, db, None, root)
                db.jobs.return_value = [{"source": str(source), "created_at": 20.0}]
                db.messages.return_value = [{"created_at": 10.0, "data": {"attachment_path": str(source)}}]
                self.assertIsNone(agent._unused_attachment("chat"))
                db.messages.return_value.append({"created_at": 30.0, "data": {"attachment_path": str(source)}})
                self.assertEqual(agent._unused_attachment("chat"), source)

    def test_chat_starts_with_source_selected_from_library(self):
        with tempfile.TemporaryDirectory() as tmp, patch("app.web.agent.LLM") as llm:
            root = Path(tmp)
            library = SourceLibrary(root / "_sources")
            stored = library.add("3주차 RAG.pdf", io.BytesIO(b"%PDF-1.7\nlecture"))
            db, runner = Mock(), Mock()
            db.jobs.return_value = []
            db.messages.return_value = []
            db.conversation.return_value = None
            llm.return_value.structured.return_value = ChatAction(
                action="start", concept="RAG", reply="시작할게요.", source_id=stored["id"]
            )
            agent = ChatAgent({"agents": {}}, db, runner, root)
            agent.handle("chat", "RAG 영상 만들어 줘", None)

            prompt_text = llm.return_value.structured.call_args.args[3]
            self.assertIn("3주차 RAG.pdf", prompt_text)
            runner.create_job.assert_called_once_with(
                "RAG", library.path(stored["id"]), "chat", direct=False
            )


    def test_explicit_source_takes_priority_and_unknown_id_cannot_start(self):
        with tempfile.TemporaryDirectory() as tmp, patch("app.web.agent.LLM"):
            root = Path(tmp)
            runner = Mock()
            db = Mock()
            db.conversation.return_value = None
            agent = ChatAgent({"agents": {}}, db, runner, root)
            act = ChatAction(action="start", concept="RAG", reply="", source_id="../secret.pdf")
            self.assertIsNotNone(agent._execute("chat", act, None, None))
            runner.create_job.assert_not_called()

            explicit = root / "explicit.pdf"
            explicit.touch()
            self.assertIsNone(agent._execute("chat", act, None, explicit))
            runner.create_job.assert_called_once_with("RAG", explicit, "chat", direct=False)

    def test_start_without_attachment_uses_web_and_explicit_web_ignores_attachment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner, db = Mock(), Mock()
            agent = ChatAgent({"agents": {}}, db, runner, root)
            for web_only, attachment in [(False, None), (True, root / "lecture.pdf")]:
                with self.subTest(web_only=web_only):
                    runner.reset_mock()
                    act = ChatAction(action="start", concept="토큰", reply="", web_only=web_only)
                    self.assertIsNone(agent._execute("chat", act, None, attachment))
                    runner.create_job.assert_called_once_with("토큰", None, "chat", direct=False)
                    runner.enqueue.assert_called_once()

    def test_video_title_is_stored_separately_from_search_concept(self):
        from app.web.views import job_summary

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner, db = Mock(), Mock()
            runner.create_job.return_value = "video"
            agent = ChatAgent({"agents": {}}, db, runner, root)
            title = "AI는 문장을 어떻게 쪼갤까?"
            act = ChatAction(action="start", concept="토큰", title=title, reply="")
            self.assertIsNone(agent._execute("chat", act, None, None))
            runner.create_job.assert_called_once_with("토큰", None, "chat", direct=False)
            db.rename.assert_called_once_with("chat", title)
            row = {"id": "video", "concept": "토큰", "state": "CREATED", "created_at": 0, "updated_at": 0}
            summary = job_summary(row, root, None, [])
            self.assertEqual((summary["concept"], summary["title"]), ("토큰", title))
