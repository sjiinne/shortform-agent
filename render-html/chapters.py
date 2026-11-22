"""Chapter 템플릿: 장면 명세(JSON) → HyperFrames 프로젝트(HTML).

참고 영상 세 편에서 가져온 공식 (사람 검토로 바꾼 것 포함)
- 장마다 제목, 꼬리표, 진행 표시를 두지 않는다. 화면은 무대 하나이고 말하는 순간 하나씩 쌓인다
- 핵심어(개념 이름)는 keyword 동작으로 무대 가운데에 크게 띄웠다가 작은 칩으로 남긴다
- 배경은 영상 내내 그대로, 예시 하나(같은 질문 카드)가 장을 건너 이어진다
- 외우기 공식의 단계마다 색을 정해 두고, 그 단계의 장은 부품을 같은 색으로 칠한다
- 아이콘보다 단순한 와이어프레임(문서 카드, 질문 카드, 말풍선)

무대 종류(stage.kind): chat, blocked, steps, search, attach, answer, myth, fill, split, map
실행: uv run python render-html/chapters.py <job_dir> [--out render-html/rag-chapters]
"""

from __future__ import annotations

import argparse
import html
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HF = Path(__file__).resolve().parent
W, H = 1080, 1920

# 외우기 공식 단계 색 (1, 2, 3단계)
STEP = {1: "#3E7BEA", 2: "#B87908", 3: "#18875A"}  # 글자로도 쓰여서 종이 배경 대비 3:1 이상
STEP_SOFT = {1: "#DCE7FC", 2: "#FCEBC4", 3: "#D3F0E2"}
ACCENT = "#E2505A"

GRAIN_SVG = ("<svg xmlns='http://www.w3.org/2000/svg' width='540' height='540'>"
             "<filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='3' seed='7' "
             "stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 .42  0 0 0 0 .34  0 0 0 0 .22  0 0 0 .38 0'/>"
             "</filter><rect width='100%' height='100%' filter='url(#n)'/></svg>")
FIBER_SVG = ("<svg xmlns='http://www.w3.org/2000/svg' width='1080' height='1080'>"
             "<filter id='f'><feTurbulence type='fractalNoise' baseFrequency='.012 .32' numOctaves='3' seed='3' "
             "stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 .5  0 0 0 0 .4  0 0 0 0 .27  0 0 0 .5 -.12'/>"
             "</filter><rect width='100%' height='100%' filter='url(#f)'/></svg>")
CHECK = ('<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="3.4" stroke-linecap="round" '
         'stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>')
CROSS = ('<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="3.4" stroke-linecap="round">'
         '<path d="M6 6l12 12M18 6L6 18"/></svg>')
CLIP = ('<svg viewBox="0 0 24 48" fill="none" stroke="#8C7B62" stroke-width="3" stroke-linecap="round">'
        '<path d="M8 14v20a4 4 0 0 0 8 0V10a6 6 0 0 0-12 0v26a8 8 0 0 0 16 0V16"/></svg>')

