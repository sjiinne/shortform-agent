"""장면 명세(JSON) → HyperFrames 프로젝트(HTML) 생성기. 시범 적용용.

배치는 CSS(flex)가 정하고, 이 파일은 명세의 의미(관계, 배우, 비트)를 HTML 구조와 GSAP 타임라인으로 옮긴다.
지원: IconStage의 pipeline(전달 transfer)·before_after(정정 correction) 구도, 동작 appear/send/swap/cross/check/highlight/focus.

실행: uv run python render-html/build.py <job_dir> <scene_id>... [--out render-html/rag-pilot]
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

THEME_CSS = """
  #root { position: absolute; inset: 0; font-family: 'Pretendard', sans-serif; color: var(--ink);
          --ink: #1D2130; --muted: #8A8F9E; --accent: #2F6BF2; --good: #1FA971; --bad: #E5484D;
          --card: #FFFFFF; --edge: #ECE5D8; }
  /* 종이 질감: 따뜻한 종이색 + 잔 입자(grain) + 결(fiber) + 가장자리 그늘(vignette). 무늬는 SVG 노이즈라 매 프레임 같다 */
  .bg { position: absolute; inset: 0; background: linear-gradient(180deg, #F8F1E4 0%, #F1E7D6 100%); }
  .grain { position: absolute; inset: 0; background-image: url('assets/textures/paper-grain.svg');
           background-size: 540px 540px; opacity: .55; mix-blend-mode: multiply; }
  .fiber { position: absolute; inset: 0; background-image: url('assets/textures/paper-fiber.svg');
           background-size: 1080px 1080px; opacity: .22; mix-blend-mode: multiply; }
  .vignette { position: absolute; inset: 0;
              background: radial-gradient(130% 90% at 50% 40%, rgba(0,0,0,0) 55%, rgba(120, 92, 55, .20) 100%); }
  /* 쇼츠 화면에서 글자와 주요 요소가 들어갈 띠: 위 168px(상태바)부터 아래 1330px(설명·버튼 시작)까지 */
  /* 자막은 화면 아래(1510px 근처)에 고정. 본문은 1330px에서 끝낸다 */
  .band { position: absolute; left: 80px; right: 140px; top: 190px; height: 1140px;
          display: flex; flex-direction: column; align-items: center; }
  .title { font-weight: 800; font-size: 78px; letter-spacing: -0.02em; line-height: 1.1; text-align: center; }
  /* 형광펜으로 그은 듯한 밑줄 */
  .title .hl { padding: 0 14px; background: linear-gradient(176deg, transparent 56%, rgba(255, 205, 80, .85) 56%,
               rgba(255, 196, 64, .85) 86%, transparent 86%); }
  .stage { flex: 1; min-height: 0; width: 100%; margin-top: 40px; display: flex; flex-direction: column; align-items: center;
           justify-content: center; gap: 0; }
  .tilt { position: relative; flex-shrink: 0; }
  .tilt.minor { transform: rotate(-2.5deg); }
  .tilt.hero { transform: rotate(1.5deg); }
  /* 주인공 뒤에 깔리는 색종이 조각 */
  .blob { position: absolute; inset: -46px -70px; border-radius: 46% 54% 58% 42% / 52% 44% 56% 48%;
          background: #DCE6FF; opacity: 0; }
  .blob.good { background: #D5F0E1; }
  .card { position: relative; background: #FFFEFA; border-radius: 30px;
          box-shadow: 0 3px 0 rgba(120, 92, 55, .10), 0 16px 0 -8px rgba(160, 128, 84, .22), 0 30px 46px rgba(107, 82, 50, .16);
          display: flex; flex-direction: column; align-items: center; padding: 36px 64px 34px; }
  .card, .link { opacity: 0; }  /* 등장 전에는 안 보인다(appear 비트에서 나타남) */
  .tape { position: absolute; top: -26px; left: 50%; width: 170px; height: 50px; margin-left: -85px;
          background: rgba(255, 222, 140, .78); transform: rotate(-5deg); box-shadow: 0 2px 4px rgba(120, 92, 55, .12); }
  .card .face { display: flex; flex-direction: column; align-items: center; }
  .card img { display: block; }
  .card .label { margin-top: 14px; font-weight: 700; font-size: 52px; letter-spacing: -0.02em; white-space: nowrap; }
  .card { min-width: 380px; }
  .card.minor img { width: 190px; height: 190px; }
  .card.hero img { width: 290px; height: 290px; }
  .card, .link { flex-shrink: 0; }
  .card.hero { min-width: 470px; }
  .card.hero .label { font-size: 66px; }
  .face.alt { position: absolute; left: 0; right: 0; top: 36px; opacity: 0; }
  .link { position: relative; z-index: 3; width: 12px; height: 130px; display: flex; justify-content: center; }
  .link .track { position: absolute; top: 0; bottom: 34px; width: 0; border-left: 8px dashed #B9A88C; }
  .link .head { position: absolute; bottom: 0; width: 0; height: 0; border-left: 26px solid transparent;
                border-right: 26px solid transparent; border-top: 30px solid var(--accent); }
  .badge { position: absolute; right: -30px; top: -30px; width: 104px; height: 104px; border-radius: 52px;
           background: var(--good); box-shadow: 0 10px 24px rgba(31, 169, 113, .35);
           display: flex; align-items: center; justify-content: center; opacity: 0; }
  .strike { position: absolute; left: -24px; right: -24px; top: 50%; height: 14px; border-radius: 7px;
            background: var(--bad); transform-origin: left center; opacity: 0; }
  .ring { position: absolute; inset: -18px; border-radius: 44px; border: 8px solid var(--accent); opacity: 0; }
  .token { position: absolute; width: 130px; height: 130px; left: 0; top: 0; opacity: 0; z-index: 5; }
"""

# 종이 입자: 고운 노이즈를 종이색 쪽으로 물들인다
GRAIN_SVG = ("<svg xmlns='http://www.w3.org/2000/svg' width='540' height='540'>"
             "<filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='3' seed='7' "
             "stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 .42  0 0 0 0 .34  0 0 0 0 .22  0 0 0 .38 0'/>"
             "</filter><rect width='100%' height='100%' filter='url(#n)'/></svg>")
# 종이 결: 가로로 길게 늘어진 낮은 주파수 노이즈
FIBER_SVG = ("<svg xmlns='http://www.w3.org/2000/svg' width='1080' height='1080'>"
             "<filter id='f'><feTurbulence type='fractalNoise' baseFrequency='.012 .32' numOctaves='3' seed='3' "
             "stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 .5  0 0 0 0 .4  0 0 0 0 .27  0 0 0 .5 -.12'/>"
             "</filter><rect width='100%' height='100%' filter='url(#f)'/></svg>")

CHECK_SVG = ('<svg width="56" height="56" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="3.4" '
             'stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>')


def icon_src(name: str, project: Path) -> str:
    """3D 아이콘을 프로젝트 assets로 복사하고 경로를 돌려준다."""
    src = ROOT / "assets" / "icons3d" / f"{name}.png"
    if not src.exists():
        src = ROOT / "assets" / "icons" / f"{name}.svg"
    dst = project / "assets" / "icons" / src.name
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(src, dst)
    return f"assets/icons/{src.name}"


def esc(s: str) -> str:
    return html.escape(str(s))


def build_scene(spec: dict, project: Path) -> tuple[str, str]:
    sid = spec["scene_id"]
    cid = f"s{sid}"
    p = spec["params"]
    layout = p.get("layout")
    actors = p["actors"]
    beats = sorted(spec.get("beats", []), key=lambda b: b.get("at_sec") or 0)
    if spec["template"] != "IconStage" or layout not in ("pipeline", "before_after") or len(actors) != 2:
        raise SystemExit(f"장면 {sid}: 시범 생성기는 IconStage pipeline/before_after(배우 2명)만 지원합니다")

    swaps = {b["args"]["id"]: b["args"] for b in beats if b["action"] == "swap"}
    # 받는 쪽(아래)이 주인공: 전달은 받는 쪽, 정정은 맞는 쪽이 장면의 핵심
    roles = {actors[0]["id"]: "minor", actors[1]["id"]: "hero"}

    def card(a: dict) -> str:
        aid = a["id"]
        alt = ""
        if aid in swaps:
            sw = swaps[aid]
            alt = (f'<div class="face alt" id="{cid}-{aid}-alt"><img src="{icon_src(sw["icon"], project)}" alt="">'
                   f'<div class="label">{esc(sw.get("label") or a.get("label", ""))}</div></div>')
        role = roles[aid]
        blob = (f'<div class="blob{" good" if layout == "before_after" else ""}" id="{cid}-{aid}-blob"></div>'
                if role == "hero" else "")
        tape = '<div class="tape"></div>' if role == "minor" else ""
        return (f'<div class="tilt {role}">{blob}<div class="card {role}" id="{cid}-{aid}">{tape}'
                f'<div class="face" id="{cid}-{aid}-face"><img src="{icon_src(a["icon"], project)}" alt="">'
                f'<div class="label">{esc(a.get("label", ""))}</div></div>{alt}'
                f'<div class="strike" id="{cid}-{aid}-strike"></div>'
                f'<div class="ring" id="{cid}-{aid}-ring"></div>'
                f'<div class="badge" id="{cid}-{aid}-badge">{CHECK_SVG}</div></div></div>')

    a0, a1 = actors
    link = f'<div class="link" id="{cid}-link"><div class="track"></div><div class="head"></div></div>'
    tokens = "".join(
        f'<img class="token" id="{cid}-tok{i}" src="{icon_src(b["args"].get("icon", "document"), project)}" alt="">'
        for i, b in enumerate([b for b in beats if b["action"] == "send"]))

    # ---- 타임라인: 비트 시각(at_sec)에 동작을 놓는다 ----
    js = []
    first_seen = {}
    for b in beats:
        if b["action"] == "appear":
            first_seen.setdefault(b["args"]["id"], b["at_sec"] or 0)
    tok_i = 0
    for b in beats:
        t = round(b.get("at_sec") or 0, 3)
        a, args = b["action"], b.get("args", {})
        sel = f'#{cid}-{args.get("id")}'
        if a == "appear":
            js.append(f'tl.fromTo("{sel}", {{opacity: 0, y: 60, scale: .92, filter: "blur(10px)"}}, '
                      f'{{opacity: 1, y: 0, scale: 1, filter: "blur(0px)", duration: .7, ease: "expo.out"}}, {t});')
            if roles[args["id"]] == "hero":  # 주인공 뒤 색종이가 살짝 늦게 깔린다
                js.append(f'tl.fromTo("{sel}-blob", {{opacity: 0, scale: .7, rotation: -10}}, '
                          f'{{opacity: 1, scale: 1, rotation: 0, duration: .8, ease: "expo.out"}}, {t + .12});')
            # 두 배우가 모두 보이면 연결선이 자라난다
            other = a1["id"] if args["id"] == a0["id"] else a0["id"]
            if other in first_seen and first_seen[other] <= t:
                js.append(f'tl.fromTo("#{cid}-link", {{opacity: 0, scaleY: 0, transformOrigin: "top center"}}, '
                          f'{{opacity: 1, scaleY: 1, duration: .5, ease: "power3.out"}}, {t + .25});')
        elif a == "send":
            tok = f"#{cid}-tok{tok_i}"
            tok_i += 1
            js.append(f'(function(){{ const f = centerOf("#{cid}-{args["from"]}"), g = centerOf("#{cid}-{args["to"]}");'
                      f' tl.fromTo("{tok}", {{opacity: 0, x: f.x, y: f.y, scale: .6}}, '
                      f'{{opacity: 1, scale: 1, duration: .25, ease: "power2.out"}}, {t});'
                      f' tl.to("{tok}", {{y: g.y, x: g.x, duration: .75, ease: "power2.inOut"}}, {t + .2});'
                      f' tl.to("{tok}", {{opacity: 0, scale: .4, duration: .2, ease: "power3.in"}}, {t + .9});'
                      f' tl.to("#{cid}-{args["to"]}", {{scale: 1.05, duration: .18, yoyo: true, repeat: 1,'
                      f' ease: "power2.out"}}, {t + .9}); }})();')
        elif a == "swap":
            js.append(f'tl.to("{sel}-face", {{opacity: 0, rotationY: 90, duration: .25, ease: "power3.in"}}, {t});')
            js.append(f'tl.fromTo("{sel}-alt", {{opacity: 0, rotationY: -90}}, '
                      f'{{opacity: 1, rotationY: 0, duration: .4, ease: "back.out(1.6)"}}, {t + .25});')
        elif a == "cross":
            js.append(f'tl.fromTo("{sel}-strike", {{opacity: 1, scaleX: 0, rotation: -8}}, '
                      f'{{scaleX: 1, rotation: -8, duration: .4, ease: "power3.out"}}, {t});')
            js.append(f'tl.to("{sel}-face", {{opacity: .38, duration: .4, ease: "power2.out"}}, {t + .1});')
            js.append(f'tl.to("{sel}", {{scale: .9, duration: .5, ease: "power3.out"}}, {t + .1});')
        elif a == "check":
            js.append(f'tl.fromTo("{sel}-badge", {{opacity: 0, scale: 0}}, '
                      f'{{opacity: 1, scale: 1, duration: .5, ease: "back.out(2.2)"}}, {t});')
            js.append(f'tl.to("{sel}", {{borderColor: "#1FA971", duration: .3}}, {t});')
        elif a == "highlight":
            js.append(f'tl.fromTo("{sel}-ring", {{opacity: 0, scale: .94}}, '
                      f'{{opacity: 1, scale: 1, duration: .35, ease: "power3.out"}}, {t});')
            js.append(f'tl.to("{sel}-ring", {{opacity: 0, scale: 1.06, duration: .45, ease: "power2.in"}}, {t + .9});')
        elif a == "focus":
            for x in (a0, a1):
                op = 1 if args.get("id") in ("all", x["id"]) else .35
                js.append(f'tl.to("#{cid}-{x["id"]}-face", {{opacity: {op}, duration: .35}}, {t});')
    dur = spec["duration_sec"]
    # 장면 끝: 짧게 흐려지며 사라진다(다음 장면과 이어지게)
    js.append(f'tl.to("#{cid}-stage", {{opacity: 0, filter: "blur(8px)", duration: .25, ease: "power3.in"}}, {dur - .28:.3f});')

    body = f"""<template>
  <style>{THEME_CSS}</style>
  <div id="root" data-composition-id="{cid}" data-width="{W}" data-height="{H}">
    <div class="bg"></div><div class="fiber"></div><div class="grain"></div><div class="vignette"></div>
    <div class="band" id="{cid}-band">
      <div class="title" id="{cid}-title"><span class="hl">{esc(p.get("title", ""))}</span></div>
      <div class="stage" id="{cid}-stage">
        {card(a0)}
        {link}
        {card(a1)}
      </div>
    </div>
    {tokens}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    const rootBox = () => document.querySelector('[data-composition-id="{cid}"]').getBoundingClientRect();
    function centerOf(sel) {{
      const r = document.querySelector(sel).getBoundingClientRect(), o = rootBox();
      return {{ x: r.left - o.left + r.width / 2 - 65, y: r.top - o.top + r.height / 2 - 65 }};
    }}
    tl.set("#{cid}-title", {{opacity: 1}}, 0);  // 제목은 첫 프레임부터 보인다(썸네일)
    {chr(10).join("    " + s for s in js).strip()}
    window.__timelines["{cid}"] = tl;
  </script>
</template>
"""
    return cid, body


def font_faces() -> str:
    faces = []
    for weight, name in ((400, "Regular"), (600, "SemiBold"), (700, "Bold"), (800, "ExtraBold")):
        faces.append(f"@font-face {{ font-family: 'Pretendard'; font-weight: {weight}; "
                     f"src: url('assets/fonts/Pretendard-{name}.otf') format('opentype'); }}")
    return "\n      ".join(faces)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("scenes", nargs="+", type=int)
    ap.add_argument("--out", default=str(HF / "rag-pilot"))
    a = ap.parse_args()
    job, out = Path(a.job), Path(a.out)
    specs = {s["scene_id"]: s for s in json.loads((job / "specs.json").read_text(encoding="utf-8"))}
    audio = {x["scene_id"]: x for x in json.loads((job / "audio.json").read_text(encoding="utf-8"))}
    (out / "compositions").mkdir(parents=True, exist_ok=True)
    for d in ("fonts", "vendor", "audio"):
        (out / "assets" / d).mkdir(parents=True, exist_ok=True)
    for f in ("Pretendard-Regular.otf", "Pretendard-SemiBold.otf", "Pretendard-Bold.otf", "Pretendard-ExtraBold.otf"):
        shutil.copy(ROOT / "assets" / "fonts" / f, out / "assets" / "fonts" / f)
    tex = out / "assets" / "textures"
    tex.mkdir(parents=True, exist_ok=True)
    (tex / "paper-grain.svg").write_text(GRAIN_SVG, encoding="utf-8")
    (tex / "paper-fiber.svg").write_text(FIBER_SVG, encoding="utf-8")
    shutil.copy(HF / "node_modules/hyperframes/dist/vendor/npm/gsap@3.15.0/dist/gsap.min.js",
                out / "assets" / "vendor" / "gsap.min.js")

    hosts, audios, t = [], [], 0.0
    for sid in a.scenes:
        spec = specs[sid]
        cid, body = build_scene(spec, out)
        (out / "compositions" / f"{cid}.html").write_text(body, encoding="utf-8")
        d = round(spec["duration_sec"], 3)
        hosts.append(f'<div id="{cid}" class="clip" data-composition-id="{cid}" data-composition-src="compositions/{cid}.html" '
                     f'data-start="{t:.3f}" data-duration="{d}" data-track-index="1" data-track-kind="graphics" '
                     f'data-width="{W}" data-height="{H}"></div>')
        mp3 = Path(audio[sid]["path"])
        shutil.copy(mp3, out / "assets" / "audio" / mp3.name)
        audios.append(f'<audio id="vo{sid}" class="clip" src="assets/audio/{mp3.name}" data-start="{t:.3f}" '
                      f'data-duration="{d}" data-track-index="2" data-volume="1"></audio>')
        t += d
    index = f"""<!doctype html>
<html lang="ko">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width={W}, height={H}" />
    <script src="assets/vendor/gsap.min.js"></script>
    <style>
      {font_faces()}
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: {W}px; height: {H}px; overflow: hidden; background: #F3EDE2; }}
      #root {{ position: relative; width: 100%; height: 100%; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{t:.3f}" data-width="{W}" data-height="{H}">
      {chr(10).join("      " + h for h in hosts).strip()}
      {chr(10).join("      " + x for x in audios).strip()}
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
"""
    (out / "index.html").write_text(index, encoding="utf-8")
    (out / "meta.json").write_text(json.dumps({"id": "rag-pilot", "name": "rag-pilot"}), encoding="utf-8")
    print("만든 프로젝트:", out, f"({t:.2f}s)")


if __name__ == "__main__":
    main()
