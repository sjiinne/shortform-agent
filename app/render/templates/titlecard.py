"""TitleCard: 제목 + 부제 또는 항목 목록이 차례로 나타나는 장면."""

from __future__ import annotations

from manim import DOWN, LEFT, RIGHT, UP, FadeIn, VGroup, Write

from app.render.templates.base import ACCENT, TemplateScene, icon, ktext, pop_in


class TitleCard(TemplateScene):
    AUTO_INTRO = False  # 제목을 직접 써 내려가며 등장

    def setup_visual(self):
        title = self.params.get("title", "")
        subtitle = self.params.get("subtitle", "")
        bullets = self.params.get("bullets", [])

        if self.params.get("icon"):
            ic = icon(self.params["icon"], 2.0).move_to(UP * 5.3)
            self.add(ic)
            self.play(pop_in(ic), run_time=0.5)
            self.elapsed += 0.5
            self.float_(ic, amp=0.08)
        self.title = ktext(title, size=84, weight="HEAVY").move_to(UP * 3.2)
        self.title.scale_to_fit_width(min(self.title.width, 8.0))
        self.play(Write(self.title), run_time=0.8)
        self.elapsed += 0.8

        anchor = self.title  # 항목 목록은 제목(부제가 있으면 부제) 아래에 놓는다
        if subtitle:
            sub = ktext(subtitle, size=44, color=ACCENT).next_to(self.title, DOWN, buff=0.8)
            sub.scale_to_fit_width(min(sub.width, 8.0))
            self.play(FadeIn(sub, shift=UP * 0.2), run_time=0.5)
            self.elapsed += 0.5
            anchor = sub

        self.bullets = VGroup(*[ktext(f"• {b}", size=52) for b in bullets])
        if bullets:
            self.bullets.arrange(DOWN, aligned_edge=LEFT, buff=0.7).next_to(anchor, DOWN, buff=1.0)
            for b in self.bullets:
                b.set_opacity(0)
            self.add(self.bullets)
            self.track("항목", self.bullets)

    def do_show_bullet(self, args: dict):
        b = self.bullets[args["index"]]
        b.shift(LEFT * 0.6)
        self.timed_play(b.animate.set_opacity(1).shift(RIGHT * 0.6), run_time=0.45)