CSS = """
  #root { position: absolute; inset: 0; font-family: 'Pretendard', sans-serif; color: #1D2130; word-break: keep-all; }
  /* 머리말: 꼬리표, 진행 표시, 두 줄 제목 */
  .hl { margin-top: 26px; font-weight: 800; font-size: 96px; line-height: 1.12; letter-spacing: -0.035em; }
  /* 빈칸 채우기 */
  .fillq { font-size: 56px; padding: 34px 44px; }
  .blank { display: inline-flex; justify-content: center; min-width: 230px; margin: 0 14px; border-bottom: 6px dashed #B9A88C;
           height: 74px; align-items: flex-end; }
  .blank .bt { opacity: 0; font-weight: 800; color: #1D2130; padding-bottom: 4px; }
  .opts { display: flex; flex-direction: column; gap: 26px; width: 92%; }
  .opt { display: flex; align-items: center; gap: 28px; padding: 22px 34px; }
  .opt .ot { width: 250px; font-weight: 700; font-size: 46px; }
  .opt .track { flex: 1; height: 26px; border-radius: 13px; background: #EFE7D9; overflow: hidden; }
  .opt .barf { height: 100%; border-radius: 13px; }
  /* 토큰 블록 */
  .toks { display: flex; flex-wrap: wrap; justify-content: center; gap: 22px; max-width: 900px; }
  .tok { opacity: 0; font-weight: 800; font-size: 64px; padding: 16px 30px; border-radius: 18px; color: var(--tc);
         background: #FFFEFA; border: 5px solid var(--tc); box-shadow: 0 10px 0 -4px rgba(160, 128, 84, .25); }
  .cmp { width: 96%; padding: 30px 36px; display: flex; flex-direction: column; align-items: center; gap: 18px; }
  .cmp .cl { align-self: flex-start; font-weight: 700; font-size: 34px; color: #6F6656; }
  .cmp .cs { font-weight: 800; font-size: 50px; }
  .tok.sm { font-size: 44px; padding: 10px 20px; border-width: 4px; }
  .cnt.sm { margin-top: 6px; font-size: 40px; padding: 8px 28px; }
  .cnt { margin-top: 56px; opacity: 0; font-weight: 800; font-size: 60px; color: #fff; background: #1D2130;
         padding: 14px 40px; border-radius: 40px; }
  .missx { position: absolute; left: 0; top: 0; width: 96px; height: 96px; border-radius: 48px; background: #E2505A;
           display: flex; align-items: center; justify-content: center; opacity: 0; z-index: 5; }
  .missx svg { width: 54px; height: 54px; }
  /* 핵심어 팝업: 무대 가운데에 크게 */
  .kw { position: absolute; left: 0; right: 60px; top: 760px; display: flex; justify-content: center; opacity: 0; z-index: 6; }
  .kwt { font-weight: 900; font-size: 190px; letter-spacing: -0.04em; line-height: 1; padding: 6px 40px 16px;
         background: linear-gradient(176deg, transparent 58%, rgba(255, 205, 80, .9) 58%, rgba(255, 196, 64, .9) 90%, transparent 90%);
         color: var(--c); }
  /* 무대: 머리말 아래 ~ 1330px(그 아래는 자막과 쇼츠 화면 글자 자리) */
  .stage { position: absolute; left: 80px; right: 140px; top: 250px; bottom: 600px;
           display: flex; flex-direction: column; align-items: center; justify-content: center; }
  .pop { opacity: 0; }
  .paper { background: #FFFEFA; border-radius: 28px;
           box-shadow: 0 3px 0 rgba(120, 92, 55, .10), 0 14px 0 -8px rgba(160, 128, 84, .20), 0 26px 40px rgba(107, 82, 50, .14); }
  /* 말풍선 */
  .chat { width: 100%; display: flex; flex-direction: column; gap: 34px; }
  .msg { display: flex; align-items: flex-end; gap: 18px; }
  .msg.user { flex-direction: row-reverse; }
  .msg img { width: 104px; height: 104px; }
  .bubble { position: relative; font-weight: 600; font-size: 46px; line-height: 1.35; padding: 30px 38px; max-width: 640px; }
  .msg.ai .bubble { border-bottom-left-radius: 8px; padding-right: 64px; }
  .msg.user .bubble { border-bottom-right-radius: 8px; background: #2B2F3D; color: #fff; }
  .stamp { position: absolute; right: -26px; top: -26px; width: 96px; height: 96px; border-radius: 48px;
           display: flex; align-items: center; justify-content: center; opacity: 0; }
  .stamp svg { width: 54px; height: 54px; }
  /* 문서 와이어프레임 */
  .doc { position: relative; width: 210px; height: 160px; padding: 26px 24px; }
  .doc .bar { height: 14px; border-radius: 7px; background: #E6DED0; margin-bottom: 14px; }
  .doc .bar.t { width: 55%; background: #CFC5B3; height: 16px; }
  .doc .bar.s { width: 75%; }
  .doc .chunk { position: absolute; left: 20px; right: 20px; top: 92px; height: 34px; border-radius: 8px;
                background: #F6C453; opacity: 0; }
  .grid { display: grid; grid-template-columns: repeat(3, 210px); gap: 30px; }
  .lens { position: absolute; width: 150px; height: 150px; left: 0; top: 0; opacity: 0; z-index: 4; }
  /* 질문 카드 (예시가 장을 건너 이어진다) */
  .q { position: relative; display: flex; align-items: center; gap: 22px; padding: 30px 40px; font-weight: 700; font-size: 50px; }
  .q .badge { width: 66px; height: 66px; border-radius: 33px; background: #2B2F3D; color: #fff; font-size: 38px;
              display: flex; align-items: center; justify-content: center; font-weight: 800; }
  .piece { position: relative; display: flex; align-items: center; gap: 18px; padding: 22px 34px;
           border-radius: 18px; background: #FCEBC4; border: 3px solid #E7A324; font-weight: 700; font-size: 40px; }
  .clip { position: absolute; width: 30px; height: 70px; top: -40px; left: 40px; }
  .arrow { width: 0; height: 0; border-left: 26px solid transparent; border-right: 26px solid transparent;
           border-top: 32px solid #B9A88C; margin: 26px 0; opacity: 0; }
  .ai { display: flex; align-items: center; gap: 18px; padding: 18px 36px 18px 22px; font-weight: 800; font-size: 46px; }
  .ai img { width: 96px; height: 96px; }
  .answer { position: relative; padding: 30px 40px; font-weight: 700; font-size: 48px; border: 4px solid #1E9E6A; }
  .source { margin-top: 22px; font-weight: 600; font-size: 36px; color: #1E7A55; background: #D3F0E2;
            padding: 10px 24px; border-radius: 20px; opacity: 0; }
  /* 단계 목록 */
  .steps { display: flex; flex-direction: column; gap: 30px; width: 100%; align-items: stretch; }
  .row { display: flex; align-items: center; gap: 30px; padding: 26px 40px; }
  .num { width: 86px; height: 86px; border-radius: 43px; color: #fff; font-weight: 800; font-size: 48px;
         display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
  .src { font-weight: 700; font-size: 46px; color: #8A8173; width: 120px; }
  .num.letter { width: 104px; height: 104px; border-radius: 26px; font-size: 64px; font-weight: 900; }
  .ew { width: 300px; line-height: 1.15; }
  .ew .en { font-weight: 800; font-size: 46px; letter-spacing: -0.01em; color: #2B2F3D; }
  .ew .ko { font-weight: 700; font-size: 38px; color: #6F6656; margin-top: 4px; }
  .row:has(.letter) .verb { font-size: 58px; }
  .eq { font-weight: 700; font-size: 46px; color: #8F7E62; }
  .verb { font-weight: 800; font-size: 64px; letter-spacing: -0.02em; }
  .down { align-self: center; width: 0; height: 0; border-left: 20px solid transparent; border-right: 20px solid transparent;
          border-top: 24px solid #B9A88C; margin: -12px 0; opacity: 0; }
  /* 막힘 / 오해 */
  .card { position: relative; display: flex; flex-direction: column; align-items: center; padding: 30px 60px 28px; }
  .card img { width: 170px; height: 170px; }
  .card .label { margin-top: 10px; font-weight: 700; font-size: 50px; }
  .card.big img { width: 230px; height: 230px; }
  .gap { position: relative; height: 150px; width: 10px; display: flex; justify-content: center; }
  .gap .line { position: absolute; top: 0; bottom: 0; border-left: 8px dashed #C9BBA2; }
  .gap .x { position: absolute; top: 33px; width: 84px; height: 84px; border-radius: 42px; background: #E2505A;
            display: flex; align-items: center; justify-content: center; opacity: 0; }
  .gap .x svg, .card .stamp svg { width: 46px; height: 46px; }
  .strike { position: absolute; left: -20px; right: -20px; top: 46%; height: 14px; border-radius: 7px;
            background: #E2505A; transform-origin: left center; opacity: 0; }
  /* 뜻 지도: 뜻이 비슷한 글끼리 가까이 놓이는 좌표 지도 */
  .map { position: relative; width: 820px; height: 820px; border-radius: 36px; overflow: hidden;
         background-color: #FFFEFA;
         background-image: linear-gradient(#EFE6D6 2px, transparent 2px), linear-gradient(90deg, #EFE6D6 2px, transparent 2px);
         background-size: 82px 82px; background-position: -1px -1px; }
  .map svg { position: absolute; inset: 0; width: 100%; height: 100%; }
  .pt { position: absolute; width: 320px; margin-left: -160px; margin-top: -17px; display: flex; flex-direction: column;
        align-items: center; gap: 12px; opacity: 0; z-index: 2; }
  .pt .dot { width: 34px; height: 34px; border-radius: 17px; border: 5px solid #FFFEFA;
             box-shadow: 0 3px 8px rgba(107, 82, 50, .35); }
  .pt .pl { font-weight: 700; font-size: 40px; padding: 8px 22px; border-radius: 16px; text-align: center; line-height: 1.15;
            border: 3px solid transparent; }
  .pt .xy { display: block; font-weight: 600; font-size: 26px; color: #8A8173; letter-spacing: .02em; }
  .pt.qp .dot { width: 44px; height: 44px; border-radius: 22px; }
  .pt.qp { margin-top: -22px; }
  .pt.qp .pl { background: #2B2F3D; color: #fff; }
"""


