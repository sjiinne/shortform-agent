"""템플릿 공통: 9:16 화면, 디자인 규칙(theme), 비트(beat) 타이밍 실행, 배치 검사.

템플릿 장면은 scene_spec(JSON)만 받아서 그린다. 비트는 at_sec 시각에 실행되고,
비트 사이와 끝은 wait로 채워 장면 길이를 음성 길이에 정확히 맞춘다.
"""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

from manim import (
    DOWN,
    UP,
    Circle,
    FadeIn,
    FadeOut,
    Group,
    ImageMobject,
    LaggedStart,
    Rectangle,
    RoundedRectangle,
    Scene,
    SVGMobject,
    Text,
    VGroup,
    config,
    rate_functions,
)

from app.render.templates import theme as T
from app.render.templates.theme import (  # noqa: F401  (템플릿들이 base에서 가져다 쓴다)
    CONTENT_BOTTOM,
    CONTENT_TOP,
    DIM,
    GAP,
    HEADER_Y,
    HERO,
    MAIN,
    MINOR,
    SAFE_W,
    TOKEN,
)

T.register_fonts()

ACCENT = T.ACCENT
BG = T.BG_BOTTOM
FONT = os.environ.get("SFA_FONT") or T.FONT
CARD = T.SURFACE     # 카드·말풍선 바탕
INK = T.TEXT         # 카드 위 글자·선 아이콘 색
MUTED = T.SUBTLE

config.frame_width = 9
config.frame_height = 16
config.background_color = BG

ICONS_DIR = T.ROOT / "assets" / "icons"
ICONS3D_DIR = T.ROOT / "assets" / "icons3d"


def column_xs(n: int) -> list[float]:
    """본문 폭을 n칸으로 나눈 각 칸의 중심 x."""
    w = SAFE_W / n
    return [-SAFE_W / 2 + w * (i + 0.5) for i in range(n)]


def row_ys(n: int, top: float = CONTENT_TOP, bottom: float = CONTENT_BOTTOM) -> list[float]:
    h = (top - bottom) / n
    return [top - h * (i + 0.5) for i in range(n)]


def fit(m, max_w: float, max_h: float | None = None):
    """요소가 칸을 넘지 않게 줄인다(키우지는 않음)."""
    if m.width > max_w:
        m.scale_to_fit_width(max_w)
    if max_h is not None and m.height > max_h:
        m.scale_to_fit_height(max_h)
    return m


def ktext(s: str, size: int = 48, color=T.TEXT, weight="NORMAL") -> Text:
    return Text(s, font=FONT, font_size=size, color=color, weight=weight)


def icon(name: str, size: float = 1.2, line_color: str = T.TEXT):
    """3D 아이콘(assets/icons3d/<name>.png)이 있으면 그것을, 없으면 SVG(assets/icons)를 쓴다."""
    png = ICONS3D_DIR / f"{name}.png"
    if png.exists():
        m = ImageMobject(str(png))
        m.height = size
        return m
    m = SVGMobject(str(ICONS_DIR / f"{name}.svg"))
    m.height = size
    if m.get_fill_opacity() < 0.05:  # 선 아이콘(Tabler)은 테마 색으로 다시 칠한다
        m.set_stroke(line_color, width=4)
    return m


def plate(width: float, height: float, fill=T.SURFACE, edge=T.SURFACE_EDGE, radius: float = T.RADIUS) -> VGroup:
    """그림자가 살짝 깔린 둥근 카드 바탕."""
    shadow = RoundedRectangle(width=width, height=height, corner_radius=radius, stroke_width=0,
                              fill_color=T.SHADOW, fill_opacity=T.SHADOW_OPACITY).shift(DOWN * 0.1)
    body = RoundedRectangle(width=width, height=height, corner_radius=radius, stroke_color=edge,
                            stroke_width=2, fill_color=fill, fill_opacity=0.95)
    return VGroup(shadow, body)


def icon_card(name: str, label: str = "", size: float = MAIN, width: float | None = None,
              horizontal: bool = False) -> Group:
    """카드 위에 아이콘 + 짧은 라벨(아래, horizontal이면 오른쪽). card[1][0]이 아이콘이다."""
    ic = icon(name, size)
    parts = [ic]
    w = width or max(size + 1.0, 2.2)
    if label:
        lab = ktext(label, size=T.T_LABEL + (4 if horizontal else 0), weight="SEMIBOLD")
        if horizontal:
            fit(lab, w - size - 0.9).next_to(ic, [1, 0, 0], buff=GAP * 1.5)
        else:
            fit(lab, w - 0.4).next_to(ic, DOWN, buff=GAP)
        parts.append(lab)
    body = Group(*parts)
    pad_h = 0.45 if horizontal else 0.7
    bg = plate(max(w, body.width + 0.6), body.height + pad_h)
    bg.move_to(body)
    return Group(bg, body)


