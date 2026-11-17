"""TokenSplit: 문장 하나가 토큰 블록으로 쪼개지는 장면."""

from __future__ import annotations

from manim import DOWN, UP, FadeIn, Indicate, LaggedStart, RoundedRectangle, VGroup

from app.render.templates.base import ACCENT, SAFE_W, TemplateScene, fit, header, ktext

PALETTE = ["#4f9dff", "#ff8a65", "#5fd3b5", "#ffd166", "#c792ea", "#7fdbff"]


class TokenSplit(TemplateScene):
    def setup_visual(self):
        p = self.params
        self.add(header(p.get("title", "")))
        self.sentence = fit(ktext(p["sentence"], size=60, weight="BOLD"), SAFE_W).move_to(UP * 2.9)
        self.add(self.sentence)
        self.blocks = VGroup()
        for i, tok in enumerate(p["tokens"]):
            label = ktext(tok.replace(" ", "␣"), size=44, weight="BOLD")
            box = RoundedRectangle(width=label.width + 0.4, height=1.0, corner_radius=0.15,
                                   fill_color=PALETTE[i % len(PALETTE)], fill_opacity=0.35,
                                   stroke_color=PALETTE[i % len(PALETTE)], stroke_width=4)
            label.move_to(box)
            self.blocks.add(VGroup(box, label))
        # 폭을 넘으면 여러 줄로 감싼다
        rows, row, w = [], VGroup(), 0.0
        for b in self.blocks:
            if row and w + b.width + 0.2 > SAFE_W:
                rows.append(row)
                row, w = VGroup(), 0.0
            row.add(b)
            w += b.width + 0.2
        rows.append(row)
        for r in rows:
            r.arrange(buff=0.2)
        VGroup(*rows).arrange(DOWN, buff=0.35).move_to(UP * 0.8)
        self.track("토큰", self.blocks)
        self.split_done = False

    def do_split(self, args: dict):
        # 문장은 흐려지고, 블록이 문장 자리에서 하나씩 떨어져 나와 자리를 잡는다
        src = self.sentence.get_center()
        flies = [FadeIn(b, target_position=src, scale=0.5) for b in self.blocks]
        self.timed_play(self.sentence.animate.set_opacity(0.35),
                        LaggedStart(*flies, lag_ratio=0.18), run_time=1.2)
        for i, b in enumerate(self.blocks):
            self.float_(b, amp=0.05, phase=i * 0.21)
        self.split_done = True

    def do_highlight(self, args: dict):
        self.timed_play(Indicate(self.blocks[args["index"]], color=ACCENT, scale_factor=1.2), run_time=0.7)

    def do_count(self, args: dict):
        n = len(self.blocks)
        lab = ktext(f"토큰 {n}개", size=56, color=ACCENT, weight="BOLD").next_to(self.blocks, DOWN, buff=0.8)
        self.timed_play(FadeIn(lab, shift=UP * 0.2), run_time=0.5)