def esc(s) -> str:
    return html.escape(str(s))


class Scene:
    """장 하나의 HTML과 타임라인을 만든다."""

    def __init__(self, spec: dict, idx: int, total: int, project: Path):
        self.spec, self.idx, self.total, self.project = spec, idx, total, project
        self.cid = f"c{spec['scene_id']}"
        self.p = spec["params"]
        self.step = self.p.get("step")
        self.color = STEP.get(self.step, ACCENT)
        self.js: list[str] = []
        self.root_extra = ""  # 무대 밖(장 전체 좌표)에 두는 요소: 돋보기처럼 무대 위를 가로지르는 것

    def icon(self, name: str) -> str:
        src = ROOT / "assets" / "icons3d" / f"{name}.png"
        if not src.exists():
            src = ROOT / "assets" / "icons" / f"{name}.svg"
        dst = self.project / "assets" / "icons" / src.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, dst)
        return f"assets/icons/{src.name}"

    def id(self, name: str) -> str:
        return f"{self.cid}-{name}"

    # ---- 자주 쓰는 움직임 ----
    def appear(self, sel: str, t: float, y: int = 40):
        self.js.append(f'tl.fromTo("{sel}", {{opacity: 0, y: {y}, scale: .94, filter: "blur(8px)"}}, '
                       f'{{opacity: 1, y: 0, scale: 1, filter: "blur(0px)", duration: .55, ease: "expo.out"}}, {t:.3f});')

    def stamp(self, sel: str, t: float):
        self.js.append(f'tl.fromTo("{sel}", {{opacity: 0, scale: 0, rotation: -20}}, '
                       f'{{opacity: 1, scale: 1, rotation: 0, duration: .45, ease: "back.out(2.4)"}}, {t:.3f});')

    # ---- 무대 종류 ----
    def stage_chat(self, st: dict) -> str:
        out = []
        for i, m in enumerate(st["messages"]):
            who = m["who"]
            av = self.icon("robot" if who == "ai" else "person")
            out.append(f'<div class="msg {who} pop" id="{self.id(f"m{i}")}"><img src="{av}" alt="">'
                       f'<div class="bubble{" paper" if who == "ai" else ""}" id="{self.id(f"b{i}")}">{esc(m["text"])}'
                       f'<div class="stamp" id="{self.id(f"s{i}")}"></div></div></div>')
        return f'<div class="chat">{"".join(out)}</div>'

    def beat_chat(self, a: str, args: dict, t: float):
        i = args.get("index", 0)
        if a == "show":
            self.appear(f'#{self.id(f"m{i}")}', t, 30)
        elif a in ("wrong", "right"):
            col = "#E2505A" if a == "wrong" else "#1E9E6A"
            self.js.append(f'document.getElementById("{self.id(f"s{i}")}").innerHTML = '
                           f'{json.dumps(CROSS if a == "wrong" else CHECK)};')
            self.js.append(f'tl.set("#{self.id(f"s{i}")}", {{backgroundColor: "{col}"}}, 0);')
            self.stamp(f'#{self.id(f"s{i}")}', t)
            if a == "wrong":
                self.js.append(f'tl.to("#{self.id(f"b{i}")}", {{color: "#B04049", duration: .3}}, {t:.3f});')

    def stage_blocked(self, st: dict) -> str:
        f, to = st["from"], st["to"]
        return (f'<div class="card paper pop" id="{self.id("from")}"><img src="{self.icon(f["icon"])}" alt="">'
                f'<div class="label">{esc(f["label"])}</div></div>'
                f'<div class="gap pop" id="{self.id("gap")}"><div class="line"></div>'
                f'<div class="x" id="{self.id("x")}">{CROSS}</div></div>'
                f'<div class="card paper pop" id="{self.id("to")}"><img src="{self.icon(to["icon"])}" alt="">'
                f'<div class="label">{esc(to["label"])}</div></div>')

    def beat_blocked(self, a: str, args: dict, t: float):
        if a in ("show_from", "show_to"):
            self.appear(f'#{self.id(a[5:])}', t)
            if a == "show_from":
                self.js.append(f'tl.fromTo("#{self.id("gap")}", {{opacity: 0, scaleY: 0, transformOrigin: "top center"}}, '
                               f'{{opacity: 1, scaleY: 1, duration: .45, ease: "power3.out"}}, {t + .2:.3f});')
        elif a == "block":
            self.stamp(f'#{self.id("x")}', t)
            self.js.append(f'tl.to("#{self.id("from")}", {{opacity: .45, duration: .4}}, {t + .1:.3f});')

    def stage_steps(self, st: dict) -> str:
        rows = []
        src = st.get("source") or []
        letters, eng = st.get("letters") or [], st.get("english") or []
        for i, verb in enumerate(st["steps"]):
            n = i + 1
            if letters:  # 이름 풀이: 글자 / 영어 원어(첫 글자 강조) + 한국어 뜻 / 공식 동사
                e = eng[i] if eng else ""
                word = (f'<span style="color:{STEP[n]}">{esc(e[:1])}</span>{esc(e[1:])}' if e else "")
                left = (f'<div class="ew"><div class="en">{word}</div><div class="ko">{esc(src[i]) if src else ""}</div></div>'
                        f'<div class="eq">→</div>')
                badge = f'<div class="num letter" style="background:{STEP[n]}">{esc(letters[i])}</div>'
            else:
                left = (f'<div class="src" id="{self.id(f"src{i}")}">{esc(src[i])}</div><div class="eq">=</div>'
                        if src else "")
                badge = f'<div class="num" style="background:{STEP[n]}">{n}</div>'
            rows.append(f'<div class="row paper pop" id="{self.id(f"r{i}")}" style="border-left: 14px solid {STEP[n]}">'
                        f'{badge}{left}<div class="verb" style="color:{STEP[n]}">{esc(verb)}</div></div>')
            if st.get("arrows") and i < len(st["steps"]) - 1:
                rows.append(f'<div class="down" id="{self.id(f"d{i}")}"></div>')
        return f'<div class="steps">{"".join(rows)}</div>'

    def beat_steps(self, a: str, args: dict, t: float):
        i = args.get("index", 0)
        if a == "slots":  # 빈 자리 세 줄이 먼저 깔리고, 말할 때마다 하나씩 채워진다
            self.slots = True
            for k in range(len(self.p["stage"]["steps"])):
                self.js.append(f'tl.fromTo("#{self.id(f"r{k}")}", {{opacity: 0, y: 30}}, '
                               f'{{opacity: .5, y: 0, duration: .4, ease: "expo.out"}}, {t + k * .08:.3f});')
        elif a == "step" and getattr(self, "slots", False):
            self.js.append(f'tl.to("#{self.id(f"r{i}")}", {{opacity: 1, scale: 1.04, duration: .25, ease: "power2.out"}}, {t:.3f});')
            self.js.append(f'tl.to("#{self.id(f"r{i}")}", {{scale: 1, duration: .25, ease: "power2.inOut"}}, {t + .25:.3f});')
        elif a == "step":
            self.js.append(f'tl.fromTo("#{self.id(f"r{i}")}", {{opacity: 0, x: -60, filter: "blur(8px)"}}, '
                           f'{{opacity: 1, x: 0, filter: "blur(0px)", duration: .5, ease: "expo.out"}}, {t:.3f});')
            if i > 0 and self.p["stage"].get("arrows"):
                self.js.append(f'tl.to("#{self.id(f"d{i - 1}")}", {{opacity: 1, duration: .3}}, {t - .15:.3f});')
        elif a == "all":  # 한 줄 정리: 세 줄이 차례로 살짝 튄다
            for k in range(len(self.p["stage"]["steps"])):
                self.js.append(f'tl.to("#{self.id(f"r{k}")}", {{scale: 1.05, duration: .18, yoyo: true, repeat: 1, '
                               f'ease: "power2.out"}}, {t + k * .18:.3f});')

    def stage_search(self, st: dict) -> str:
        n = st.get("docs", 6)
        docs = "".join(f'<div class="doc paper pop" id="{self.id(f"d{i}")}"><div class="bar t"></div><div class="bar"></div>'
                       f'<div class="bar s"></div><div class="chunk" id="{self.id(f"k{i}")}"></div></div>' for i in range(n))
        return (self.qcard(st["query"]) + '<div style="height:60px"></div>'
                f'<div class="grid">{docs}</div>')

    def qcard(self, text: str, extra: str = "") -> str:
        return (f'<div class="q paper pop" id="{self.id("q")}"><div class="badge">Q</div>'
                f'<div>{esc(text)}</div>{extra}</div>')

    def beat_search(self, a: str, args: dict, t: float):
        n, hit = self.p["stage"].get("docs", 6), self.p["stage"].get("hit", 4)
        if not getattr(self, "_lens", False):
            self._lens = True
            self.root_extra += f'<img class="lens" id="{self.id("lens")}" src="{self.icon("search")}" alt="">'
        if a == "query":
            self.appear(f'#{self.id("q")}', t)
        elif a == "docs":
            for i in range(n):
                self.js.append(f'tl.fromTo("#{self.id(f"d{i}")}", {{opacity: 0, y: 30, rotation: {(-3, 2, -1, 3, -2, 1)[i % 6]}}}, '
                               f'{{opacity: 1, y: 0, rotation: {(-2, 1.5, -1, 2, -1.5, 1)[i % 6]}, duration: .45, '
                               f'ease: "expo.out"}}, {t + i * .06:.3f});')
        elif a == "scan":  # 돋보기가 자료를 훑다가 맞는 조각에서 멈춘다
            path = [0, 1, 2, hit] if hit not in (0, 1, 2) else [3, 4, 5, hit]
            self.js.append(f'(function(){{ const P = {json.dumps([self.id(f"d{i}") for i in path])}.map(centerOf);'
                           f' tl.set("#{self.id("lens")}", {{x: P[0].x - 75, y: P[0].y - 75}}, {t:.3f});'
                           f' tl.to("#{self.id("lens")}", {{opacity: 1, duration: .2}}, {t:.3f});'
                           f' P.slice(1).forEach((p, k) => tl.to("#{self.id("lens")}", {{x: p.x - 75, y: p.y - 75, duration: .32,'
                           f' ease: "power2.inOut"}}, {t + .2:.3f} + k * .34)); }})();')
            end = t + .2 + (len(path) - 1) * .34
            miss = self.p["stage"].get("miss")  # 엉뚱한 조각을 찾은 경우: 빨강으로 표시하고 X
            col = "#E2505A" if miss else STEP[1]
            self.js.append(f'tl.to("#{self.id(f"d{hit}")}", {{boxShadow: "0 0 0 8px {col}", scale: 1.08, duration: .3}}, {end:.3f});')
            if miss:
                self.js.append(f'tl.set("#{self.id(f"k{hit}")}", {{backgroundColor: "#F2A0A6"}}, 0);')
            self.js.append(f'tl.fromTo("#{self.id(f"k{hit}")}", {{opacity: 0, scaleX: 0, transformOrigin: "left center"}}, '
                           f'{{opacity: 1, scaleX: 1, duration: .35, ease: "power3.out"}}, {end + .2:.3f});')
            if miss:
                self.root_extra += f'<div class="missx" id="{self.id("missx")}">{CROSS}</div>'
                self.js.append(f'(function(){{ const c = centerOf("{self.id(f"d{hit}")}"); tl.set("#{self.id("missx")}", '
                               f'{{x: c.x - 48, y: c.y - 48}}, 0); }})();')
                self.stamp(f'#{self.id("missx")}', end + .45)
            self.js.append(f'tl.to("#{self.id("lens")}", {{opacity: 0, duration: .25}}, {end + .5:.3f});')

    def stage_attach(self, st: dict) -> str:
        return (f'<div class="piece pop" id="{self.id("piece")}"><span class="clip" id="{self.id("clip")}" '
                f'style="opacity:0">{CLIP}</span>{esc(st["piece"])}</div>'
                '<div style="height:40px"></div>' + self.qcard(st["query"]) +
                f'<div class="arrow" id="{self.id("arr")}"></div>'
                f'<div class="ai paper pop" id="{self.id("ai")}"><img src="{self.icon("robot")}" alt="">AI</div>')

    def beat_attach(self, a: str, args: dict, t: float):
        if a == "query":
            self.appear(f'#{self.id("q")}', t)
        elif a == "piece":
            self.appear(f'#{self.id("piece")}', t, -40)
        elif a == "attach":  # 조각이 질문 카드 위로 내려와 클립으로 붙는다
            self.js.append(f'tl.to("#{self.id("piece")}", {{y: 30, rotation: -3, duration: .45, ease: "back.out(1.6)"}}, {t:.3f});')
            self.js.append(f'tl.to("#{self.id("clip")}", {{opacity: 1, duration: .2}}, {t + .3:.3f});')
        elif a == "send":
            self.js.append(f'tl.to("#{self.id("arr")}", {{opacity: 1, duration: .3}}, {t:.3f});')
            self.appear(f'#{self.id("ai")}', t + .15, 30)

    def stage_answer(self, st: dict) -> str:
        return (self.qcard(st["query"], f'<span class="piece" style="margin-left:14px;font-size:30px;padding:8px 16px;'
                                        f'border-width:2px">{esc(st["piece"])}</span>') +
                f'<div class="arrow" id="{self.id("arr")}"></div>'
                f'<div class="ai paper pop" id="{self.id("ai")}"><img src="{self.icon("robot")}" alt="">AI</div>'
                f'<div class="arrow" id="{self.id("arr2")}"></div>'
                f'<div class="answer paper pop" id="{self.id("ans")}">{esc(st["answer"])}'
                f'<div class="stamp" id="{self.id("ok")}" style="background:#1E9E6A">{CHECK}</div></div>'
                f'<div class="source" id="{self.id("src")}">{esc(st["source"])}</div>')

    def beat_answer(self, a: str, args: dict, t: float):
        if a == "query":
            self.appear(f'#{self.id("q")}', t)
            self.js.append(f'tl.to("#{self.id("arr")}", {{opacity: 1, duration: .3}}, {t + .3:.3f});')
            self.appear(f'#{self.id("ai")}', t + .4, 30)
        elif a == "answer":
            self.js.append(f'tl.to("#{self.id("arr2")}", {{opacity: 1, duration: .3}}, {t:.3f});')
            self.appear(f'#{self.id("ans")}', t + .1, 30)
            self.stamp(f'#{self.id("ok")}', t + .45)
        elif a == "source":
            self.js.append(f'tl.fromTo("#{self.id("src")}", {{opacity: 0, y: -14}}, {{opacity: 1, y: 0, duration: .4, '
                           f'ease: "expo.out"}}, {t:.3f});')

    def stage_myth(self, st: dict) -> str:
        w, r = st["wrong"], st["right"]
        return (f'<div class="card paper pop" id="{self.id("w")}"><img src="{self.icon(w["icon"])}" alt="">'
                f'<div class="label">{esc(w["label"])}</div><div class="strike" id="{self.id("strike")}"></div></div>'
                '<div style="height:70px"></div>'
                f'<div class="card big paper pop" id="{self.id("r")}" style="border:4px solid transparent">'
                f'<img src="{self.icon(r["icon"])}" alt=""><div class="label">{esc(r["label"])}</div>'
                f'<div class="stamp" id="{self.id("ok")}" style="background:#1E9E6A">{CHECK}</div></div>')

    def beat_myth(self, a: str, args: dict, t: float):
        if a == "wrong":
            self.appear(f'#{self.id("w")}', t)
        elif a == "cross":
            self.js.append(f'tl.fromTo("#{self.id("strike")}", {{opacity: 1, scaleX: 0, rotation: -7}}, '
                           f'{{scaleX: 1, rotation: -7, duration: .4, ease: "power3.out"}}, {t:.3f});')
            self.js.append(f'tl.to("#{self.id("w")}", {{opacity: .5, scale: .88, duration: .45}}, {t + .2:.3f});')
        elif a == "right":
            self.appear(f'#{self.id("r")}', t)
        elif a == "check":
            self.stamp(f'#{self.id("ok")}', t)
            self.js.append(f'tl.to("#{self.id("r")}", {{borderColor: "#1E9E6A", duration: .3}}, {t:.3f});')

    def stage_fill(self, st: dict) -> str:
        """빈칸 채우기: 빈칸 있는 문장 + 후보들(그럴듯할수록 막대가 김). AI가 다음 말을 고르는 방식."""
        a, _, b = st["sentence"].partition("___")
        sent = (f'<div class="q paper pop fillq" id="{self.id("sent")}">{esc(a)}'
                f'<span class="blank" id="{self.id("blank")}"><span class="bt" id="{self.id("bt")}"></span></span>{esc(b)}</div>')
        rows = []
        for i, o in enumerate(st["options"]):
            w = 86 if o.get("likely") else 22
            rows.append(f'<div class="opt paper pop" id="{self.id(f"o{i}")}"><div class="ot">{esc(o["text"])}</div>'
                        f'<div class="track"><div class="barf" id="{self.id(f"b{i}")}" style="width:{w}%;background:{self.color}"></div></div></div>')
        return sent + '<div style="height:70px"></div>' + f'<div class="opts">{"".join(rows)}</div>'

    def beat_fill(self, a: str, args: dict, t: float):
        ops = self.p["stage"]["options"]
        if a == "sentence":
            self.appear(f'#{self.id("sent")}', t)
        elif a == "options":
            for i in range(len(ops)):
                self.js.append(f'tl.fromTo("#{self.id(f"o{i}")}", {{opacity: 0, x: 50}}, {{opacity: 1, x: 0, duration: .4, '
                               f'ease: "expo.out"}}, {t + i * .12:.3f});')
                self.js.append(f'tl.fromTo("#{self.id(f"b{i}")}", {{scaleX: 0, transformOrigin: "left center"}}, '
                               f'{{scaleX: 1, duration: .6, ease: "power3.out"}}, {t + .2 + i * .12:.3f});')
        elif a == "pick":  # 고른 후보가 강조되고, 그 말이 빈칸에 들어간다
            i = args.get("index", 0)
            self.js.append(f'document.getElementById("{self.id("bt")}").textContent = {json.dumps(ops[i]["text"])};')
            self.js.append(f'tl.to("#{self.id(f"o{i}")}", {{boxShadow: "0 0 0 6px {self.color}", scale: 1.04, duration: .25}}, {t:.3f});')
            for k in range(len(ops)):
                if k != i:
                    self.js.append(f'tl.to("#{self.id(f"o{k}")}", {{opacity: .4, duration: .3}}, {t:.3f});')
            self.js.append(f'tl.fromTo("#{self.id("bt")}", {{opacity: 0, y: 40, scale: .6}}, {{opacity: 1, y: 0, scale: 1, '
                           f'duration: .45, ease: "back.out(2)"}}, {t + .25:.3f});')

    def stage_split(self, st: dict) -> str:
        """문장 → 토큰 블록. 블록은 쪼개질 때(split) 문장 아래에 생기거나, 이어 쓰기(build)로 하나씩 붙는다.
        alt가 있으면 두 문장을 위아래로 나란히 놓고 조각 수를 비교한다(예: 같은 뜻의 한국어와 영어)."""
        pal = ["#3E7BEA", "#E07A3F", "#1E9E6A", "#B87908", "#8B5CC7", "#2A9DB5", "#D2486B", "#5B7A2E"]
        if st.get("alt"):
            rows = []
            for r, row in (("a", st), ("b", st["alt"])):
                toks = "".join(f'<div class="tok sm" id="{self.id(f"{r}t{i}")}" style="--tc:{pal[i % len(pal)]}">'
                               f'{esc(t.strip())}</div>' for i, t in enumerate(row["tokens"]))
                rows.append(f'<div class="cmp paper pop" id="{self.id(f"{r}row")}"><div class="cl">{esc(row.get("label", ""))}</div>'
                            f'<div class="cs">{esc(row["sentence"])}</div><div class="toks">{toks}</div>'
                            f'<div class="cnt sm" id="{self.id(f"{r}cnt")}">토큰 {len(row["tokens"])}개</div></div>')
            return '<div style="height:40px"></div>'.join(rows)
        blocks = "".join(f'<div class="tok" id="{self.id(f"t{i}")}" style="--tc:{pal[i % len(pal)]}">'
                         f'{esc(t.strip() or "␣")}</div>' for i, t in enumerate(st["tokens"]))
        sent = (f'<div class="q paper pop" id="{self.id("sent")}" style="font-size:58px">{esc(st["sentence"])}</div>'
                if st.get("sentence") else "")
        return (sent + '<div style="height:60px"></div>' + f'<div class="toks" id="{self.id("toks")}">{blocks}</div>'
                f'<div class="cnt" id="{self.id("cnt")}">토큰 {len(st["tokens"])}개</div>')

    def beat_split(self, a: str, args: dict, t: float):
        st = self.p["stage"]
        n = len(st["tokens"])
        if st.get("alt"):  # 두 문장 비교: sentence는 두 줄 등장, split은 위 줄, alt는 아래 줄을 쪼개고 개수 표시
            if a == "sentence":
                self.appear(f'#{self.id("arow")}', t)
                self.appear(f'#{self.id("brow")}', t + .15)
            elif a in ("split", "alt"):
                r, m = ("a", n) if a == "split" else ("b", len(st["alt"]["tokens"]))
                for i in range(m):
                    self.js.append(f'tl.fromTo("#{self.id(f"{r}t{i}")}", {{opacity: 0, y: -40, scale: .6}}, {{opacity: 1, y: 0, '
                                   f'scale: 1, duration: .4, ease: "back.out(1.7)"}}, {t + i * .1:.3f});')
                self.js.append(f'tl.fromTo("#{self.id(f"{r}cnt")}", {{opacity: 0, scale: .5}}, {{opacity: 1, scale: 1, '
                               f'duration: .4, ease: "back.out(2)"}}, {t + m * .1 + .2:.3f});')
            elif a == "count":  # 조각이 더 많은 쪽 개수를 강조
                self.js.append(f'tl.to("#{self.id("acnt")}", {{scale: 1.25, backgroundColor: "#E2505A", duration: .3}}, {t:.3f});')
            return
        if a == "sentence":
            self.appear(f'#{self.id("sent")}', t)
        elif a == "split":  # 문장 자리에서 조각들이 떨어져 나와 자리를 잡는다
            for i in range(n):
                self.js.append(f'tl.fromTo("#{self.id(f"t{i}")}", {{opacity: 0, y: -110, scale: .6}}, {{opacity: 1, y: 0, scale: 1, '
                               f'duration: .45, ease: "back.out(1.7)"}}, {t + i * .12:.3f});')
        elif a == "build":  # 답을 쓸 때: 조각이 하나씩 이어 붙는다
            for i in range(n):
                self.js.append(f'tl.fromTo("#{self.id(f"t{i}")}", {{opacity: 0, x: 60}}, {{opacity: 1, x: 0, duration: .3, '
                               f'ease: "expo.out"}}, {t + i * .32:.3f});')
        elif a == "count":
            self.js.append(f'tl.fromTo("#{self.id("cnt")}", {{opacity: 0, scale: .5}}, {{opacity: 1, scale: 1, duration: .45, '
                           f'ease: "back.out(2)"}}, {t:.3f});')
        elif a == "highlight":
            i = args.get("index", 0)
            self.js.append(f'tl.to("#{self.id(f"t{i}")}", {{scale: 1.2, duration: .2, yoyo: true, repeat: 1}}, {t:.3f});')

    # ---- 뜻 지도 ----
    MAP, MAP_PAD = 820, 130  # 지도 한 변(px), 가장자리 여백(글자가 지도 밖으로 나가지 않게)

    def _xy(self, pt: dict) -> tuple[float, float]:
        """x, y(-1~1, 위가 +) → 지도 안 픽셀 좌표."""
        span = self.MAP - 2 * self.MAP_PAD
        return (round(self.MAP_PAD + (pt["x"] + 1) / 2 * span, 1), round(self.MAP_PAD + (1 - pt["y"]) / 2 * span, 1))

    def stage_map(self, st: dict) -> str:
        """뜻 지도: 글(점)이 뜻에 따라 좌표에 놓이고, 뜻이 비슷한 글끼리 가까이 모인다.
        질문 점(query)을 놓고 가까운 글은 실선으로 잇고(near), 먼 글은 점선으로 잇고 흐리게 한다(far)."""
        pts, q = st["points"], st.get("query")
        col, soft = self.color, STEP_SOFT.get(self.step, "#FCE3E5")
        svg = []
        # 묶음(cluster)은 동작 인자로 정해지므로 미리 타원을 만들어 둔다
        clusters = [b["args"].get("indices") or [] for b in self.spec.get("beats", []) if b["action"] == "cluster"]
        self._clusters = []
        for n, idx in enumerate(clusters):
            xs, ys = zip(*(self._xy(pts[i]) for i in idx))
            cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
            rx, ry = (max(xs) - min(xs)) / 2 + 150, (max(ys) - min(ys)) / 2 + 95
            self._clusters.append((cx, cy, rx, ry))
            svg.append(f'<ellipse id="{self.id(f"cl{n}")}" cx="{cx}" cy="{cy + 20}" rx="0" ry="0" fill="{soft}" '
                       f'stroke="{col}" stroke-width="4" stroke-dasharray="12 12" opacity="0"/>')
        if q:  # 질문에서 각 글까지 잇는 선(처음엔 길이 0)
            qx, qy = self._xy(q)
            for i, p in enumerate(pts):
                svg.append(f'<line id="{self.id(f"ln{i}")}" x1="{qx}" y1="{qy}" x2="{qx}" y2="{qy}" stroke-linecap="round"/>')
        coords = st.get("coords")
        # place/places 동작이 없는 장(앞 장에서 이어지는 지도)은 글이 처음부터 놓여 있다
        shown = "" if any(b["action"] in ("place", "places") for b in self.spec.get("beats", [])) else ";opacity:1"
        out = []
        for i, p in enumerate(pts):
            x, y = self._xy(p)
            xy = (f'<span class="xy">[{p["x"]:.2f}, {p["y"]:.2f}, …]</span>' if coords else "")
            out.append(f'<div class="pt" id="{self.id(f"p{i}")}" style="left:{x}px;top:{y}px{shown}">'
                       f'<div class="dot" id="{self.id(f"dot{i}")}" style="background:{col}"></div>'
                       f'<div class="pl paper" id="{self.id(f"pl{i}")}">{esc(p["label"])}{xy}</div></div>')
        if q:
            x, y = self._xy(q)
            out.append(f'<div class="pt qp" id="{self.id("qp")}" style="left:{x}px;top:{y}px">'
                       f'<div class="dot" style="background:#2B2F3D"></div><div class="pl">{esc(q["label"])}</div></div>')
        pop = " pop" if any(b["action"] == "map" for b in self.spec.get("beats", [])) else ""  # map 동작이 없으면 처음부터 보인다
        return (f'<div class="map paper{pop}" id="{self.id("map")}"><svg viewBox="0 0 {self.MAP} {self.MAP}">{"".join(svg)}</svg>'
                f'{"".join(out)}</div>')

    def beat_map(self, a: str, args: dict, t: float):
        st = self.p["stage"]
        pts = st["points"]
        if a == "map":
            self.appear(f'#{self.id("map")}', t)
        elif a in ("place", "places"):  # 점이 위에서 떨어져 자기 좌표에 꽂힌다
            idx = [args.get("index", 0)] if a == "place" else range(len(pts))
            for k, i in enumerate(idx):
                self.js.append(f'tl.fromTo("#{self.id(f"p{i}")}", {{opacity: 0, y: -70, scale: .6}}, {{opacity: 1, y: 0, scale: 1, '
                               f'duration: .45, ease: "back.out(1.8)"}}, {t + k * .14:.3f});')
        elif a == "query":
            self.js.append(f'tl.fromTo("#{self.id("qp")}", {{opacity: 0, scale: 0, rotation: -12}}, {{opacity: 1, scale: 1, '
                           f'rotation: 0, duration: .5, ease: "back.out(2.2)"}}, {t:.3f});')
        elif a in ("near", "far"):  # 질문에서 그 글까지 선이 뻗는다. 가까우면 실선+강조, 멀면 점선+흐리게
            i = args.get("index", 0)
            x, y = self._xy(pts[i])
            ln = f"#{self.id(f'ln{i}')}"
            if a == "near":
                self.js.append(f'tl.set("{ln}", {{attr: {{stroke: "{self.color}", "stroke-width": 9}}}}, 0);')
            else:
                self.js.append(f'tl.set("{ln}", {{attr: {{stroke: "#B9A88C", "stroke-width": 6, "stroke-dasharray": "4 16"}}}}, 0);')
            self.js.append(f'tl.to("{ln}", {{attr: {{x2: {x}, y2: {y}}}, duration: .5, ease: "power3.out"}}, {t:.3f});')
            if a == "near":
                self.js.append(f'tl.to("#{self.id(f"dot{i}")}", {{scale: 1.5, duration: .22, yoyo: true, repeat: 1}}, {t + .45:.3f});')
                self.js.append(f'tl.to("#{self.id(f"pl{i}")}", {{borderColor: "{self.color}", scale: 1.08, duration: .3}}, {t + .45:.3f});')
            else:
                self.js.append(f'tl.to("#{self.id(f"p{i}")}", {{opacity: .4, duration: .35}}, {t + .4:.3f});')
        elif a == "cluster":  # 뜻이 비슷한 글들을 감싸는 동네가 번진다
            n = self._cl_n = getattr(self, "_cl_n", -1) + 1
            cx, cy, rx, ry = self._clusters[n]
            self.js.append(f'tl.fromTo("#{self.id(f"cl{n}")}", {{attr: {{rx: 0, ry: 0}}, opacity: 0}}, '
                           f'{{attr: {{rx: {rx}, ry: {ry}}}, opacity: .9, duration: .6, ease: "expo.out"}}, {t:.3f});')

    # ---- 핵심어: 무대 가운데에 크게 떴다가 무대 위쪽 작은 칩으로 남는다 ----
    def keyword(self, text: str, t: float, n: int) -> str:
        kid = self.id(f"kw{n}")
        self.root_extra += (f'<div class="kw" id="{kid}"><span class="kwt" style="--c:{self.color}">{esc(text)}</span></div>')
        self.js.append(f'tl.fromTo("#{kid}", {{opacity: 0, scale: .4, y: 0}}, {{opacity: 1, scale: 1, duration: .5, ease: "back.out(1.8)"}}, {t:.3f});')
        self.js.append(f'tl.fromTo("#{self.id("stage")}", {{opacity: 1}}, {{opacity: .15, duration: .25}}, {t:.3f});')
        # 1.1초 머문 뒤 작아지며 무대 위쪽으로 올라가 칩이 되고, 무대가 다시 선명해진다
        self.js.append(f'tl.to("#{kid}", {{scale: .42, y: -520, duration: .45, ease: "power3.inOut"}}, {t + 1.1:.3f});')
        self.js.append(f'tl.to("#{self.id("stage")}", {{opacity: 1, duration: .3}}, {t + 1.2:.3f});')
        return f"#{kid}"

    # ---- 장 전체 ----
    def build(self) -> str:
        st = self.p["stage"]
        kind = st["kind"]
        stage_html = getattr(self, f"stage_{kind}")(st)
        kw = []
        for b in sorted(self.spec.get("beats", []), key=lambda b: b.get("at_sec") or 0):
            t = round(b.get("at_sec") or 0, 3)
            if b["action"] == "keyword":  # 모든 무대 공통: 핵심어 띄우기
                kw.append(self.keyword(b["args"]["text"], t, len(kw)))
                continue
            getattr(self, f"beat_{kind}")(b["action"], b.get("args", {}), t)
        dur = self.spec["duration_sec"]
        fade = f'["#{self.id("stage")}"{"".join(f", {k!r}" for k in kw)}]'
        return f"""<template>
  <style>{CSS}</style>
  <div id="root" data-composition-id="{self.cid}" data-width="{W}" data-height="{H}">
    <div class="stage" id="{self.id("stage")}">{stage_html}</div>
    {self.root_extra}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    function centerOf(id) {{
      const r = document.getElementById(id).getBoundingClientRect();
      const o = document.querySelector('[data-composition-id="{self.cid}"]').getBoundingClientRect();
      return {{ x: r.left - o.left + r.width / 2, y: r.top - o.top + r.height / 2 }};
    }}
    // 장에는 제목, 꼬리표, 진행 표시를 두지 않는다. 화면은 무대 하나
    {chr(10).join("    " + s for s in self.js).strip()}
    // 장 끝: 무대가 짧게 흐려지며 다음 장으로
    tl.to({fade}, {{opacity: 0, filter: "blur(10px)", duration: .2, ease: "power3.in"}}, {dur - .22:.3f});
    window.__timelines["{self.cid}"] = tl;
  </script>
</template>
"""


