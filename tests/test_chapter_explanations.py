import unittest

from app.render import hyper
from app.render.catalog import catalog_text, shot_to_spec, validate_shot, validate_spec
from app.schemas import Beat, Relation, SceneSpec, Shot


CASES = {
    "meter": ({"label": "사용량", "maximum": 10, "levels": [2, 8]}, "level", "level0"),
    "compare": ({"left": "이전", "right": "이후", "rows": [{"label": "시간", "left": "길다", "right": "짧다"}]},
                "compare_row", "comparison0"),
    "trace": ({"parts": ["앞", "중간", "뒤"]}, "skip", "segment0"),
    "branch": ({"condition": "결과를 찾았나요?", "paths": ["바로 답변", "다시 검색"]}, "choose_path", "path0"),
}


def make_spec(kind, stage, action, index=0, scene_id=1):
    return SceneSpec(scene_id=scene_id, duration_sec=4, template="Chapter",
                     params={"stage": {"kind": kind, **stage}},
                     beats=[Beat(action=action, args={"index": index}, at_word="확인", at_sec=.5)])


class ChapterExplanationTest(unittest.TestCase):
    def test_each_template_validates_and_compiles_its_action(self):
        for kind, (stage, action, marker) in CASES.items():
            with self.subTest(kind=kind):
                spec = make_spec(kind, stage, action)
                self.assertEqual(validate_spec(spec, "확인 2에서 8로 10까지"), [])
                markup = hyper._chapters().Scene(spec.model_dump(), 1, 1, hyper.HF_DIR).build()
                self.assertIn(f'c1-{marker}', markup)
                self.assertIn('0.500', markup)
                errors = validate_spec(make_spec(kind, stage, action, 99), "확인")
                self.assertTrue(any("index" in error for error in errors))

    def test_meter_value_cannot_exceed_scale(self):
        spec = make_spec("meter", {"label": "사용량", "maximum": 10, "levels": [12]}, "level")
        self.assertTrue(any("maximum" in error for error in validate_spec(spec, "확인")))

    def test_meter_rejects_invented_percentages(self):
        spec = make_spec("meter", {"label": "알고 있는 양", "maximum": 100,
                                   "levels": [60, 100], "unit": "%"}, "level")
        self.assertTrue(any("근거가 없는 수치" in error for error in validate_spec(spec, "오늘 날씨는 모르죠. 확인")))

    def test_surface_places_distinct_objects_and_measures_only_placed_items(self):
        stage = {"items": [{"label": "내 대화", "shape": "message"}, {"label": "첨부 자료", "shape": "document"}]}
        spec = make_spec("surface", stage, "place_item")
        spec.beats.append(Beat(action="show_units", at_word="분량", at_sec=1))
        self.assertEqual(validate_spec(spec, "확인 분량"), [])
        markup = hyper._chapters().Scene(spec.model_dump(), 1, 1, hyper.HF_DIR).build()
        self.assertIn('id="c1-surface-item1"', markup)
        self.assertIn('tl.to("#c1-surface-unit0"', markup)
        self.assertNotIn('tl.to("#c1-surface-unit1"', markup)
        spec.beats = spec.beats[1:]
        self.assertTrue(any("자료를 하나 이상" in e for e in validate_spec(spec, "분량")))

    def test_document_trace_can_hide_and_restore_same_segment(self):
        spec = make_spec("trace", {"mode": "document", "parts": ["앞", "중간", "뒤"]}, "skip", 1)
        spec.beats.append(Beat(action="visit", args={"index": 1}, at_word="복귀", at_sec=1))
        self.assertEqual(validate_spec(spec, "확인 복귀"), [])
        markup = hyper._chapters().Scene(spec.model_dump(), 1, 1, hyper.HF_DIR).build()
        self.assertIn('id="c1-document-gap1"', markup)
        self.assertIn('tl.to("#c1-document-lines1", {opacity:0', markup)
        self.assertIn('tl.to("#c1-document-lines1", {opacity:1', markup)

    def test_reusable_templates_are_available_to_storyboarders_and_render_their_actions(self):
        cases = [
            ("hierarchy", "tree", {"nodes": [{"label": "루트"}, {"label": "문서", "parent": 0}]},
             [("reveal_node", {"index": 1}, "tree-edge1")]),
            ("composition", "layers", {"layers": ["화면", "데이터"]},
             [("reveal_layer", {"index": 0}, "layer0"), ("reveal_layer", {"index": 1}, "layer1")]),
            ("transfer", "exchange", {"sender": "클라이언트", "receiver": "서버", "request": "요청", "result": "결과"},
             [("send_request", {}, "request"), ("return_result", {}, "result")]),
            ("selection", "select", {"options": ["문서 A", "문서 B"], "destination": "컨텍스트"},
             [("show_candidates", {}, "candidate0"), ("move_choice", {"index": 1}, "candidate1")]),
            ("decomposition", "parts", {"whole": "문서", "parts": ["서론", "본문", "결론"]},
             [("separate", {}, "piece0"), ("rejoin", {}, "piece0")]),
        ]
        catalog = catalog_text(html=True)
        for relation, kind, stage, actions in cases:
            with self.subTest(kind=kind):
                layout = f"Chapter:{kind}"
                shot = Shot(scene_id=1, relation=Relation(type=relation, statement="확인"),
                            layout=layout, focus="확인", params={"stage": stage},
                            build=[{"action": action, "args": args, "at_word": word, "what": "확인"}
                                   for (action, args, _), word in zip(actions, ("처음", "다음"))])
                self.assertIn(layout, catalog)
                self.assertEqual(validate_shot(shot, "처음 다음", html=True), [])
                spec = shot_to_spec(shot, 4)
                for i, beat in enumerate(spec.beats):
                    beat.at_sec = float(i + 1)
                markup = hyper._chapters().Scene(spec.model_dump(), 1, 1, hyper.HF_DIR).build()
                for _, _, marker in actions:
                    self.assertIn(f'tl.to("#c1-{marker}"', markup)

    def test_reusable_templates_reject_impossible_structure_and_action_order(self):
        tree = make_spec("tree", {"nodes": [{"label": "하나"}, {"label": "둘", "parent": 1}]}, "reveal_node", 1)
        self.assertTrue(any("parent" in e for e in validate_spec(tree, "확인")))
        for kind, stage, action in [
            ("exchange", {"sender": "클라이언트", "receiver": "서버", "request": "요청", "result": "결과"}, "return_result"),
            ("select", {"options": ["문서 A", "문서 B"], "destination": "범위"}, "move_choice"),
            ("parts", {"whole": "문서", "parts": ["서론", "결론"]}, "rejoin"),
        ]:
            with self.subTest(kind=kind):
                self.assertTrue(any("먼저" in e for e in validate_spec(make_spec(kind, stage, action), "확인")))

    def test_reusable_template_variants_keep_their_actions_and_default_layouts(self):
        cases = [
            ("tree", "outline", {"nodes": [{"label": "상위"}, {"label": "하위", "parent": 0}]},
             "reveal_node", {"index": 1}, "tree-outline"),
            ("layers", "nested", {"layers": ["바깥", "안쪽"]},
             "reveal_layer", {"index": 0}, "layer-nested"),
            ("exchange", "vertical", {"sender": "발신", "receiver": "수신", "request": "요청", "result": "답변"},
             "send_request", {}, "exchange-vertical"),
            ("select", "spotlight", {"options": ["첫 후보", "둘째 후보"], "destination": "선택"},
             "show_candidates", {}, "select-spotlight"),
            ("parts", "pages", {"whole": "문서", "parts": ["앞", "뒤"]},
             "separate", {}, "parts-pages"),
            ("meter", "cells", {"label": "사용량", "maximum": 8, "levels": [3]},
             "level", {"index": 0}, "meter-cells"),
            ("compare", "spotlight", {"left": "자동", "right": "수동",
                                      "rows": [{"label": "검토", "left": "즉시", "right": "직접"}]},
             "compare_row", {"index": 0}, "compare-spotlight"),
            ("trace", "track", {"parts": ["앞", "중간", "뒤"]},
             "skip", {"index": 1}, "trace-track"),
            ("branch", "gate", {"condition": "조건 충족?", "paths": ["진행", "대기"]},
             "choose_path", {"index": 1}, "branch-gate"),
            ("region", "tray", {"label": "범위", "capacity": 3, "items": [{"id": "a", "label": "자료"}]},
             "insert", {"id": "a", "slot": 2}, "region-tray"),
        ]
        for kind, mode, stage, action, args, marker in cases:
            with self.subTest(kind=kind):
                spec = make_spec(kind, stage, action)
                spec.beats[0].args = args
                for selected_mode in (None, mode, "unsupported"):
                    spec.params["stage"] = {"kind": kind, **stage}
                    if selected_mode is not None:
                        spec.params["stage"]["mode"] = selected_mode
                    errors = validate_spec(spec, "확인 3에서 8까지")
                    if selected_mode == "unsupported":
                        self.assertTrue(any("mode" in error for error in errors))
                    else:
                        self.assertEqual(errors, [])
                        markup = hyper._chapters().Scene(spec.model_dump(), 1, 1, hyper.HF_DIR).build()
                        self.assertEqual(f'id="c1-{marker}"' in markup, selected_mode == mode)

    def test_spotlight_keeps_choice_in_place_and_vertical_exchange_changes_direction(self):
        spotlight = make_spec("select", {"mode": "spotlight", "options": ["하나", "둘"]}, "show_candidates")
        spotlight.beats.append(Beat(action="move_choice", args={"index": 1}, at_word="선택", at_sec=1))
        self.assertEqual(validate_spec(spotlight, "확인 선택"), [])
        markup = hyper._chapters().Scene(spotlight.model_dump(), 1, 1, hyper.HF_DIR).build()
        self.assertIn('tl.to("#c1-candidate1 > rect", {attr:', markup)
        self.assertIn('tl.to("#c1-candidate0", {opacity:.4', markup)

        exchange = make_spec("exchange", {"mode": "vertical", "sender": "발신", "receiver": "수신",
                                         "request": "요청", "result": "결과"}, "send_request")
        exchange.beats.append(Beat(action="return_result", at_word="반환", at_sec=1))
        self.assertEqual(validate_spec(exchange, "확인 반환"), [])
        markup = hyper._chapters().Scene(exchange.model_dump(), 1, 1, hyper.HF_DIR).build()
        self.assertIn('tl.to("#c1-request", {y:291', markup)
        self.assertIn('tl.to("#c1-result", {y:-291', markup)

    def test_spotlight_comparison_hides_previous_row_during_rapid_switch(self):
        stage = {"mode": "spotlight", "left": "한국어", "right": "다른 언어",
                 "rows": [{"label": label, "left": "많음", "right": "적음"}
                          for label in ("요금", "분량", "토큰")]}
        spec = make_spec("compare", stage, "compare_row")
        spec.beats.extend([
            Beat(action="compare_row", args={"index": index}, at_word="다음", at_sec=timestamp)
            for index, timestamp in ((1, 1), (2, 1.3))
        ])
        markup = hyper._chapters().Scene(spec.model_dump(), 1, 1, hyper.HF_DIR).build()
        self.assertIn('tl.set("#c1-comparison1", {visibility:"hidden"}, 1.300)', markup)
        self.assertIn('tl.set("#c1-comparison2", {visibility:"visible"}, 1.300)', markup)

    def test_meter_cells_require_a_small_integer_capacity(self):
        spec = make_spec("meter", {"mode": "cells", "label": "사용량", "maximum": 13, "levels": [3]}, "level")
        self.assertTrue(any("12" in error for error in validate_spec(spec, "확인")))

    def test_storyboard_comparison_accepts_plain_text_side_labels(self):
        shot = Shot(scene_id=1, relation=Relation(type="compare", statement="두 모드를 견준다"),
                    layout="Chapter:compare", focus="모드",
                    params={"stage": {"mode": "spotlight", "left": "자동", "right": "수동",
                                      "rows": [{"label": "선택", "left": "기본값", "right": "직접 선택"}]}},
                    build=[{"action": "compare_row", "args": {"index": 0}, "at_word": "비교해요.", "what": "기준 표시"}])
        self.assertEqual(validate_shot(shot, "자동 모드와 수동 모드를 비교해요.", html=True), [])

    def test_storyboard_rejects_repeating_a_state_but_accepts_returning_to_it(self):
        cases = [
            ("conditional", "branch", {"condition": "결과", "paths": ["응답", "검색"]}, "choose_path", 1),
            ("compare", "compare", {"left": "자동", "right": "수동", "rows": [
                {"label": "설정", "left": "기본", "right": "직접"},
                {"label": "속도", "left": "빠름", "right": "느림"},
            ]}, "compare_row", 1),
            ("quantity", "meter", {"label": "사용량", "maximum": 8, "levels": [2, 2, 5]}, "level", 2),
        ]
        for relation, kind, stage, action, changed_index in cases:
            with self.subTest(kind=kind):
                second_index = 1 if kind == "meter" else 0
                shot = Shot(scene_id=1, relation=Relation(type=relation, statement="상태 변화"),
                            layout=f"Chapter:{kind}", focus="상태", params={"stage": stage},
                            build=[{"action": action, "what": "상태 표시", "args": {"index": index}, "at_word": word}
                                   for word, index in zip(("처음", "다음", "복귀"), (0, second_index, 0))])
                narration = "처음 다음 복귀 2개 5개 8개"
                self.assertTrue(any("이미 표시" in error for error in validate_shot(shot, narration, html=True)))
                self.assertEqual(validate_spec(shot_to_spec(shot), narration), [])
                shot.build[1].args["index"] = changed_index
                self.assertEqual(validate_shot(shot, narration, html=True), [])

    def test_meter_uses_a_capacity_only_frame_until_the_current_value_is_cued(self):
        shot = Shot(scene_id=1, relation=Relation(type="quantity", statement="자리가 채워진다"),
                    layout="Chapter:meter", focus="자리",
                    params={"stage": {"mode": "cells", "label": "자리", "maximum": 8, "levels": [2], "unit": "개"}},
                    build=[{"action": "level", "what": "사용량 표시", "args": {"index": 0}, "at_word": "8개예요."}])
        narration = "정원은 8개예요. 지금 2개가 차요."
        self.assertTrue(any("전체 용량" in error for error in validate_shot(shot, narration, html=True)))
        shot.build[0].at_word = "2개가"
        self.assertEqual(validate_shot(shot, narration, html=True), [])
        spec = shot_to_spec(shot, 4)
        spec.beats[0].at_sec = 1
        markup = hyper._chapters().Scene(spec.model_dump(), 1, 1, hyper.HF_DIR).build()
        self.assertIn('>전체 8개</div>', markup)
        self.assertIn('tl.set("#c1-meter-capacity", {opacity:0}, 1.000)', markup)

    def test_text_templates_omit_decorative_icon_rings(self):
        myth = make_spec("myth", {"wrong": {"label": "외움"}, "right": {"label": "다시 검색"}}, "check")
        self.assertEqual(validate_spec(myth, "확인"), [])
        board = make_spec("board", {"items": [{"id": "doc", "label": "문서", "icon": "document"}]}, "show_all")
        for spec in (myth, board):
            markup = hyper._chapters().Scene(spec.model_dump(), 1, 1, hyper.HF_DIR).build()
            self.assertNotIn('class="disc', markup)

    def test_consecutive_step_designs_are_varied_without_changing_the_steps(self):
        from app.render.catalog import vary_step_layouts

        shots = [
            Shot(scene_id=n, relation=Relation(type="sequence", statement="단계"),
                 layout="Chapter:steps", focus="단계", params={"stage": {"steps": ["검색", "응답"]}})
            for n in (1, 2, 3)
        ]
        varied = vary_step_layouts(shots)
        modes = [shot.params["stage"].get("mode", "rows") for shot in varied]
        self.assertEqual(modes, ["rows", "flow", "rows"])
        self.assertTrue(all(shot.params["stage"]["steps"] == ["검색", "응답"] for shot in varied))
        self.assertEqual(vary_step_layouts(varied), varied)
        spec = shot_to_spec(varied[1], 4)
        self.assertEqual(validate_spec(spec, ""), [])
        markup = hyper._chapters().Scene(spec.model_dump(), 2, 3, hyper.HF_DIR).build()
        self.assertIn('class="steps flow"', markup)

    def test_answer_keeps_the_evidence_visible_without_a_query_beat(self):
        stage = {"query": "연차 며칠이에요?", "piece": "연차 15일 규정",
                 "answer": "연차는 15일", "source": "인사규정 12쪽"}
        spec = make_spec("answer", stage, "answer", scene_id=7)
        html = hyper._chapters().Scene(spec.model_dump(), 7, 10, hyper.HF_DIR).build()
        self.assertIn('class="answer-context" id="c7-context"', html)
        self.assertIn('class="piece" id="c7-piece"', html)
        self.assertIn('연차 15일 규정', html)
        self.assertIn('class="q paper" id="c7-q"', html)
        self.assertNotIn('class="ai paper pop" id="c7-ai"', html)

        spec.beats.insert(0, Beat(action="query", args={}, at_sec=0.1))
        html = hyper._chapters().Scene(spec.model_dump(), 7, 10, hyper.HF_DIR).build()
        self.assertIn('class="answer-context pop" id="c7-context"', html)
        self.assertIn('tl.fromTo("#c7-context"', html)

    def test_attach_shows_existing_question_before_evidence_arrives(self):
        spec = make_spec("attach", {"query": "연차 며칠이에요?", "piece": "연차 15일 규정"},
                         "piece", scene_id=6)
        html = hyper._chapters().Scene(spec.model_dump(), 6, 10, hyper.HF_DIR).build()
        self.assertIn('class="q paper" id="c6-q"', html)
        self.assertIn('class="piece pop" id="c6-piece"', html)
