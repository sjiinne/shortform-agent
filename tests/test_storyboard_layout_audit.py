import json
import unittest
from unittest.mock import Mock
from app.agents.storyboard_review import Review, review_candidates, review_storyboard
from app.schemas import BuildStep, Relation, Shot, Storyboard, VisualIntent

def shot(i, role, focus, carry="", continuation=None):
    return Shot(scene_id=i, visual_intent=VisualIntent(role=role, takeaway=focus, evidence=focus,
                visual_action="비교표에서 차이를 보여 준다", continues_scene_id=continuation),
                relation=Relation(type="compare",statement=focus), layout="Chapter:compare", focus=focus,
                carry=carry, on_screen=["기차표"], params={"stage":{"mode":"table"}},
                build=[BuildStep(at_word=focus, action="compare_row", what="비교 기준 강조", args={"index":0})])

class LayoutAuditTest(unittest.TestCase):
    def setUp(self):
        self.board=Storyboard(concept="주제",shots=[shot(2,"definition","정의"),shot(8,"closing","마무리")])
        self.narr={2:"정의 내용을 말해요.",8:"마무리 내용을 말해요."}

    def test_distant_repeat_is_flagged_and_context_is_read_only(self):
        self.assertEqual(set(review_candidates(self.board,self.narr,{2,8})),{8})
        cfg={"agents":{"storyboard_reviewer":{"mode":"llm","reserve_usd":.04}},"budget":{"per_video_usd":.8}}
        llm=Mock()
        def respond(job,role,prompt,user,model,**kw):
            packet=json.loads(user)["targets"][0]
            self.assertEqual(packet["scene"]["scene_id"],8)
            self.assertEqual(packet["comparison_scene"]["scene_id"],2)
            return Review()
        llm.structured.side_effect=respond
        review_storyboard(cfg,llm,Mock(total_cost=Mock(return_value=.5)),self.board,self.narr,{8},True)
        self.assertEqual(llm.structured.call_count,1)

    def test_explicit_continuation_is_preserved(self):
        board=Storyboard(concept="주제",shots=[shot(2,"definition","정의"),shot(3,"application","적용","기차표",2)])
        self.assertFalse(review_candidates(board,{2:"정의",3:"적용"},{2,3}))

    def test_different_modes_are_not_duplicate(self):
        self.board.shots[1].params["stage"]["mode"]="spotlight"
        self.assertFalse(review_candidates(self.board,self.narr,{2,8}))

    def test_old_storyboards_still_get_repeat_check(self):
        for s in self.board.shots:
            s.visual_intent=None
        self.assertEqual(set(review_candidates(self.board,self.narr,{2,8})),{8})
