import unittest
from unittest.mock import Mock

from openai import APIError

from app.agents.roles import researcher
from app.schemas import Research, ResearchFact, SourcePage


class ResearchRetrievalTest(unittest.TestCase):
    def setUp(self):
        self.cfg = {"agents": {"researcher": {"mode": "llm"}},
                    "research": {"embedding_model": "test", "top_k": 1}}
        self.llm = Mock()
        self.pages = [
            SourcePage(page=1, markdown="임베딩이라는 단어만 있는 목차"),
            SourcePage(page=2, markdown="의미가 비슷한 문장은 공간에서 가까운 위치에 놓입니다."),
        ]

    def test_semantic_match_and_citations_use_the_same_pages(self):
        self.llm.embed.return_value = [[1, 0], [0, 1], [2, 0]]

        def structured(job, role, system, user, schema, validate):
            self.assertIn("[p.2]", user)
            self.assertNotIn("[p.1]", user)
            result = Research(concept="임베딩", core_idea="정의", summary="요약", facts=[
                ResearchFact(id=f"F{i}", statement="근거", source="p.2", kind="definition",
                             importance=3 if i == 1 else 2)
                for i in range(1, 5)
            ])
            self.assertEqual(validate(result), [])
            result.facts[0].source = "p.1"
            self.assertTrue(validate(result))
            return result

        self.llm.structured.side_effect = structured
        researcher(self.cfg, self.llm, Mock(), "임베딩", self.pages)
        self.assertIn("embedding", self.llm.embed.call_args.args[2][0].lower())

    def test_provider_error_falls_back_to_keyword_excerpt(self):
        self.llm.embed.side_effect = APIError("offline", request=Mock(), body=None)
        researcher(self.cfg, self.llm, Mock(), "임베딩", self.pages)
        self.llm.embed.assert_called_once()
        self.assertIn("[p.1]", self.llm.structured.call_args.args[3])
        self.assertNotIn("[p.2]", self.llm.structured.call_args.args[3])

    def test_empty_attachment_skips_embeddings(self):
        researcher(self.cfg, self.llm, Mock(), "임베딩", [SourcePage(page=1, markdown=" ")])
        self.llm.embed.assert_not_called()
        self.assertIn("페이지 번호: []", self.llm.structured.call_args.args[3])

    def test_search_can_find_evidence_at_the_end_of_a_long_page(self):
        pages = [SourcePage(page=3, markdown="가" * 22000 + "\n\n관련 근거")]

        def embeddings(job, model, texts):
            return [[1, 0] if index == 0 or "관련 근거" in text else [0, 1]
                    for index, text in enumerate(texts)]

        self.llm.embed.side_effect = embeddings
        job = Mock()
        researcher(self.cfg, self.llm, job, "임베딩", pages)
        user = self.llm.structured.call_args.args[3]
        self.assertIn("[p.3]", user)
        self.assertIn("관련 근거", user)
        name, passages = job.save.call_args.args
        self.assertEqual(name, "research_passages")
        self.assertEqual(passages[0].page, 3)
        self.assertIn("관련 근거", passages[0].markdown)
