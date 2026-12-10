import unittest
from unittest.mock import Mock
from app.agents.storyboard_review import review_candidates, review_storyboard
from app.schemas import Relation, Shot, Storyboard

def shot(i, relation="composition", layout="Chapter:board", **params):
    return Shot(scene_id=i, relation=Relation(type=relation, statement="설명"), layout=layout, focus="설명", params=params)

class StoryboardReviewTest(unittest.TestCase):
    def setUp(self):
        self.bad = shot(1, "sequence", "Chapter:steps")
        self.safe = shot(2)
        self.board = Storyboard(concept="예시", shots=[self.bad, self.safe])
        self.narr = {1: "라이선스와 사용 조건도 확인해요.", 2: "서버 안에서 처리해요."}
        self.cfg = {"agents": {"storyboard_reviewer": {"mode": "llm", "reserve_usd": .04},
                               "storyboard_repair": {"mode": "llm", "reserve_usd": .1}},
                    "budget": {"per_video_usd": .8}}
        self.job = Mock(total_cost=Mock(return_value=.5))

    def test_flags_unordered_steps_and_count_placeholder(self):
        tree = shot(3, "hierarchy", "Chapter:tree", stage={"nodes": [{"label": "AI"}, {"label": "세 가지", "parent": 0}]})
        result = review_candidates(Storyboard(concept="예시", shots=[self.bad, self.safe, tree]), {**self.narr, 3: "세 가지예요."}, {1, 2, 3})
        self.assertEqual(set(result), {1, 3})

    def test_clean_board_and_budget_skip_paid_calls(self):
        llm = Mock()
        for board in (Storyboard(concept="예시", shots=[self.safe]), self.board):
            self.job.total_cost.return_value = .79
            self.assertIs(review_storyboard(self.cfg, llm, self.job, board, self.narr, {1, 2}, True), board)
        llm.structured.assert_not_called()

    def test_review_and_repair_are_single_targeted_calls(self):
        from app.agents.storyboard_review import Review, Finding
        llm = Mock()
        fixed = shot(1)
        def respond(job, role, system, user, cls, **kwargs):
            self.assertEqual(kwargs["retries"], 0)
            out = Review(findings=[Finding(scene_id=1, feedback="번호를 제거")]) if role == "storyboard_reviewer" else Storyboard(concept="예시", shots=[fixed])
            self.assertEqual(kwargs["validate"](out), [])
            return out
        llm.structured.side_effect = respond
        with unittest.mock.patch("app.agents.storyboard_review.validate_shot", return_value=[]):
            result = review_storyboard(self.cfg, llm, self.job, self.board, self.narr, {1, 2}, True)
        self.assertEqual(result.shots, [fixed, self.safe])
        self.assertEqual([c.args[1] for c in llm.structured.call_args_list], ["storyboard_reviewer", "storyboard_repair"])

    def test_rejects_repair_outside_review_targets(self):
        from app.agents.storyboard_review import Review, Finding
        llm = Mock()
        def respond(job, role, system, user, cls, **kwargs):
            if role == "storyboard_reviewer":
                return Review(findings=[Finding(scene_id=1, feedback="번호를 제거")])
            out = Storyboard(concept="예시", shots=[self.safe])
            self.assertTrue(kwargs["validate"](out))
            raise ValueError("invalid repair")
        llm.structured.side_effect = respond
        self.assertIs(review_storyboard(self.cfg, llm, self.job, self.board, self.narr, {1, 2}, True), self.board)
        self.assertEqual(llm.structured.call_count, 2)
