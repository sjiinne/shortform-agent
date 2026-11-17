"""IconStage: 아이콘 배우들이 한 무대에서 움직이며 과정을 보여주는 장면.

좌우 2분할 비교(Compare) 대신 "무엇이 무엇으로 바뀌고, 어디서 어디로 가는지"를 한 화면의
움직임으로 보여준다. 예) 외운 기억(brain)에 X 표시 → 자료 보관함에서 문서가 로봇에게 날아감 → 체크.

배치는 연출 에이전트가 좌표를 고르지 않는다. 구도(layout)만 고르면 배우 순서대로 자리와 크기가
정해진다. 첫 배우가 주인공(focus·hub에서 가장 크게, 뒤에 빛).

- focus: 주인공 하나를 크게 + 아래 조연 0~2
- hub: 가운데 주인공 + 네 귀퉁이(또는 위·아래)에 조연 1~4, 주인공과 점선으로 이어진다
- pipeline: 2~4단계가 위에서 아래로, 사이에 화살표 (4개면 지그재그)
- before_after: 위(전) → 아래(후), 사이에 화살표. 후가 더 크다
- free: 예전 방식. 배우마다 at(3×3 자리)을 지정
"""

from __future__ import annotations

from manim import (
    DOWN,
    UP,
    ArcBetweenPoints,
    Arrow,
    Circle,
    Create,
    Cross,
    DashedLine,
    FadeIn,
    FadeOut,
    Group,
    MoveAlongPath,
)

from app.render.templates import theme as T
from app.render.templates.base import (
    ACCENT,
    DIM,
    HERO,
    MAIN,
    MINOR,
    TOKEN,
    TemplateScene,
    glow,
    header,
    icon,
    icon_card,
    pop_in,
    pulse,
)

# free 구도용 3×3 자리 (좌우는 쇼츠 버튼 영역을 피해 안쪽으로)
SLOTS = {
    "top-left": (-2.3, 3.0), "top": (0, 3.0), "top-right": (2.2, 3.0),
    "left": (-2.3, -0.2), "center": (0, -0.2), "right": (2.2, -0.2),
    "bottom-left": (-2.3, -3.2), "bottom": (0, -3.2), "bottom-right": (2.2, -3.2),
}

LAYOUTS = ("focus", "hub", "pipeline", "before_after", "free")
LAYOUT_COUNTS = {"focus": (1, 3), "hub": (2, 5), "pipeline": (2, 4), "before_after": (2, 2),
                 "free": (1, 5)}

_HUB_SATS = {  # 주인공 카드와 닿지 않게 위는 가운데·귀퉁이, 아래는 귀퉁이만 쓴다
    1: [(0, 3.0)],
    2: [(-2.4, 2.9), (2.4, -2.85)],   # 대각선으로 균형
    3: [(0, 3.0), (-2.4, -2.85), (2.4, -2.85)],
    4: [(-2.4, 2.9), (2.4, 2.9), (-2.4, -2.85), (2.4, -2.85)],
}


# 아래 자리 값은 높이 8.9(4.5 ~ -4.4)짜리 본문을 기준으로 적었다. 실제 본문 띠에 맞게 줄여 옮긴다.
_REF_TOP, _REF_BOTTOM = 4.5, -4.4
_K = (T.CONTENT_TOP - T.CONTENT_BOTTOM) / (_REF_TOP - _REF_BOTTOM)


def _place(x: float, y: float, s: float) -> tuple[float, float, float]:
    ref_mid = (_REF_TOP + _REF_BOTTOM) / 2
    return x, T.CONTENT_MID + (y - ref_mid) * _K, s * (0.5 + 0.5 * _K)


def layout_spots(layout: str, actors: list[dict]) -> list[tuple[float, float, float]]:
    """배우 순서대로 (x, y, 아이콘 크기)."""
    return [_place(*p) for p in _raw_spots(layout, actors)]


def _raw_spots(layout: str, actors: list[dict]) -> list[tuple[float, float, float]]:
    n = len(actors)
    if layout == "focus":
        spots = [(0, 0.85, HERO)]
        minors = [(0, -2.95)] if n == 2 else [(-1.9, -2.95), (1.9, -2.95)]
        return spots + [(x, y, MINOR) for x, y in minors[: n - 1]]
    if layout == "hub":
        return [(0, -0.3, 1.6)] + [(x, y, MINOR) for x, y in _HUB_SATS[n - 1]]
    if layout == "pipeline":
        if n == 4:
            return [(-1.25, 2.85, MINOR), (1.25, 0.95, MINOR), (-1.25, -0.95, MINOR), (1.25, -2.85, MINOR)]
        if n == 3:
            return [(0, 3.0, MINOR), (0, 0.0, MINOR), (0, -3.0, MINOR)]
        return [(0, 2.3, MAIN), (0, -2.1, MAIN)]
    if layout == "before_after":
        return [(0, 2.6, MAIN), (0, -2.2, 1.9)]
    return [(*SLOTS[a["at"]], MINOR) for a in actors]  # free


def default_layout(actors: list[dict]) -> str:
    if any("at" in a for a in actors):
        return "free"
    return "focus" if len(actors) == 1 else "hub"