def glow(radius: float, color=T.GLOW, strength: float = 0.35) -> VGroup:
    """주인공 뒤에 까는 부드러운 빛. 겹친 원의 투명도로 흐림 효과를 낸다."""
    rings = VGroup()
    n = 36  # 원이 적으면 띠(줄무늬)가 보인다
    for i in range(n):
        r = radius * (1 - i / n) ** 1.3
        rings.add(Circle(radius=max(r, 0.01), stroke_width=0, fill_color=color, fill_opacity=strength / n * 1.6))
    return rings


def header(s: str) -> VGroup:
    """장면 제목 + 아래 짧은 강조 막대."""
    t = fit(ktext(s, size=T.T_TITLE, weight="BOLD"), SAFE_W).move_to([0, HEADER_Y, 0])
    bar = RoundedRectangle(width=0.9, height=0.1, corner_radius=0.05, stroke_width=0,
                           fill_color=T.ACCENT, fill_opacity=1).next_to(t, DOWN, buff=GAP)
    return VGroup(t, bar)


def background() -> VGroup:
    """위가 밝고 아래가 어두운 그라데이션 + 위쪽의 은은한 빛."""
    rect = Rectangle(width=config.frame_width + 0.2, height=config.frame_height + 0.2, stroke_width=0)
    rect.set_fill([T.BG_BOTTOM, T.BG_TOP], opacity=1)
    rect.set_sheen_direction(UP)
    light = glow(4.5, color=T.BG_LIGHT, strength=0.5).move_to([0, 4.5, 0])
    return VGroup(rect, light)


def pulse(mob, scale: float = 1.12):
    """잠깐 커졌다 돌아오는 강조. (Indicate는 3D 아이콘 이미지까지 파랗게 칠해서 쓰지 않는다)"""
    return mob.animate(rate_func=rate_functions.there_and_back).scale(scale)


def load_spec() -> dict:
    return json.loads(open(os.environ["SFA_SPEC"], encoding="utf-8").read())


def _overlap(a, b) -> float:
    """두 요소의 테두리 상자가 겹치는 넓이를 작은 쪽 넓이로 나눈 값."""
    ax0, ay0 = a.get_corner(DOWN + [-1, 0, 0])[:2]
    ax1, ay1 = a.get_corner(UP + [1, 0, 0])[:2]
    bx0, by0 = b.get_corner(DOWN + [-1, 0, 0])[:2]
    bx1, by1 = b.get_corner(UP + [1, 0, 0])[:2]
    w = min(ax1, bx1) - max(ax0, bx0)
    h = min(ay1, by1) - max(ay0, by0)
    if w <= 0 or h <= 0:
        return 0.0
    small = min((ax1 - ax0) * (ay1 - ay0), (bx1 - bx0) * (by1 - by0)) or 1e-6
    return w * h / small