def font_faces() -> str:
    return "\n      ".join(
        f"@font-face {{ font-family: 'Pretendard'; font-weight: {w}; src: url('assets/fonts/Pretendard-{n}.otf') format('opentype'); }}"
        for w, n in ((400, "Regular"), (600, "SemiBold"), (700, "Bold"), (800, "ExtraBold")))


def build_project(specs: list[dict], audio: dict[int, dict], out: Path) -> float:
    """장면 명세와 음성으로 HyperFrames 프로젝트를 만든다. 전체 길이(초)를 돌려준다."""
    out = Path(out)
    if out.exists():
        shutil.rmtree(out / "compositions", ignore_errors=True)
    (out / "compositions").mkdir(parents=True, exist_ok=True)
    for d in ("fonts", "vendor", "audio", "textures"):
        (out / "assets" / d).mkdir(parents=True, exist_ok=True)
    for f in ("Regular", "SemiBold", "Bold", "ExtraBold"):
        shutil.copy(ROOT / "assets" / "fonts" / f"Pretendard-{f}.otf", out / "assets" / "fonts")
    shutil.copy(HF / "node_modules/hyperframes/dist/vendor/npm/gsap@3.15.0/dist/gsap.min.js", out / "assets" / "vendor")
    (out / "assets" / "textures" / "paper-grain.svg").write_text(GRAIN_SVG, encoding="utf-8")
    (out / "assets" / "textures" / "paper-fiber.svg").write_text(FIBER_SVG, encoding="utf-8")

    hosts, audios, t = [], [], 0.0
    for i, spec in enumerate(specs, 1):
        sc = Scene(spec, i, len(specs), out)
        (out / "compositions" / f"{sc.cid}.html").write_text(sc.build(), encoding="utf-8")
        d = round(spec["duration_sec"], 3)
        hosts.append(f'<div id="{sc.cid}" class="clip" data-composition-id="{sc.cid}" data-composition-src="compositions/{sc.cid}.html" '
                     f'data-start="{t:.3f}" data-duration="{d}" data-track-index="1" data-track-kind="graphics" '
                     f'data-width="{W}" data-height="{H}" style="z-index:2"></div>')
        mp3 = Path(audio[spec["scene_id"]]["path"])
        shutil.copy(mp3, out / "assets" / "audio" / mp3.name)
        audios.append(f'<audio id="vo{spec["scene_id"]}" class="clip" src="assets/audio/{mp3.name}" data-start="{t:.3f}" '
                      f'data-duration="{d}" data-track-index="2" data-volume="1"></audio>')
        t += d
    nl = "\n      "
    index = f"""<!doctype html>
<html lang="ko">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width={W}, height={H}" />
    <script src="assets/vendor/gsap.min.js"></script>
    <style>
      {font_faces()}
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: {W}px; height: {H}px; overflow: hidden; background: #F1E7D6; }}
      #root {{ position: relative; width: 100%; height: 100%; }}
      /* 종이 배경은 영상 내내 그대로 (장이 바뀌어도 바탕은 끊기지 않는다) */
      .bg {{ position: absolute; inset: 0; z-index: 0; background: linear-gradient(180deg, #F8F1E4 0%, #F1E7D6 100%); }}
      .fiber {{ position: absolute; inset: 0; z-index: 0; background-image: url('assets/textures/paper-fiber.svg');
               background-size: 1080px 1080px; opacity: .22; mix-blend-mode: multiply; }}
      .grain {{ position: absolute; inset: 0; z-index: 0; background-image: url('assets/textures/paper-grain.svg');
               background-size: 540px 540px; opacity: .55; mix-blend-mode: multiply; }}
      .vignette {{ position: absolute; inset: 0; z-index: 1;
                  background: radial-gradient(130% 90% at 50% 40%, rgba(0,0,0,0) 55%, rgba(120, 92, 55, .20) 100%); }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{t:.3f}" data-width="{W}" data-height="{H}">
      <div class="bg"></div><div class="fiber"></div><div class="grain"></div><div class="vignette"></div>
      {nl.join(hosts)}
      {nl.join(audios)}
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
"""
    (out / "index.html").write_text(index, encoding="utf-8")
    (out / "meta.json").write_text(json.dumps({"id": out.name, "name": out.name}), encoding="utf-8")
    return t


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    job = Path(a.job)
    specs = json.loads((job / "specs.json").read_text(encoding="utf-8"))
    audio = {x["scene_id"]: x for x in json.loads((job / "audio.json").read_text(encoding="utf-8"))}
    t = build_project(specs, audio, Path(a.out))
    print("만든 프로젝트:", a.out, f"({t:.2f}s, 장 {len(specs)}개)")


if __name__ == "__main__":
    main()