class IconStage(TemplateScene):
    def setup_visual(self):
        p = self.params
        self.add(header(p.get("title", "")))
        actors = p["actors"]
        self.layout = p.get("layout") or default_layout(actors)
        self.order = [a["id"] for a in actors]
        self.actors: dict[str, Group] = {}
        self.sizes: dict[str, float] = {}
        self.links: list[tuple[str, str]] = []   # 등장할 때 그릴 연결선(점선·화살표)
        self.drawn: set[tuple[str, str]] = set()
        self.crossed: set[str] = set()
        for a, (x, y, s) in zip(actors, layout_spots(self.layout, actors)):
            card = icon_card(a["icon"], a.get("label", ""), size=s).move_to([x, y, 0])
            card.set_z_index(2)
            self.actors[a["id"]] = card  # 등장(appear) 전에는 화면에 없다
            self.sizes[a["id"]] = s
            self.track(a["id"], card)
        if self.layout == "hub":
            self.links = [(self.order[0], o) for o in self.order[1:]]
        elif self.layout in ("pipeline", "before_after"):
            self.links = list(zip(self.order, self.order[1:]))

    # ---- 연결선 ----
    def _link(self, a: str, b: str):
        ca, cb = self.actors[a], self.actors[b]
        if self.layout == "hub":
            line = DashedLine(ca.get_center(), cb.get_center(), dash_length=0.15, color=T.SUBTLE,
                              stroke_width=3, stroke_opacity=0.6)
            return line
        start, end = ca.get_bottom(), cb.get_top()
        if self.layout == "pipeline" and len(self.order) == 4:  # 지그재그는 옆구리끼리
            start, end = ca.get_center(), cb.get_center()
        return Arrow(start, end, buff=0.12, color=ACCENT, stroke_width=7, tip_length=0.28,
                     max_tip_length_to_length_ratio=0.5)

    def _new_links(self, shown: str):
        anims = []
        for a, b in self.links:
            if (a, b) in self.drawn or shown not in (a, b):
                continue
            other = b if shown == a else a
            if self.actors[other] in self.mobjects:
                line = self._link(a, b)
                line.set_z_index(1)
                self.drawn.add((a, b))
                anims.append(Create(line))
        return anims

    # ---- 동작 ----
    def do_appear(self, args: dict):
        aid = args["id"]
        card = self.actors[aid]
        anims = []
        if aid == self.order[0] and self.layout in ("focus", "hub"):
            halo = glow(card.width * 0.85).move_to(card).set_z_index(1)
            anims.append(FadeIn(halo, scale=0.6))
        self.add(card)
        self.timed_play(pop_in(card), *anims, *self._new_links(aid), run_time=0.55)
        self.float_(card[1][0], amp=0.05, phase=self.order.index(aid) * 0.29)

    def do_move(self, args: dict):
        x, y, _ = _place(*SLOTS[args["to"]], 1)
        self.timed_play(self.actors[args["id"]].animate.move_to([x, y, 0]), run_time=0.7)

    def do_send(self, args: dict):
        """작은 아이콘이 한 배우에서 다른 배우로 포물선을 그리며 날아간다."""
        a, b = self.actors[args["from"]], self.actors[args["to"]]
        path = ArcBetweenPoints(a.get_center(), b.get_center(), angle=-0.9)
        token = icon(args.get("icon", "document"), TOKEN + 0.15).move_to(a.get_center()).set_z_index(3)
        self.add(token)
        self.timed_play(MoveAlongPath(token, path), run_time=0.9)
        self.timed_play(token.animate.scale(0.3).set_opacity(0), pulse(b, 1.08), run_time=0.4)
        self.remove(token)

    def do_swap(self, args: dict):
        """배우의 아이콘(과 라벨)을 다른 것으로 바꾼다. 예) 닫힌 책 → 펼친 책."""
        aid = args["id"]
        old = self.actors[aid]
        new = icon_card(args["icon"], args.get("label", ""), size=self.sizes[aid]).move_to(old).set_z_index(2)
        old.clear_updaters()
        self.timed_play(FadeOut(old, scale=0.8), FadeIn(new, scale=1.2), run_time=0.6)
        self.actors[aid] = new
        self.track(aid, new)

    def do_cross(self, args: dict):
        """X 표시를 하고 흐리게 만든다. '이게 아니에요'를 보여줄 때."""
        card = self.actors[args["id"]]
        self.crossed.add(args["id"])
        x = Cross(card[1][0], stroke_color=T.BAD, stroke_width=10).scale(1.1).set_z_index(3)
        self.timed_play(card[1][0].animate.set_opacity(DIM), FadeIn(x, scale=1.3), run_time=0.5)

    def do_check(self, args: dict):
        card = self.actors[args["id"]]
        badge = icon("check", 0.7).move_to(card.get_corner(UP + [1, 0, 0]) + [-0.15, -0.15, 0]).set_z_index(3)
        self.add(badge)
        self.timed_play(pop_in(badge), run_time=0.45)

    def do_highlight(self, args: dict):
        card = self.actors[args["id"]]
        ring = Circle(radius=max(card.width, card.height) / 2 + 0.15, color=ACCENT, stroke_width=6).move_to(card)
        self.timed_play(FadeIn(ring, scale=0.8), pulse(card, 1.1), run_time=0.6)
        self.timed_play(ring.animate.set_opacity(0), run_time=0.3)

    def do_focus(self, args: dict):
        """지금 말하는 배우만 선명하게, 나머지는 흐리게. id가 all이면 모두 다시 선명하게."""
        aid = args["id"]
        anims = []
        for k, card in self.actors.items():
            if card not in self.mobjects or k in self.crossed:
                continue
            target = 1.0 if aid in ("all", k) else DIM
            # 카드 바탕(그림자 포함)은 그대로 두고 아이콘·라벨만 흐리게 (바탕까지 바꾸면 그림자가 진해진다)
            anims.append(card[1].animate.set_opacity(target))
        if anims:
            self.timed_play(*anims, run_time=0.4)
