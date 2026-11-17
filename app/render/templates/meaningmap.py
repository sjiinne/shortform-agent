"""MeaningMap: 뜻이 비슷한 말끼리 가까이 모인 2차원 지도 (임베딩, 의미 검색).

points의 x, y는 -1~1. 화면에서는 본문 영역의 정사각형 지도에 놓인다.
add_query로 질문 점을 찍고, nearest로 가장 가까운 k개를 선으로 잇는다.
"""

from __future__ import annotations

import math

from manim import DOWN, UP, Create, Dot, FadeIn, LaggedStart, Line, RoundedRectangle, Star, VGroup

from app.render.templates.base import ACCENT, MUTED, TemplateScene, header, ktext, pop_in

from app.render.templates.theme import CONTENT_BOTTOM, CONTENT_MID, CONTENT_TOP

HALF = min(3.6, (CONTENT_TOP - CONTENT_BOTTOM) / 2)   # 지도 반 폭
CENTER_Y = CONTENT_MID


def to_xy(x: float, y: float):
    return [x * (HALF - 0.4), CENTER_Y + y * (HALF - 0.4), 0]


class MeaningMap(TemplateScene):
    def setup_visual(self):
        p = self.params
        self.add(header(p.get("title", "")))
        frame = RoundedRectangle(width=HALF * 2, height=HALF * 2, corner_radius=0.3,
                                 stroke_color=MUTED, stroke_width=3).move_to([0, CENTER_Y, 0])
        self.add(frame)
        self.points: dict[str, tuple[VGroup, tuple[float, float]]] = {}
        for pt in p["points"]:
            dot = Dot(to_xy(pt["x"], pt["y"]), radius=0.14, color=ACCENT)
            lab = ktext(pt["label"], size=34).next_to(dot, UP, buff=0.12)
            g = VGroup(dot, lab).set_opacity(0)
            self.add(g)
            self.points[pt["label"]] = (g, (pt["x"], pt["y"]))
        self.query = None

    def do_show_point(self, args: dict):
        g, _ = self.points[args["label"]]
        g.set_opacity(1)
        self.timed_play(pop_in(g), run_time=0.45)
        self.float_(g, amp=0.04, phase=len(self.mobjects) * 0.13)

    def do_show_all(self, args: dict):
        gs = [g for g, _ in self.points.values()]
        for g in gs:
            g.set_opacity(1)
        self.timed_play(LaggedStart(*[pop_in(g) for g in gs], lag_ratio=0.15), run_time=1.0)
        for i, g in enumerate(gs):
            self.float_(g, amp=0.04, phase=i * 0.19)

    def do_add_query(self, args: dict):
        pos = to_xy(args["x"], args["y"])
        star = Star(n=5, outer_radius=0.3, color=ACCENT, fill_opacity=1).move_to(pos)
        lab = ktext(args["label"], size=38, color=ACCENT, weight="BOLD").next_to(star, DOWN, buff=0.12)
        self.query = (args["x"], args["y"], star)
        group = VGroup(star, lab)
        self.add(group)
        self.timed_play(pop_in(group), run_time=0.6)
        star.add_updater(lambda m, dt: m.rotate(dt * 0.8))  # 질문 점은 천천히 돈다

    def do_nearest(self, args: dict):
        if not self.query:
            return
        qx, qy, star = self.query
        ranked = sorted(self.points.values(), key=lambda v: math.dist((qx, qy), v[1]))[: args.get("k", 2)]
        lines = [Line(star.get_center(), g[0].get_center(), color=ACCENT, stroke_width=5) for g, _ in ranked]
        self.timed_play(*[Create(l) for l in lines], *[g.animate.set_opacity(1).scale(1.15) for g, _ in ranked],
                        run_time=0.8)
