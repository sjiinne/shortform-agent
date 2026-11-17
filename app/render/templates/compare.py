"""Compare: 왼쪽과 오른쪽 두 가지를 나란히 비교하는 장면 (예: RAG vs 파인튜닝, 키워드 검색 vs 의미 검색)."""

from __future__ import annotations

from manim import LEFT, RIGHT, UP, FadeIn, Line

from app.render.templates.base import (
    ACCENT,
    CONTENT_BOTTOM,
    CONTENT_TOP,
    MUTED,
    TemplateScene,
    column_xs,
    fit,
    header,
    icon,
    icon_card,
    ktext,
    pop_in,
)


ROW_GAP = 1.15


class Compare(TemplateScene):
    def setup_visual(self):
        p = self.params
        self.add(header(p.get("title", "")))
        xs = [-2.15, 1.65]  # 오른쪽 끝은 쇼츠 버튼 자리라 전체를 살짝 왼쪽으로
        self.cols = {}
        for side, x in zip(("left", "right"), xs):
            s = p[side]
            card = icon_card(s["icon"], s["label"], size=1.2, width=3.2)
            card.move_to([x, CONTENT_TOP - 0.25 - card.height / 2, 0])
            self.add(card)
            self.track(side, card)
            self.float_(card, amp=0.05, phase=0.0 if side == "left" else 0.5)
            self.cols[side] = {"x": x, "next_y": card.get_bottom()[1] - 0.8, "items": []}
        divider = Line([-0.25, CONTENT_TOP - 0.2, 0], [-0.25, CONTENT_BOTTOM, 0], color=MUTED, stroke_width=3)
        self.add(divider)

    def do_show_item(self, args: dict):
        col = self.cols[args["side"]]
        item = fit(ktext(args["text"], size=40), 2.9).move_to([col["x"] + 0.3, col["next_y"], 0])
        col["next_y"] -= ROW_GAP
        col["items"].append(item)
        # 바깥쪽에서 안쪽으로 미끄러져 들어온다
        self.timed_play(FadeIn(item, shift=(RIGHT if args["side"] == "left" else LEFT) * 0.8), run_time=0.5)

    def do_mark(self, args: dict):
        """해당 쪽 마지막 항목 왼편에 맞음/틀림 표시."""
        col = self.cols[args["side"]]
        target = col["items"][-1] if col["items"] else None
        name = "check" if args.get("kind", "check") == "check" else "wrong"
        m = icon(name, 0.55)
        y = target.get_center()[1] if target is not None else col["next_y"]
        m.move_to([col["x"] - 1.55, y, 0])  # 항목 왼쪽 고정 칸 (가운데 구분선과 겹치지 않게)
        self.add(m)
        self.timed_play(pop_in(m), run_time=0.45)
