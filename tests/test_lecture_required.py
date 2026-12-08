import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app.agents import roles
from app.job import Job, State
from app.orchestrator import Pipeline
from app.schemas import Research, ResearchFact, SourcePage


class LectureSourceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.job = Job("video", "도구 호출", Path("lecture.pdf"), Path(tmp.name))
        self.pipeline = Pipeline.__new__(Pipeline)
        self.pipeline.cfg = {"agents": {"researcher": {"mode": "llm"}, "web_researcher": {"mode": "llm"}},
                             "research": {"web": "auto"}}
        self.pipeline.llm = Mock()
        self.pipeline.approver = Mock()

    def test_no_lecture_pages_stops_before_paid_research(self):
        self.job.save("pages", [])
        with patch.object(roles, "researcher") as research, patch.object(roles, "web_supplement") as web:
            self.assertEqual(self.pipeline.research(self.job), State.ESCALATED)
        research.assert_not_called()
        web.assert_not_called()

    def test_unrelated_lecture_does_not_enable_web_only_video(self):
        self.job.save("pages", [SourcePage(page=1, markdown="스택 설명")])
        only_general = Research(concept="도구 호출", core_idea="개념", summary="요약", facts=[
            ResearchFact(id="F1", statement="개념 설명", kind="definition", source="개념지식", importance=3),
        ])
        with patch.object(roles, "researcher", return_value=only_general), patch.object(roles, "web_supplement") as web:
            self.assertEqual(self.pipeline.research(self.job), State.ESCALATED)
        web.assert_not_called()