class TemplateScene(Scene):
    """하위 클래스는 setup_visual()과 do_<action>(args) 메서드를 구현한다.

    공통으로 넣는 것
    - 배경: 그라데이션 + 위쪽 빛 (장면이 바뀌어도 그대로라 이어져 보인다)
    - 등장: setup_visual()에서 놓인 요소들이 차례로 떠오르며 나타난다(AUTO_INTRO).
    - 잔움직임: float_()로 등록한 요소는 비트 사이 대기 시간에도 천천히 위아래로 움직인다.
    - 퇴장: 장면 끝 0.3초 동안 배경을 뺀 전체가 사라진다.
    - 배치 검사: track()으로 등록한 요소가 안전 영역을 벗어나거나 서로 겹치면 기록한다.
    """

    ACTION_TIME = 0.6   # 비트 하나의 애니메이션 길이(초)
    AUTO_INTRO = True   # 직접 등장 애니메이션을 만드는 템플릿은 False
    INTRO_TIME = 0.5
    OUTRO_TIME = 0.3

    def construct(self):
        self.spec = load_spec()
        self.params = self.spec.get("params", {})
        self.elapsed = 0.0
        self.caption_mob = None
        self.tracked: dict[str, object] = {}
        self.layout_issues: list[str] = []
        self._issue_keys: set[str] = set()
        self.bg = background()
        self.add(self.bg)
        self.setup_visual()
        if self.AUTO_INTRO:
            self.intro()
        self.check_layout("시작")

        for beat in sorted(self.spec.get("beats", []), key=lambda b: b.get("at_sec") or 0):
            at = beat.get("at_sec") or 0.0
            if at > self.elapsed:
                self.wait(at - self.elapsed)
                self.elapsed = at
            getattr(self, f"do_{beat['action']}")(beat.get("args", {}))
            self.check_layout(f"{beat['action']} 뒤")

        remaining = self.spec["duration_sec"] - self.elapsed
        if remaining > self.OUTRO_TIME + 0.2:
            self.wait(remaining - self.OUTRO_TIME)
            self.play(*[FadeOut(m) for m in self.mobjects if m is not self.bg], run_time=self.OUTRO_TIME)
        elif remaining > 0.01:
            self.wait(remaining)
        self.report_layout()

    def intro(self):
        mobs = [m for m in self.mobjects if m is not self.bg]
        if not mobs:
            return
        self.remove(*mobs)
        self.play(LaggedStart(*[FadeIn(m, shift=UP * 0.25) for m in mobs], lag_ratio=0.12),
                  run_time=self.INTRO_TIME)
        self.elapsed += self.INTRO_TIME

    def float_(self, mob, amp: float = 0.06, period: float = 2.6, phase: float = 0.0):
        """대기 중에도 살아 있는 느낌을 주는 느린 위아래 움직임."""
        state = {"t": phase * period}
        w = 2 * math.pi / period

        def upd(m, dt):
            t0 = state["t"]
            state["t"] = t0 + dt
            m.shift(UP * amp * (math.sin(w * state["t"]) - math.sin(w * t0)))

        mob.add_updater(upd)
        return mob

    # 비트가 걸린 시간을 기록하며 재생
    def timed_play(self, *anims, run_time: float | None = None):
        rt = run_time or self.ACTION_TIME
        self.play(*anims, run_time=rt)
        self.elapsed += rt

    def setup_visual(self):
        raise NotImplementedError

    # ---- 배치 검사 ----
    def track(self, name: str, mob):
        """배치 검사 대상으로 등록한다(카드, 말풍선 같은 본문 요소)."""
        self.tracked[name] = mob
        return mob

    def check_layout(self, when: str):
        on = [(n, m) for n, m in self.tracked.items() if m in self.mobjects]
        tol = 0.15
        for n, m in on:
            l, r = m.get_left()[0], m.get_right()[0]
            top, bot = m.get_top()[1], m.get_bottom()[1]
            if l < T.SAFE_LEFT - tol or r > T.SAFE_RIGHT + tol:
                self._issue(f"x:{n}", f"[{when}] '{n}'이 좌우 안전 영역을 벗어남 (x {l:.2f}~{r:.2f})")
            if top > CONTENT_TOP + tol or bot < CONTENT_BOTTOM - tol:
                self._issue(f"y:{n}", f"[{when}] '{n}'이 본문 영역을 벗어남 (y {bot:.2f}~{top:.2f})")
        for i, (na, a) in enumerate(on):
            for nb, b in on[i + 1:]:
                ov = _overlap(a, b)
                if ov > 0.02:  # 살짝 닿는 것도 잡는다
                    self._issue(f"o:{na}:{nb}", f"[{when}] '{na}'와 '{nb}'가 {ov:.0%} 겹침")

    def _issue(self, key: str, msg: str):
        """같은 요소의 같은 문제는 처음 한 번만 기록한다."""
        if key not in self._issue_keys:
            self._issue_keys.add(key)
            self.layout_issues.append(msg)

    def report_layout(self):
        """검사 결과를 장면 명세 옆 <scene>.layout.json에 남긴다. SFA_LAYOUT_STRICT=1이면 실패로 처리."""
        spec_path = Path(os.environ["SFA_SPEC"])
        out = spec_path.with_suffix(".layout.json")
        out.write_text(json.dumps({"issues": self.layout_issues}, ensure_ascii=False, indent=2), encoding="utf-8")
        if self.layout_issues:
            print("LAYOUT:", *self.layout_issues, sep="\n  ", file=sys.stderr)
            if os.environ.get("SFA_LAYOUT_STRICT") == "1":
                raise RuntimeError("배치 검사 실패: " + "; ".join(self.layout_issues))

    def do_caption(self, args: dict):
        """예전 명세 호환용. 키워드 캡션은 자막과 겹쳐서 없앴다(아무것도 그리지 않는다)."""
        return


def pop_in(mob, scale: float = 0.2):
    """작게 시작해 살짝 튀며 커지는 등장. 반환값을 play에 넘긴다."""
    mob.scale(scale)
    return mob.animate(rate_func=rate_functions.ease_out_back).scale(1 / scale)
