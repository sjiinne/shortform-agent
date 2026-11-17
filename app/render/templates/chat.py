"""ChatBubbles: 사용자와 AI가 말풍선으로 주고받는 장면.

말풍선이 아래에서부터 쌓이고, 본문 영역을 넘으면 위로 밀려 올라간다.
"""

from __future__ import annotations

from manim import LEFT, RIGHT, UP, Circle, Dot, FadeIn, FadeOut, Group, RoundedRectangle, VGroup, rate_functions

from app.render.templates.base import (
    ACCENT,
    CARD,
    CONTENT_BOTTOM,
    CONTENT_TOP,
    INK,
    MUTED,
    TemplateScene,
    header,
    icon,
    ktext,
)

LINE_CHARS = 12
BUBBLE_MAX_W = 5.8


def wrap(s: str, n: int = LINE_CHARS) -> str:
    out, line = [], ""
    for word in s.split():
        if line and len(line) + 1 + len(word) > n:
            out.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        out.append(line)
    return "\n".join(out)


class ChatBubbles(TemplateScene):
    def setup_visual(self):
        if self.params.get("title"):
            self.add(header(self.params["title"]))
        self.stack = Group()
        self.n = 0

    def _bubble(self, text: str, who: str) -> VGroup:
        is_ai = who == "ai"
        txt = ktext(wrap(text), size=42, color="#FFFFFF" if is_ai else INK)
        box = RoundedRectangle(width=min(BUBBLE_MAX_W, txt.width + 0.7), height=txt.height + 0.6,
                               corner_radius=0.36, stroke_width=0 if is_ai else 2, stroke_color=MUTED,
                               fill_color=ACCENT if is_ai else CARD, fill_opacity=1)
        if txt.width > box.width - 0.4:
            txt.scale_to_fit_width(box.width - 0.4)
        txt.move_to(box)
        face = icon(self.params.get("ai_icon", "robot") if is_ai else self.params.get("user_icon", "person"), 0.8)
        avatar = Group(Circle(radius=0.55, fill_color=CARD, fill_opacity=1, stroke_width=2,
                              stroke_color=MUTED).move_to(face), face)
        bubble = VGroup(box, txt)
        # 오른쪽 끝은 쇼츠 버튼 자리라 사용자 말풍선도 x=3.4 안쪽에 둔다
        if is_ai:
            row = Group(avatar, bubble).arrange(RIGHT, buff=0.25, aligned_edge=UP)
            row.set_x(-3.8 + row.width / 2)
        else:
            row = Group(bubble, avatar).arrange(RIGHT, buff=0.25, aligned_edge=UP)
            row.set_x(3.4 - row.width / 2)
        return row

    def _typing(self, row: VGroup):
        """AI 말풍선 전에 점 세 개가 통통 튀는 '입력 중' 표시."""
        dots = VGroup(*[Dot(radius=0.08, color=MUTED) for _ in range(3)]).arrange(RIGHT, buff=0.15)
        dots.next_to(row[0], RIGHT, buff=0.35).align_to(row[0], UP).shift(UP * -0.3)
        self.add(dots)
        self.timed_play(*[d.animate(rate_func=rate_functions.there_and_back).shift(UP * 0.18)
                          for d in dots], run_time=0.35)
        self.timed_play(*[d.animate(rate_func=rate_functions.there_and_back).shift(UP * 0.18)
                          for d in dots], run_time=0.35)
        self.remove(dots)

    def _say(self, text: str, who: str):
        row = self._bubble(text, who)
        y = (self.stack[-1].get_bottom()[1] - 0.4 if len(self.stack) else CONTENT_TOP) - row.height / 2
        row.set_y(y)
        if who == "ai":
            self._typing(row)
        anims = [FadeIn(row, shift=UP * 0.3, scale=0.85)]
        overflow = CONTENT_BOTTOM - row.get_bottom()[1]
        self.stack.add(row)
        self.n += 1
        self.track(f"말풍선{self.n}", row)
        if overflow > 0:  # 아래로 넘치면 전체를 위로 올리고, 본문 위로 넘어가는 말풍선은 사라지게 한다
            gone = [o for o in self.stack[:-1] if o.get_top()[1] + overflow > CONTENT_TOP + 0.2]
            for o in gone:
                self.stack.remove(o)
                self.tracked = {k: v for k, v in self.tracked.items() if v is not o}
            anims += [FadeOut(o, shift=UP * overflow) for o in gone]
            if len(self.stack) > 1:
                anims.append(self.stack[:-1].animate.shift(UP * overflow))
            row.shift(UP * overflow)
        self.timed_play(*anims, run_time=0.6)

    def do_user(self, args: dict):
        self._say(args["text"], "user")

    def do_ai(self, args: dict):
        self._say(args["text"], "ai")
