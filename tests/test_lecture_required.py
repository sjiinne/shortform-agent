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
        self.pipeline.cfg = {"agents": {"researcher": {"mode": "llm"}, "web_researcher": {"mode": "llm",
                                 "web": {"include_domains": ["example.org"]}}},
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

    def test_source_free_job_uses_web_research(self):
        self.job = Job("video", "토큰", Path(""), self.job.dir.parent)
        self.job.save("pages", [])
        definition = ResearchFact(id="W1", statement="텍스트 처리 단위", kind="definition",
                                  source="web:https://example.org/tokens", importance=3)
        result = Research(concept="토큰", core_idea=definition.statement, summary="", facts=[definition])
        from app.schemas import WebSource
        sources = [WebSource(url="https://example.org/tokens", content="Units used to process text.")]
        with patch.object(roles, "web_research", return_value=(result, sources)) as web, \
                patch.object(roles, "researcher") as lecture:
            self.assertEqual(self.pipeline.research(self.job), State.RESEARCHED)
        web.assert_called_once()
        lecture.assert_not_called()
        self.assertEqual(self.job.load("research", Research), result)
        self.assertEqual(self.job.load_list("web_sources", WebSource), sources)

    def test_web_only_checks_domain_and_original_quote(self):
        from app.schemas import WebResearchFinding, WebResearchFindings

        url = "https://example.org/tokens"
        quote = "Tokens are units for processing text."
        finding = WebResearchFinding(statement="토큰은 텍스트를 처리하는 단위다.", kind="definition",
                                     url=url, quote=quote)

        def structured(job, role, system, user, schema, *, validate):
            output = WebResearchFindings(facts=[finding])
            self.pipeline.llm.last_annotations = []
            self.assertTrue(validate(output))
            disallowed = "https://example.org.evil.test/tokens"
            self.pipeline.llm.last_annotations = [{"url": disallowed, "content": quote}]
            self.assertTrue(validate(WebResearchFindings(facts=[finding.model_copy(update={"url": disallowed})])))
            self.pipeline.llm.last_annotations = [{"url": url, "content": "Some other search text."}]
            self.assertTrue(validate(output))
            self.pipeline.llm.last_annotations = [{"url": url, "content": quote}]
            self.assertEqual(validate(output), [])
            return output

        self.pipeline.llm.structured.side_effect = structured
        research, sources = roles.web_research(self.pipeline.cfg, self.pipeline.llm, self.job)
        self.assertEqual(research.facts[0].importance, 3)
        self.assertEqual(research.facts[0].quote, quote)
        self.assertEqual(sources[0].content, quote)

    def test_web_only_stops_when_no_definition_is_grounded(self):
        self.job = Job("video", "토큰", Path(""), self.job.dir.parent)
        self.job.save("pages", [])
        with patch.object(roles, "web_research", return_value=None):
            self.assertEqual(self.pipeline.research(self.job), State.ESCALATED)
        self.pipeline.approver.escalate.assert_called_once()
        self.assertFalse(self.job.has("research"))

    def test_web_supplement_keeps_verified_quote(self):
        from app.schemas import WebResearchFinding, WebResearchFindings

        url = "https://example.org/tools"
        quote = "Tool calls return their results to the model."
        research = Research(concept="도구 호출", core_idea="도구 사용", summary="", facts=[])
        result = WebResearchFindings(facts=[
            WebResearchFinding(statement="도구 실행 결과를 모델에 돌려준다.", kind="key_point", url=url, quote=quote)
        ])

        def structured(job, role, system, user, schema, *, validate):
            self.pipeline.llm.last_annotations = []
            self.assertTrue(validate(result))
            self.pipeline.llm.last_annotations = [{"url": url, "content": quote}]
            self.assertEqual(validate(result), [])
            return result

        self.pipeline.llm.structured.side_effect = structured
        updated, _ = roles.web_supplement(self.pipeline.cfg, self.pipeline.llm, self.job, research)
        self.assertEqual(updated.facts[0].quote, quote)
