"""StackViz: 세로 스택에 push / pop / peek 하는 장면."""

from __future__ import annotations

from manim import (
    DOWN,
    UP,
    VGroup,
    FadeIn,
    FadeOut,
    Line,
    RoundedRectangle,
    Write,
)

from app.render.templates.base import ACCENT, TemplateScene, header, ktext, pulse

BOX_W, BOX_H, GAP = 4.0, 0.9, 0.12
BASE_Y = -1.6  # 스택 바닥 위치 (아래는 캡션·자막 자리)


class StackViz(TemplateScene):
    def setup_visual(self):
        label = self.params.get("label", "")
        self.header = header(label)
        floor = Line([-BOX_W / 2 - 0.4, BASE_Y - BOX_H / 2 - 0.1, 0],
                     [BOX_W / 2 + 0.4, BASE_Y - BOX_H / 2 - 0.1, 0], stroke_width=6)
        self.boxes: list[VGroup] = []
        for v in self.params.get("items", []):
            self.boxes.append(self._box(v).move_to(self._slot(len(self.boxes))))
        self.add(self.header, floor, *self.boxes)

    def _slot(self, i: int):
        return [0, BASE_Y + i * (BOX_H + GAP), 0]

    def _box(self, value: str) -> VGroup:
        rect = RoundedRectangle(width=BOX_W, height=BOX_H, corner_radius=0.15,
                                stroke_color=ACCENT, stroke_width=5,
                                fill_color=ACCENT, fill_opacity=0.18)
        return VGroup(rect, ktext(str(value), size=56, weight="BOLD"))

    def do_push(self, args: dict):
        box = self._box(args["value"]).move_to(self._slot(len(self.boxes)) + UP * 2.5)
        self.add(box)
        self.timed_play(box.animate.move_to(self._slot(len(self.boxes))))
        self.boxes.append(box)

    def do_pop(self, args: dict):
        if not self.boxes:
            return
        box = self.boxes.pop()
        self.timed_play(box.animate.shift(UP * 2.5).set_opacity(0))
        self.remove(box)

    def do_peek(self, args: dict):
        if self.boxes:
            self.timed_play(pulse(self.boxes[-1], 1.15), run_time=0.8)
