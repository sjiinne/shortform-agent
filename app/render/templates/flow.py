"""FlowDiagram: 아이콘 카드가 위에서 아래로 이어지는 흐름도.

RAG(질문 → 검색 → 자료 → 답), 도구 호출, 에이전트 반복 고리처럼 "무엇이 어디로 가는지"를
보여주는 장면. 노드는 세로로 놓고(9:16 화면), 인접하지 않은 노드를 잇는 화살표는 오른쪽으로
돌아가는 곡선으로 그린다(에이전트의 되돌아가는 고리 등).
"""

from __future__ import annotations

from manim import (
    DOWN,
    RIGHT,
    UP,
    Arrow,
    Create,
    CurvedArrow,
    Dot,
    FadeIn,
    Group,
    MoveAlongPath,
)

from app.render.templates.base import (
    ACCENT,
    CONTENT_BOTTOM,
    CONTENT_TOP,
    TemplateScene,
    header,
    icon,
    icon_card,
    pop_in,
    pulse,
    row_ys,
)


class FlowDiagram(TemplateScene):
    def setup_visual(self):
        p = self.params
        self.add(header(p.get("title", "")))
        nodes = p["nodes"]
        top = CONTENT_TOP if len(nodes) > 3 else CONTENT_TOP - 0.8
        bottom = CONTENT_BOTTOM if len(nodes) > 3 else CONTENT_BOTTOM + 0.8
        ys = row_ys(len(nodes), top, bottom)
        gap = (top - bottom) / len(nodes)
        size = min(1.1, gap * 0.45)
        self.cards: dict[str, Group] = {}
        for n, y in zip(nodes, ys):
            # 세로 흐름에서는 라벨을 아이콘 옆에 둔 가로 카드가 높이를 덜 써서 화살표 자리가 남는다
            card = icon_card(n["icon"], n.get("label", ""), size=size, width=4.0, horizontal=True)
            card.move_to([-0.6, y, 0]).set_z_index(2)
            self.cards[n["id"]] = card  # show_node 때 화면에 올린다
            self.track(n["id"], card)
        self.order = [n["id"] for n in nodes]
        edges = p.get("edges") or [[a, b] for a, b in zip(self.order, self.order[1:])]
        self.edges = []
        for a, b in edges:
            self.edges.append((a, b, self._arrow(a, b)))  # 양 끝 노드가 나타날 때 그린다
        self.shown: set[str] = set()
        self.drawn: list = []

    def _arrow(self, a: str, b: str):
        ca, cb = self.cards[a], self.cards[b]
        ia, ib = self.order.index(a), self.order.index(b)
        if abs(ia - ib) == 1:
            start, end = (ca.get_bottom(), cb.get_top()) if ia < ib else (ca.get_top(), cb.get_bottom())
            # 노드 사이가 짧아도 방향이 보이게 화살표 머리 크기를 고정한다
            return Arrow(start, end, buff=0.04, color=ACCENT, stroke_width=8, tip_length=0.28,
                         max_tip_length_to_length_ratio=0.9, max_stroke_width_to_length_ratio=20)
        # 멀리 떨어진 노드: 오른쪽으로 돌아가는 곡선 (위→아래면 시계, 아래→위면 반시계)
        start, end = ca.get_right() + RIGHT * 0.15, cb.get_right() + RIGHT * 0.15
        return CurvedArrow(start, end, angle=1.6 if ia > ib else -1.6, color=ACCENT, stroke_width=8, tip_length=0.35)

    def _reveal_edges(self):
        anims = []
        for a, b, arr in self.edges:
            if a in self.shown and b in self.shown and arr not in self.drawn:
                self.drawn.append(arr)
                anims.append(Create(arr))
        return anims

    def _flow(self, arr, offset: float = 0.0):
        """화살표 위를 작은 점이 계속 흘러가 '무언가 이동 중'이라는 느낌을 준다."""
        dot = Dot(radius=0.09, color=ACCENT)
        state = {"t": offset}

        def upd(m, dt):
            state["t"] = (state["t"] + dt / 1.6) % 1.0
            m.move_to(arr.point_from_proportion(state["t"]))

        dot.add_updater(upd)
        self.add(dot)

    def do_show_node(self, args: dict):
        nid = args["id"]
        self.shown.add(nid)
        card = self.cards[nid]
        self.add(card)
        before = len(self.drawn)
        self.timed_play(pop_in(card), *self._reveal_edges())
        for i, arr in enumerate(self.drawn[before:]):
            self._flow(arr, offset=0.3 * i)
        self.float_(card[1][0], amp=0.05, phase=len(self.shown) * 0.37)  # 카드 안 아이콘만 살짝

    def do_highlight(self, args: dict):
        self.timed_play(pulse(self.cards[args["id"]], 1.12), run_time=0.8)

    def do_send(self, args: dict):
        """작은 아이콘이 from 노드에서 to 노드로 화살표를 따라 이동한다(예: 문서가 책상으로)."""
        arr = next(arr for a, b, arr in self.edges if a == args["from"] and b == args["to"])
        token = icon(args.get("icon", "document"), 0.75).set_z_index(3)
        token.move_to(arr.get_start())
        self.add(token)
        self.timed_play(MoveAlongPath(token, arr), run_time=1.0)
        self.timed_play(token.animate.scale(0.3).set_opacity(0).move_to(self.cards[args["to"]]), run_time=0.4)
        self.remove(token)
