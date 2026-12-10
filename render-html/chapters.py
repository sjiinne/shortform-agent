"""Chapter 템플릿: 장면 명세(JSON) → HyperFrames 프로젝트(HTML).

참고 영상 세 편에서 가져온 공식 (사람 검토로 바꾼 것 포함)
- 장마다 제목, 꼬리표, 진행 표시를 두지 않는다. 화면은 무대 하나이고 말하는 순간 하나씩 쌓인다
- 핵심어(개념 이름)는 keyword 동작으로 무대 가운데에 크게 띄웠다가 작은 칩으로 남긴다
- 배경은 영상 내내 그대로, 예시 하나(같은 질문 카드)가 장을 건너 이어진다
- 외우기 공식의 단계마다 색을 정해 두고, 그 단계의 장은 부품을 같은 색으로 칠한다
- 아이콘보다 단순한 와이어프레임(문서 카드, 질문 카드, 말풍선)

무대 종류(stage.kind)와 입력 형식은 app/render/catalog.py 참고.
실행: uv run python render-html/chapters.py <job_dir> [--out render-html/rag-chapters]
"""

from __future__ import annotations

import argparse
import html
import json
import shutil
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps, ImageStat

ROOT = Path(__file__).resolve().parents[1]
HF = Path(__file__).resolve().parent
W, H = 1080, 1920
PAPER = "#F1E7D6"
ILLUSTRATION_RECT = (0, 0, W, H)
ILLUSTRATED_CHAT_END = 710


def hook_dialogue_top(source: Path) -> int:
    """Pick the quieter of two dialogue bands, both above the subtitles."""
    bands = (120, 890)
    with Image.open(source) as image:
        frame = ImageOps.fit(image.convert("RGB"), (108, 192))

    def score(top: int) -> float:
        crop = frame.crop((8, top // 10, 100, (top + 480) // 10))
        edges = crop.filter(ImageFilter.FIND_EDGES)
        inner = edges.crop((1, 1, edges.width - 1, edges.height - 1))
        return sum(ImageStat.Stat(inner).mean)

    return min(bands, key=score)


# 외우기 공식 단계 색 (1, 2, 3단계)
STEP = {1: "#3E7BEA", 2: "#A86F07", 3: "#18875A"}  # 글자로도 쓰여서 종이 배경 대비 3:1 이상
STEP_SOFT = {1: "#DCE7FC", 2: "#FCEBC4", 3: "#D3F0E2"}
ACCENT = "#E2505A"

OBJECT_ART = {
    "phone": '<rect x="22" y="5" width="56" height="90" rx="12" fill="#252744"/><rect x="29" y="15" width="42" height="66" rx="6" fill="#FFFCF4"/><path d="M44 87h12" stroke="#79ADA5" stroke-width="4" stroke-linecap="round"/>',
    "laptop": '<rect x="12" y="17" width="76" height="56" rx="7" fill="#CD805E"/><rect x="18" y="23" width="64" height="44" rx="4" fill="#FFFCF4"/><path d="M12 71h76l10 13H2z" fill="#A76044"/><rect x="42" y="75" width="16" height="4" rx="2" fill="#79ADA5"/>',
    "document": '<path d="M24 8h38l16 16v65H24z" fill="#FFFCF4" stroke="#437970" stroke-width="4" stroke-linejoin="round"/><path d="M62 8v16h16M36 43h28M36 55h28M36 67h18" fill="none" stroke="#79ADA5" stroke-width="4" stroke-linecap="round"/>',
    "folder": '<path d="M8 25h31l9 10h44v48H8z" fill="#AF6950"/><path d="M11 40h83l-6 43H8z" fill="#D99170"/>',
    "book": '<rect x="16" y="10" width="68" height="80" rx="8" fill="#79ADA5"/><path d="M27 11v78" stroke="#437970" stroke-width="7"/><rect x="40" y="32" width="32" height="20" rx="4" fill="#FFFCF4"/>',
    "robot": '<rect x="13" y="30" width="74" height="54" rx="14" fill="#79ADA5"/><path d="M50 30V17" stroke="#252744" stroke-width="5"/><circle cx="50" cy="14" r="5" fill="#CD805E"/><circle cx="36" cy="51" r="5" fill="#252744"/><circle cx="64" cy="51" r="5" fill="#252744"/><path d="M41 68h18" stroke="#252744" stroke-width="4" stroke-linecap="round"/>',
    "search": '<circle cx="42" cy="42" r="25" fill="#FFFCF4" stroke="#437970" stroke-width="8"/><path d="m60 60 23 23" stroke="#437970" stroke-width="10" stroke-linecap="round"/>',
    "paper_sheet": '<path d="M22 31h69L78 69H8z" fill="#FFFCF4" stroke="#666D71" stroke-width="2" stroke-linejoin="round"/><path d="M31 41h43M28 49h43M25 57h29" stroke="#79ADA5" stroke-width="3" stroke-linecap="round"/>',
    "desk": '<path d="M13 36h74l9 18H4z" fill="#D99170"/><path d="M4 54h92v9H4zM15 63h9v24h-9zM76 63h9v24h-9z" fill="#A76044"/>',
    "parcel": '<rect x="13" y="24" width="74" height="61" rx="6" fill="#CD805E"/><path d="M42 24h16v31H42z" fill="#F3C861"/><path d="M22 69h23" stroke="#FFFCF4" stroke-width="5" stroke-linecap="round"/>',
}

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

# 선 아이콘(그림체 통일: 한 가지 굵기의 선). 장면에 나타날 때 펜으로 그리듯 그려진다(draw-on).
LINE = {
    "robot": '<rect x="4.5" y="8" width="15" height="11.5" rx="3.5"/><path d="M12 8V4.5"/><circle cx="12" cy="3.5" r="1"/>'
             '<circle cx="9.3" cy="13.3" r="1.1"/><circle cx="14.7" cy="13.3" r="1.1"/><path d="M10 16.7h4"/>',
    "person": '<circle cx="12" cy="8" r="4"/><path d="M4.5 21a7.5 7.5 0 0 1 15 0"/>',
    "people": '<circle cx="9" cy="8.5" r="3.5"/><path d="M2.5 20.5a6.5 6.5 0 0 1 13 0"/><circle cx="17" cy="9" r="2.6"/><path d="M17.5 14.5a5 5 0 0 1 4.5 5"/>',
    "document": '<path d="M6 3h8l5 5v13H6z"/><path d="M14 3v5h5"/><path d="M9 13h7"/><path d="M9 17h5"/>',
    "memo": '<path d="M6 3h8l5 5v13H6z"/><path d="M14 3v5h5"/><path d="M9 13h7"/><path d="M9 17h5"/>',
    "notepad": '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 2.5v3M15 2.5v3"/><path d="M8.5 10.5h7M8.5 14.5h7M8.5 18h4"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5l5 5"/>',
    "thought": '<path d="M6.5 16.5a4 4 0 1 1 1.2-7.8 5 5 0 0 1 9.4 1.6 3.1 3.1 0 1 1 .3 6.2z"/><circle cx="6" cy="20" r="1.1"/>',
    "brain": '<path d="M6.5 16.5a4 4 0 1 1 1.2-7.8 5 5 0 0 1 9.4 1.6 3.1 3.1 0 1 1 .3 6.2z"/><circle cx="6" cy="20" r="1.1"/>',
    "idea": '<path d="M9 17.5h6"/><path d="M10 21h4"/><path d="M8.5 14.5a6 6 0 1 1 7 0c-.8.6-1.2 1.4-1.2 2.3V17.5H9.7v-.7c0-.9-.4-1.7-1.2-2.3z"/>',
    "tools": '<path d="M15.5 3.5a4.5 4.5 0 0 0-4.3 5.8L4 16.5 7.5 20l7.2-7.2a4.5 4.5 0 0 0 5.8-4.3l-2.7 2.7-2.8-.7-.7-2.8z"/>',
    "toolbox": '<rect x="3" y="8" width="18" height="12" rx="2"/><path d="M9 8V5.5h6V8"/><path d="M3 13h18"/><path d="M10.5 13v2h3v-2"/>',
    "check": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5l5 5"/><path d="M7.8 10.6l1.9 1.9 3.6-3.6"/>',
    "list_check": '<path d="M4 6.5l1.5 1.5 3-3"/><path d="M4 12.5l1.5 1.5 3-3"/><path d="M4 18.5l1.5 1.5 3-3"/><path d="M12 7h8M12 13h8M12 19h8"/>',
    "wrong": '<circle cx="12" cy="12" r="8.5"/><path d="M9 9l6 6M15 9l-6 6"/>',
    "warning": '<path d="M12 3.5l9 16H3z"/><path d="M12 10v4.5"/><path d="M12 17.5v.01"/>',
    "question": '<circle cx="12" cy="12" r="8.5"/><path d="M9.6 9.5a2.5 2.5 0 1 1 3.4 2.3c-.6.3-1 .8-1 1.5v.6"/><path d="M12 16.8v.01"/>',
    "cabinet": '<rect x="4.5" y="3" width="15" height="18" rx="2"/><path d="M4.5 12h15"/><path d="M10 7.5h4M10 16.5h4"/>',
    "folder": '<path d="M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2.5h8.5A1.5 1.5 0 0 1 21 9v9.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5z"/>',
    "archive": '<rect x="3" y="4" width="18" height="4.5" rx="1"/><path d="M4.5 8.5V19a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1V8.5"/><path d="M10 12.5h4"/>',
    "open_book": '<path d="M3 5.5c3-1.5 6-1.5 9 .5 3-2 6-2 9-.5V19c-3-1.5-6-1.5-9 .5-3-2-6-2-9-.5z"/><path d="M12 6v13.5"/>',
    "books": '<path d="M3 5.5c3-1.5 6-1.5 9 .5 3-2 6-2 9-.5V19c-3-1.5-6-1.5-9 .5-3-2-6-2-9-.5z"/><path d="M12 6v13.5"/>',
    "database": '<ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v12c0 1.7 3.1 3 7 3s7-1.3 7-3V6"/><path d="M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3"/>',
    "chat": '<path d="M4 5.5h16v10.5H10l-4.5 3.5V16H4z"/><path d="M8 9.5h8M8 12.5h5"/>',
    "mail": '<rect x="3" y="5.5" width="18" height="13" rx="2"/><path d="M3.5 7l8.5 6 8.5-6"/>',
    "lock": '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/><path d="M12 14.5v2.5"/>',
    "web": '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17"/><path d="M12 3.5c2.5 2.5 3.5 5.5 3.5 8.5s-1 6-3.5 8.5c-2.5-2.5-3.5-5.5-3.5-8.5s1-6 3.5-8.5z"/>',
    "computer": '<rect x="3" y="4.5" width="18" height="12" rx="1.5"/><path d="M9 20.5h6M12 16.5v4"/>',
    "laptop": '<rect x="5" y="5" width="14" height="10" rx="1.5"/><path d="M2.5 19h19l-2-4h-15z"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    "repeat": '<path d="M4 11.5a7.5 7.5 0 0 1 13.5-4.5"/><path d="M18 3.5v3.8h-3.8"/><path d="M20 12.5a7.5 7.5 0 0 1-13.5 4.5"/><path d="M6 20.5v-3.8h3.8"/>',
    "refresh": '<path d="M4 11.5a7.5 7.5 0 0 1 13.5-4.5"/><path d="M18 3.5v3.8h-3.8"/><path d="M20 12.5a7.5 7.5 0 0 1-13.5 4.5"/><path d="M6 20.5v-3.8h3.8"/>',
    "map": '<path d="M3 6.5l6-2.5 6 2.5 6-2.5v13.5l-6 2.5-6-2.5-6 2.5z"/><path d="M9 4v13.5M15 6.5V20"/>',
    "pin": '<path d="M12 21s-6.5-6-6.5-11a6.5 6.5 0 0 1 13 0c0 5-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.3"/>',
    "calendar": '<rect x="3.5" y="5" width="17" height="15.5" rx="2"/><path d="M3.5 10h17"/><path d="M8 3v4M16 3v4"/>',
    "hourglass": '<path d="M6.5 3h11M6.5 21h11"/><path d="M7.5 3c0 5 9 5 9 9s-9 4-9 9"/><path d="M16.5 3c0 5-9 5-9 9s9 4 9 9"/>',
    "coin": '<circle cx="12" cy="12" r="8.5"/><path d="M14.5 9.2a2.8 2.8 0 0 0-2.5-1.2c-1.5 0-2.5.8-2.5 2s1 1.6 2.5 2 2.5.8 2.5 2-1 2-2.5 2a2.8 2.8 0 0 1-2.5-1.2"/><path d="M12 6.5V8M12 16v1.5"/>',
    "puzzle": '<path d="M5 8h3.5a2 2 0 1 1 4 0H16v3.5a2 2 0 1 1 0 4V19H5z"/>',
    "plug": '<path d="M9 3v5M15 3v5"/><path d="M6.5 8h11v3a5.5 5.5 0 0 1-11 0z"/><path d="M12 16.5V21"/>',
    "sparkles": '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M18.5 16l.7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7z"/>',
    "server": '<rect x="4" y="4" width="16" height="6.5" rx="1.5"/><rect x="4" y="13.5" width="16" height="6.5" rx="1.5"/><path d="M7.5 7.3h.01M7.5 16.8h.01"/>',
    "cloud": '<path d="M7 18.5a4.5 4.5 0 1 1 1-8.9 5.5 5.5 0 0 1 10.4 2A3.5 3.5 0 1 1 18 18.5z"/>',
    "inbox": '<path d="M3.5 13.5l2.5-8h12l2.5 8V19a1 1 0 0 1-1 1h-15a1 1 0 0 1-1-1z"/><path d="M3.5 13.5h5l1 2.5h5l1-2.5h5"/>',
    "school": '<path d="M2.5 9.5L12 5l9.5 4.5L12 14z"/><path d="M6.5 11.5v4.5c3 2.5 8 2.5 11 0v-4.5"/><path d="M21.5 9.5v5"/>',
    "chart": '<path d="M4 20.5h16"/><path d="M7 20.5v-6M12 20.5V7M17 20.5v-9.5"/>',
    "key": '<circle cx="8" cy="15.5" r="4.5"/><path d="M11.2 12.3 20 3.5"/><path d="M17 6.5l2.5 2.5M14.5 9l2 2"/>',
    "shield": '<path d="M12 3l7.5 3v5.5c0 4.5-3.2 8-7.5 9.5-4.3-1.5-7.5-5-7.5-9.5V6z"/><path d="M9 12l2.2 2.2L15.5 10"/>',
    "gear": '<circle cx="12" cy="12" r="3"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M5.5 18.5l1.7-1.7M16.8 7.2l1.7-1.7"/><circle cx="12" cy="12" r="6.5"/>',
}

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
  .answer-context { display: flex; flex-direction: column; align-items: center; gap: 26px; max-width: 100%; }
  .answer-context .q { font-size: 42px; padding: 18px 26px; }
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
  .steps.flow, .steps.acronym { flex-direction: row; align-items: stretch; gap: 14px; }
  .steps.flow .flow-card { flex: 1; min-width: 0; min-height: 210px; display: flex; flex-direction: column;
                          justify-content: center; gap: 12px; padding: 30px 16px; text-align: center; border-top: 10px solid var(--step); }
  .flow-card .step-index { color: var(--step); font-weight: 800; font-size: 30px; }
  .flow-card .verb { font-size: 42px; line-height: 1.15; overflow-wrap: anywhere; }
  .flow-card .flow-source { color: #5D5347; font-weight: 600; font-size: 30px; }
  .steps.flow .down { border: 0; border-top: 15px solid transparent; border-bottom: 15px solid transparent;
                      border-left: 20px solid #9F8C73; flex: none; margin: 0; }
  .acronym .word-card { flex: 1; min-width: 0; display: grid; text-align: center; align-content: end;
                        gap: 12px; padding: 14px 6px 30px; border-bottom: 7px solid var(--step); }
  .word-card .initial { font-size: 156px; font-weight: 900; line-height: 1; color: var(--step); }
  .word-card .full-word { font-size: 28px; font-weight: 600; color: #5D5347; }
  .word-card .meaning { font-size: 54px; font-weight: 800; }
  .steps.acronym .down { display: none; }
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
  .myth-text { width: min(100%, 780px); display: grid; gap: 32px; }
  .myth-text .myth-line { position: relative; padding: 28px 74px 28px 36px; border-left: 8px solid #A79A87;
                          font-weight: 800; font-size: 62px; color: #3C342C; }
  .myth-text .myth-line.correct { border-color: #18875A; background: #EDF5EB; color: #18533C; }
  .myth-text .myth-line .strike { left: 22px; right: 22px; height: 8px; }
  .myth-text .myth-mark { position: absolute; right: 28px; top: 50%; margin-top: -22px;
                         font-size: 46px; line-height: 1; color: #18875A; opacity: 0; }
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
  /* 선 아이콘: 펜으로 그리듯 나타난다 */
  .li { overflow: visible; }
  .li * { stroke-dasharray: 1; stroke-dashoffset: 0; }
  /* 원형 노드: 흰 원 + 옅은 단계 색 + 단계 색 테두리 + 선 아이콘 (그림체 통일) */
  .node { position: relative; display: flex; flex-direction: column; align-items: center; }
  .disc { position: relative; width: 210px; height: 210px; border-radius: 50%; background: #FFFEFA; display: flex;
          align-items: center; justify-content: center; box-shadow: 0 10px 28px rgba(107, 82, 50, .16); }
  .disc::before { content: ""; position: absolute; inset: 0; border-radius: 50%; background: var(--ns); opacity: .75; }
  .disc::after { content: ""; position: absolute; inset: 0; border-radius: 50%; border: 6px solid var(--nc); }
  .disc .li { position: relative; width: 116px; height: 116px; }
  .node .nl { margin-top: 18px; font-weight: 800; font-size: 52px; color: var(--nc); white-space: nowrap; }
  .node.big .disc { width: 260px; height: 260px; }
  .node.big .disc .li { width: 146px; height: 146px; }
  .card.plain { background: none; box-shadow: none; padding: 10px 30px; }
  .av { width: 104px; height: 104px; border-radius: 52px; flex-shrink: 0; display: flex; align-items: center; justify-content: center;
        background: #FFFEFA; box-shadow: 0 6px 16px rgba(107, 82, 50, .18); }
  .av.user { background: #2B2F3D; }
  .av .li { width: 62px; height: 62px; }
  .ai .li { width: 76px; height: 76px; }
  .lens .li { width: 100%; height: 100%; }
  /* 범용 무대: 카드, 묶음 상자, 화살표 (전용 무대가 없는 관계용) */
  .board { position: relative; width: 100%; display: flex; flex-wrap: wrap; justify-content: center; align-items: center;
           gap: 56px 48px; }
  .board.column { flex-direction: column; flex-wrap: nowrap; gap: 64px; }
  .board.grid { display: grid; grid-template-columns: repeat(2, auto); justify-content: center; gap: 56px 64px; }
  .board.ring { width: 860px; height: 860px; display: block; }
  .board.ring > .bi { position: absolute; }  /* 가운데 맞춤은 gsap xPercent/yPercent로(움직임과 겹치지 않게) */
  .bi { position: relative; display: flex; flex-direction: column; align-items: center; padding: 24px 34px 22px;
        border: 4px solid transparent; border-radius: 24px; }
  .bi.node { padding: 0; border: none; }
  .bi.node .stamp { right: 10px; top: 0; }
  .board.ring > svg.track { position: absolute; left: 0; top: 0; width: 860px; height: 860px; overflow: visible; }
  .arc { stroke-dasharray: 1; stroke-dashoffset: 1; }
  .bi img { width: 120px; height: 120px; }
  .bi .bl { margin-top: 6px; font-weight: 700; font-size: 44px; white-space: nowrap; }
  .bi .stamp svg { width: 46px; height: 46px; }
  .grp { position: relative; display: flex; flex-wrap: wrap; justify-content: center; align-items: center; gap: 30px;
         padding: 70px 36px 36px; border: 5px dashed #B9A88C; border-radius: 34px; background: rgba(255, 254, 250, .45);
         max-width: 860px; }
  .grp .gl { position: absolute; top: -30px; left: 40px; font-weight: 800; font-size: 40px; padding: 4px 22px;
             border-radius: 14px; color: #fff; }
  .grp .bi { padding: 18px 26px 16px; }
  .grp .bi img { width: 96px; height: 96px; }
  .grp .bi .bl { font-size: 38px; }
  .board.column.wide { gap: 92px; }
  .board.wide > .grp { width: 92%; max-width: 840px; padding: 70px 34px 40px;
                       gap: 24px; min-height: 260px; background: #F3F4EC; border-color: #6F8F83; }
  .board.wide .grp .gl { background: #24584D !important; font-size: 46px; }
  .board.wide .grp .bi { min-width: 38%; padding: 29px 30px;
                         box-shadow: none; border-color: #BCCEC4; background: #FFFEFA; }
  .board.wide .grp .bi .bl { font-size: 53px; margin-top: 0; }
  .board.wide > .grp:only-child .bi { width: 94%; }
  .board.wide > .grp .bi:only-of-type { width: 94%; }

  .links { position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; z-index: 3; pointer-events: none; overflow: visible; }
  .lkl { position: absolute; left: 0; top: 0; z-index: 4; font-weight: 700; font-size: 34px; padding: 4px 16px; border-radius: 12px;
         background: #FFFEFA; color: #6F6656; opacity: 0; white-space: nowrap; }
"""


def esc(s) -> str:
    return html.escape(str(s))


class Scene:
    """장 하나의 HTML과 타임라인을 만든다."""

    def __init__(self, spec: dict, idx: int, total: int, project: Path, illustration: str | None = None):
        self.illustration = illustration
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

    def li(self, name: str, color: str = "#2B2F3D", sw: float = 1.9) -> str:
        """선 아이콘(인라인 SVG). 선 세트에 없는 이름은 옛 PNG 아이콘으로 대체한다."""
        if name not in LINE:
            return f'<img src="{self.icon(name)}" alt="" style="width:62%;height:62%;object-fit:contain">'
        body = LINE[name]
        for tag in ("<path ", "<circle ", "<rect ", "<ellipse "):
            body = body.replace(tag, tag + 'pathLength="1" ')
        return (f'<svg class="li" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="{sw}" '
                f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>')

    def node(self, icon: str, label: str, color: str, soft: str, extra: str = "", cls: str = "") -> str:
        """원형 노드: 선 아이콘이 든 원과 아래 이름표."""
        return (f'<div class="disc" style="--nc:{color};--ns:{soft}">{self.li(icon, color)}{extra}</div>'
                f'<div class="nl" style="--nc:{color}">{esc(label)}</div>')

    # ---- 자주 쓰는 움직임 ----
    def appear(self, sel: str, t: float, y: int = 40):
        self.js.append(f'tl.fromTo("{sel}", {{opacity: 0, y: {y}, scale: .94, filter: "blur(8px)"}}, '
                       f'{{opacity: 1, y: 0, scale: 1, filter: "blur(0px)", duration: .55, ease: "expo.out"}}, {t:.3f});')
        self.draw(f"{sel} .li *", t + .1)

    def draw(self, sel: str, t: float, dur: float = .75):
        """선이 펜으로 그리듯 나타난다(pathLength=1인 선). 대상이 없으면 아무것도 하지 않는다."""
        self.js.append(f'(function(){{ const e = document.querySelectorAll("{sel}"); if (e.length) tl.fromTo(e, '
                       f'{{strokeDashoffset: 1}}, {{strokeDashoffset: 0, duration: {dur}, ease: "power2.inOut", stagger: .07}}, {t:.3f}); }})();')

    def stamp(self, sel: str, t: float):
        self.js.append(f'tl.fromTo("{sel}", {{opacity: 0, scale: 0, rotation: -20}}, '
                       f'{{opacity: 1, scale: 1, rotation: 0, duration: .45, ease: "back.out(2.4)"}}, {t:.3f});')

    # ---- 무대 종류 ----
    def stage_chat(self, st: dict) -> str:
        out = []
        for i, m in enumerate(st["messages"]):
            who = m["who"]
            av = self.li("robot" if who == "ai" else "person", "#2B2F3D" if who == "ai" else "#FFFEFA", 2.1)
            out.append(f'<div class="msg {who} pop" id="{self.id(f"m{i}")}"><div class="av {who}">{av}</div>'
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
            if a == "wrong" and not self.illustration:
                self.js.append(f'tl.to("#{self.id(f"b{i}")}", {{color: "#B04049", duration: .3}}, {t:.3f});')

    def stage_blocked(self, st: dict) -> str:
        f, to = st["from"], st["to"]
        col = STEP[self.step] if self.step in STEP else "#2B2F3D"  # 단계 장이 아니면 중립색(빨강은 틀림 표시에만)
        soft = STEP_SOFT.get(self.step, "#EFE7D9")
        return (f'<div class="card plain node pop" id="{self.id("from")}">{self.node(f["icon"], f["label"], col, soft)}</div>'
                f'<div class="gap pop" id="{self.id("gap")}"><div class="line"></div>'
                f'<div class="x" id="{self.id("x")}">{CROSS}</div></div>'
                f'<div class="card plain node pop" id="{self.id("to")}">{self.node(to["icon"], to["label"], "#2B2F3D", "#EFE7D9")}</div>')

    def beat_blocked(self, a: str, args: dict, t: float):
        if a in ("show_from", "show_to"):
            self.appear(f'#{self.id(a[5:])}', t)
            if a == "show_from":
                self.js.append(f'tl.fromTo("#{self.id("gap")}", {{opacity: 0, scaleY: 0, transformOrigin: "top center"}}, '
                               f'{{opacity: 1, scaleY: 1, duration: .45, ease: "power3.out"}}, {t + .2:.3f});')
        elif a == "block":
            self.stamp(f'#{self.id("x")}', t)
            self.js.append(f'tl.to("#{self.id("from")} .disc", {{opacity: .5, duration: .4}}, {t + .1:.3f});')

    def stage_steps(self, st: dict) -> str:
        rows = []
        src = st.get("source") or []
        letters, eng = st.get("letters") or [], st.get("english") or []
        mode = st.get("mode", "rows")
        if mode in {"flow", "acronym"}:
            for i, verb in enumerate(st["steps"]):
                color = STEP[i + 1]
                row_id = self.id(f"r{i}")
                if mode == "acronym":
                    english = f'<span class="full-word">{esc(eng[i])}</span>' if eng else ""
                    rows.append(f'<div class="word-card pop" id="{row_id}" style="--step:{color}">'
                                f'<span class="initial">{esc(letters[i])}</span>{english}'
                                f'<span class="meaning">{esc(src[i])}</span></div>')
                else:
                    meaning = f'<span class="flow-source">{esc(src[i])}</span>' if src and src[i] != verb else ""
                    rows.append(f'<div class="flow-card paper pop" id="{row_id}" style="--step:{color}">'
                                f'<span class="step-index">0{i + 1}</span><span class="verb">{esc(verb)}</span>{meaning}</div>')
                if st.get("arrows") and i < len(st["steps"]) - 1:
                    rows.append(f'<div class="down" id="{self.id(f"d{i}")}"></div>')
            return f'<div class="steps {mode}">{"".join(rows)}</div>'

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

    def qcard(self, text: str, *, animate: bool = True) -> str:
        pop = " pop" if animate else ""
        return (f'<div class="q paper{pop}" id="{self.id("q")}"><div class="badge">Q</div>'
                f'<div>{esc(text)}</div></div>')

    def beat_search(self, a: str, args: dict, t: float):
        n = max(1, int(self.p["stage"].get("docs", 6)))
        hit = min(max(0, int(self.p["stage"].get("hit", 4))), n - 1)  # 범위 밖이면 마지막 자료
        if not getattr(self, "_lens", False):
            self._lens = True
            self.root_extra += f'<div class="lens" id="{self.id("lens")}">{self.li("search", STEP[1], 2.2)}</div>'
        if a == "query":
            self.appear(f'#{self.id("q")}', t)
        elif a == "docs":
            for i in range(n):
                self.js.append(f'tl.fromTo("#{self.id(f"d{i}")}", {{opacity: 0, y: 30, rotation: {(-3, 2, -1, 3, -2, 1)[i % 6]}}}, '
                               f'{{opacity: 1, y: 0, rotation: {(-2, 1.5, -1, 2, -1.5, 1)[i % 6]}, duration: .45, '
                               f'ease: "expo.out"}}, {t + i * .06:.3f});')
        elif a == "scan":  # 돋보기가 자료를 훑다가 맞는 조각에서 멈춘다
            # 맞는 자료가 아닌 것들을 최대 세 장 훑은 뒤 맞는 자료에서 멈춘다. 자료 수(docs)는 장마다 다르다
            path = [i for i in range(n) if i != hit][:3] + [hit]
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

    def evidence_card(self, text: str, *, attached: bool) -> str:
        pop = "" if attached else " pop"
        hidden = "" if attached else ' style="opacity:0"'
        return (f'<div class="piece{pop}" id="{self.id("piece")}"><span class="clip" id="{self.id("clip")}"'
                f'{hidden}>{CLIP}</span>{esc(text)}</div>')

    def stage_attach(self, st: dict) -> str:
        query_cued = any(beat["action"] == "query" for beat in self.spec.get("beats", []))
        return (self.evidence_card(st["piece"], attached=False)
                + '<div style="height:40px"></div>' + self.qcard(st["query"], animate=query_cued) +
                f'<div class="arrow" id="{self.id("arr")}"></div>'
                f'<div class="ai paper pop" id="{self.id("ai")}">{self.li("robot")}AI</div>')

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
        query_cued = any(beat["action"] == "query" for beat in self.spec.get("beats", []))
        pop = " pop" if query_cued else ""
        visible_arrow = "" if query_cued else ' style="opacity:1"'
        return (f'<div class="answer-context{pop}" id="{self.id("context")}">'
                + self.evidence_card(st["piece"], attached=True) + self.qcard(st["query"], animate=False)
                + '</div>'
                f'<div class="arrow" id="{self.id("arr")}"{visible_arrow}></div>'
                f'<div class="ai paper{pop}" id="{self.id("ai")}">{self.li("robot")}AI</div>'
                f'<div class="arrow" id="{self.id("arr2")}"></div>'
                f'<div class="answer paper pop" id="{self.id("ans")}">{esc(st["answer"])}'
                f'<div class="stamp" id="{self.id("ok")}" style="background:#1E9E6A">{CHECK}</div></div>'
                f'<div class="source" id="{self.id("src")}">{esc(st["source"])}</div>')

    def beat_answer(self, a: str, args: dict, t: float):
        if a == "query":
            self.appear(f'#{self.id("context")}', t)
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
        if st.get("mode") != "icons":
            return (f'<div class="myth-text"><div class="myth-line paper pop" id="{self.id("w")}">'
                    f'{esc(w["label"])}<div class="strike" id="{self.id("strike")}"></div></div>'
                    f'<div class="myth-line correct paper pop" id="{self.id("r")}">{esc(r["label"])}'
                    f'<span class="myth-mark" id="{self.id("ok")}" aria-hidden="true">✓</span></div></div>')
        return (f'<div class="card plain node pop" id="{self.id("w")}">{self.node(w["icon"], w["label"], "#8A8173", "#EFE7D9")}'
                f'<div class="strike" id="{self.id("strike")}"></div></div>'
                '<div style="height:60px"></div>'
                f'<div class="card plain node big pop" id="{self.id("r")}">'
                f'{self.node(r["icon"], r["label"], "#18875A", "#D3F0E2")}'
                f'<div class="stamp" id="{self.id("ok")}" style="background:#1E9E6A;right:40px;top:0">{CHECK}</div></div>')

    def beat_myth(self, a: str, args: dict, t: float):
        if a == "wrong":
            self.appear(f'#{self.id("w")}', t)
        elif a == "cross":
            if not any(b["action"] == "wrong" for b in self.spec.get("beats", [])):
                self.appear(f'#{self.id("w")}', t)
            self.js.append(f'tl.fromTo("#{self.id("strike")}", {{opacity: 1, scaleX: 0, rotation: -7}}, '
                           f'{{scaleX: 1, rotation: -7, duration: .4, ease: "power3.out"}}, {t:.3f});')
            self.js.append(f'tl.to("#{self.id("w")}", {{opacity: .5, scale: .88, duration: .45}}, {t + .2:.3f});')
        elif a == "right":
            self.appear(f'#{self.id("r")}', t)
        elif a == "check":
            if not any(b["action"] == "right" for b in self.spec.get("beats", [])):
                self.appear(f'#{self.id("r")}', t)
            self.stamp(f'#{self.id("ok")}', t)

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

    # ---- 수치와 공통 기준, 처리 구간, 조건 경로 ----
    def stage_meter(self, st: dict) -> str:
        unit = st.get("unit", "")
        numbers = "".join(
            f'<span id="{self.id(f"level{i}")}" style="grid-area:1/1;opacity:0">'
            f'{value}{esc(unit)}</span>' for i, value in enumerate(st["levels"])
        )
        if st.get("mode") == "cells":
            maximum = st["maximum"]
            columns = maximum if maximum <= 6 else (maximum + 1) // 2
            cells = "".join(
                f'<div id="{self.id(f"meter-cell{i}")}" style="aspect-ratio:1.32;border:4px solid #71918A;'
                'background:#E9F0ED;border-radius:16px"></div>'
                for i in range(maximum)
            )
            return (
                f'<div class="paper" id="{self.id("meter-cells")}" style="width:100%;padding:43px;background:#FFFCF4">'
                f'<div style="font-size:54px;font-weight:800">{esc(st["label"])}</div>'
                '<div style="display:grid;align-items:center;min-height:100px;margin:19px 0 29px;font-weight:800;color:#265E53">'
                f'<div id="{self.id("meter-capacity")}" style="grid-area:1/1;font-size:60px">전체 {maximum}{esc(unit)}</div>'
                f'<div id="{self.id("meter-current")}" style="grid-area:1/1;display:flex;align-items:center;gap:22px;opacity:0">'
                f'<div style="display:grid;font-size:82px">{numbers}</div>'
                f'<span style="font-size:51px">/ {maximum}{esc(unit)}</span></div></div>'
                f'<div style="display:grid;grid-template-columns:repeat({columns},1fr);gap:14px">{cells}</div></div>'
            )
        return f"""
        <div class="paper" style="width:100%;padding:44px;background:#FFFCF4">
          <div style="font-size:54px;font-weight:800">{esc(st["label"])}</div>
          <div style="display:grid;place-items:center;height:178px;font-size:106px;font-weight:800;color:#423582">{numbers}</div>
          <div style="height:64px;border-radius:32px;overflow:hidden;background:#E7DFEE">
            <div id="{self.id('meter')}" style="height:100%;width:0;background:#554887;border-radius:32px"></div>
          </div>
          <div style="display:flex;justify-content:space-between;margin-top:20px;font-size:38px;font-weight:700">
            <span>0{esc(unit)}</span><span>{st["maximum"]}{esc(unit)}</span>
          </div>
        </div>"""

    def beat_meter(self, action: str, args: dict, t: float) -> None:
        st = self.p["stage"]
        index = args["index"]
        for i in range(len(st["levels"])):
            self.js.append(f'tl.set("#{self.id(f"level{i}")}", {{opacity: {int(i == index)}}}, {t:.3f});')
        if st.get("mode") == "cells":
            self.js.append(f'tl.set("#{self.id("meter-capacity")}", {{opacity:0}}, {t:.3f});')
            self.js.append(f'tl.set("#{self.id("meter-current")}", {{opacity:1}}, {t:.3f});')
            for i in range(st["maximum"]):
                fill = "#3C796B" if i < st["levels"][index] else "#E9F0ED"
                self.js.append(f'tl.to("#{self.id(f"meter-cell{i}")}", {{backgroundColor:"{fill}",duration:.28}}, {t:.3f});')
            return
        width = 100 * st["levels"][index] / st["maximum"]
        self.js.append(f'tl.to("#{self.id("meter")}", {{width:"{width:.2f}%",duration:.55,ease:"power2.out"}}, {t:.3f});')

    def stage_compare(self, st: dict) -> str:
        if st.get("mode") == "spotlight":
            self._compare_active = None
            header = "".join(f'<span style="background:{fill};border-radius:20px;padding:21px">'
                             f'{esc(st[side])}</span>'
                             for side, fill in (("left", "#D6ECE6"), ("right", "#E5DFF3")))
            pairs = []
            for i, row in enumerate(st["rows"]):
                pairs.append(
                    f'<div id="{self.id(f"comparison{i}")}" style="grid-area:1/1;visibility:hidden;opacity:0;text-align:center">'
                    f'<div style="font-size:44px;font-weight:800;color:#284D45;margin-bottom:24px">{esc(row["label"])}</div>'
                    '<div style="display:grid;grid-template-columns:1fr 1fr;gap:23px">'
                    + "".join(
                        f'<div style="padding:34px 18px;background:{fill};border-radius:25px;font-weight:800;'
                        f'font-size:50px;line-height:1.15">{esc(row[side])}</div>'
                        for side, fill in (("left", "#D6ECE6"), ("right", "#E5DFF3"))
                    )
                    + '</div></div>'
                )
            return (
                f'<div id="{self.id("compare-spotlight")}" style="width:100%">'
                '<div style="display:grid;grid-template-columns:1fr 1fr;gap:23px;text-align:center;'
                f'font-size:42px;font-weight:800;margin-bottom:30px">{header}</div>'
                f'<div style="display:grid">{"".join(pairs)}</div></div>'
            )
        columns = "display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:18px;text-align:center"
        rows = "".join(
            f'<div id="{self.id(f"comparison{i}")}" class="paper" style="padding:22px;'
            'border:5px solid transparent;box-shadow:none">'
            f'<div style="text-align:center;font-size:34px;color:#5A5166;font-weight:750">{esc(row["label"])}</div>'
            f'<div style="{columns};font-size:38px;font-weight:800;margin-top:13px">'
            f'<span>{esc(row["left"])}</span><span>{esc(row["right"])}</span></div></div>'
            for i, row in enumerate(st["rows"])
        )
        return (f'<div style="width:100%;display:grid;gap:18px">'
                f'<div style="{columns};color:white;background:#423582;border-radius:22px;padding:24px;'
                f'font-size:42px;font-weight:800"><span>{esc(st["left"])}</span><span>{esc(st["right"])}</span></div>'
                f'{rows}</div>')

    def beat_compare(self, action: str, args: dict, t: float) -> None:
        if self.p["stage"].get("mode") == "spotlight":
            index = args["index"]
            if self._compare_active == index:
                return
            if self._compare_active is not None:
                old = self.id(f"comparison{self._compare_active}")
                # A previous entrance may still be animating opacity at this beat.
                self.js.append(f'tl.set("#{old}", {{visibility:"hidden"}}, {t:.3f});')
            current = self.id(f"comparison{index}")
            self.js.append(f'tl.set("#{current}", {{visibility:"visible"}}, {t:.3f});')
            self.appear(f"#{current}", t, 20)
            self._compare_active = index
            return
        for i in range(len(self.p["stage"]["rows"])):
            selected = i == args["index"]
            border, background = ("#554887", "#EEE8F8") if selected else ("transparent", "#FFFEFA")
            self.js.append(f'tl.to("#{self.id(f"comparison{i}")}", '
                           f'{{borderColor:"{border}",backgroundColor:"{background}",duration:.25}}, {t:.3f});')

    def stage_surface(self, st: dict) -> str:
        items = st["items"]
        gap = 680 / len(items)
        width = min(gap - 16, 220)
        shapes = {
            "message": ('#51458B', '#fff'),
            "document": ('#FFFCF4', '#27283D'),
            "card": ('#9CCDC0', '#27283D'),
        }
        parts = ['<path d="M105 100H755L830 381H30Z" fill="#D99170"/>',
                 '<path d="M30 381h800v52H30zm68 52h62v129H98zm602 0h62v129h-62z" fill="#A76044"/>']
        self._surface_placed = []
        for i, item in enumerate(items):
            fill, ink = shapes[item["shape"]]
            x = 430 + (i - (len(items) - 1) / 2) * gap - width / 2
            if item["shape"] == "document":
                face = (f'<path d="M0 0H{width - 29}L{width} 29V124H0Z" fill="{fill}"/>'
                        f'<path d="M{width - 29} 0V29H{width}" fill="none" stroke="#68968A" stroke-width="4"/>')
            else:
                face = f'<rect width="{width}" height="124" rx="20" fill="{fill}"/>'
                if item["shape"] == "message":
                    face += '<path d="M25 113v26l30-26" fill="#51458B"/>'
            units = (f'<path d="M8 159h{width*.35}m17 0h{width*.42}" '
                     f'id="{self.id(f"surface-unit{i}")}" opacity="0" stroke="{fill}" stroke-width="11" stroke-linecap="round"/>')
            font = min(38, int((width - 18) / max(1, len(item["label"].replace(" ", "")))))
            parts.append(
                f'<g transform="translate({x:.2f} 169)"><g id="{self.id(f"surface-item{i}")}" opacity="0">'
                f'{face}<text x="{width / 2}" y="76" fill="{ink}" text-anchor="middle" '
                f'font-size="{font}" font-weight="800">{esc(item["label"])}</text>{units}</g></g>'
            )
        return f'<svg viewBox="0 0 860 600" width="100%" role="img" aria-label="책상 위 자료">{"".join(parts)}</svg>'

    def beat_surface(self, action: str, args: dict, t: float) -> None:
        if action == "place_item":
            index = args["index"]
            self._surface_placed.append(index)
            self.appear(f'#{self.id(f"surface-item{index}")}', t, -62)
        elif action == "show_units":
            for index in self._surface_placed:
                self.js.append(f'tl.to("#{self.id(f"surface-unit{index}")}", {{opacity:1,duration:.27}}, {t:.3f});')

    @staticmethod
    def diagram_svg(parts: list[str], height: int) -> str:
        return f'<svg viewBox="0 0 860 {height}" width="100%">{"".join(parts)}</svg>'

    def diagram_card(self, name: str, label: str, x: float, y: float, width: float,
                     *, height: int = 94, fill: str = "#FFFCF4", shown: bool = True) -> str:
        font = min(42, int((width - 22) / max(1, len(label.replace(" ", "")))))
        return (
            f'<g id="{self.id(name)}" opacity="{int(shown)}">'
            f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="17" '
            f'fill="{fill}" stroke="#58746E" stroke-width="3"/>'
            f'<text x="{x + width / 2}" y="{y + height / 2}" text-anchor="middle" dominant-baseline="central" '
            f'font-size="{font}" font-weight="800" fill="#23263C">{esc(label)}</text></g>'
        )

    def stage_tree(self, st: dict) -> str:
        nodes = st["nodes"]
        if st.get("mode") == "outline":
            children = [[] for _ in nodes]
            for index, node in enumerate(nodes[1:], 1):
                children[node["parent"]].append(index)
            order = []

            def visit(index, depth):
                order.append((index, depth))
                for child in children[index]:
                    visit(child, depth + 1)

            visit(0, 0)
            parts = [f'<rect id="{self.id("tree-outline")}" x="45" y="16" width="770" height="{len(nodes)*90 + 28}" '
                     'rx="26" fill="#FFFCF4" stroke="#B8AA90" stroke-width="4"/>']
            anchors = {}
            for row, (index, depth) in enumerate(order):
                x, y = 94 + 91 * depth, 35 + row * 90
                anchors[index] = (x, y)
                if index:
                    px, py = anchors[nodes[index]["parent"]]
                    parts.append(
                        f'<path id="{self.id(f"tree-edge{index}")}" d="M{px + 20} {py + 74}V{y + 34}H{x}" '
                        'opacity="0" pathLength="1" stroke-dasharray="1 1.2" stroke-dashoffset="1.1" '
                        'fill="none" stroke="#78948D" stroke-width="5"/>'
                    )
                parts.append(
                    f'<g id="{self.id(f"tree-node{index}")}" opacity="{int(index == 0)}">'
                    f'<path d="M{x} {y+19}h33l8 10h25v37h-66Z" fill="#92BFB3" stroke="#58746E" stroke-width="3"/>'
                    f'<text x="{x+91}" y="{y+44}" dominant-baseline="central" '
                    f'font-size="44" font-weight="800" fill="#23263C">{esc(nodes[index]["label"])}</text></g>'
                )
            return self.diagram_svg(parts, len(nodes) * 90 + 62)

        depths = [0]
        for node in nodes[1:]:
            depths.append(depths[node["parent"]] + 1)
        positions = {}
        widths = {}
        for depth in range(max(depths) + 1):
            row = [i for i, value in enumerate(depths) if value == depth]
            if depth:
                row.sort(key=lambda i: positions[nodes[i]["parent"]][0])
            stride = min(284, 830 / len(row))
            widths[depth] = min(stride - 14, 266)
            for column, index in enumerate(row):
                positions[index] = (430 + (column - (len(row) - 1) / 2) * stride, 38 + depth * 218)

        edges, cards = [], []
        for index, node in enumerate(nodes):
            x, y = positions[index]
            if index:
                px, py = positions[node["parent"]]
                mid = (py + 94 + y) / 2
                edges.append(f'<path id="{self.id(f"tree-edge{index}")}" d="M{px} {py + 94}V{mid}L{x} {y}" '
                             'opacity="0" pathLength="1" stroke-dasharray="1 1.2" stroke-dashoffset="1.1" '
                             'fill="none" stroke="#58746E" stroke-width="6" stroke-linecap="round"/>')
            width = widths[depths[index]]
            cards.append(self.diagram_card(f"tree-node{index}", node["label"], x - width / 2, y, width,
                                           fill="#C9E2DC" if index == 0 else "#FFFCF4", shown=index == 0))
        return self.diagram_svg(edges + cards, 172 + max(depths) * 218)

    def beat_tree(self, action: str, args: dict, t: float) -> None:
        index = args["index"]
        edge = self.id(f"tree-edge{index}")
        self.js.append(f'tl.to("#{edge}", {{opacity:1,strokeDashoffset:0,duration:.35}}, {t:.3f});')
        self.appear(f'#{self.id(f"tree-node{index}")}', t + .22, -22)

    def stage_layers(self, st: dict) -> str:
        colors = ("#ADD4CA", "#D5D5F1", "#F4D2B9", "#DCE4EC")
        parts = []
        if st.get("mode") == "nested":
            height = 120 * len(st["layers"]) + 130
            for index, label in enumerate(st["layers"]):
                pad, y = 34 + 56 * index, 25 + 99 * index
                parts.append(
                    f'<g id="{self.id(f"layer{index}")}" opacity="0">'
                    f'<rect x="{pad}" y="{y}" width="{860 - 2 * pad}" height="{height - y - 34 * index - 32}" '
                    f'rx="25" fill="{colors[index]}" stroke="#59615E" stroke-width="4"/>'
                    f'<text x="430" y="{y+59}" text-anchor="middle" font-size="43" font-weight="800" '
                    f'fill="#23263C">{esc(label)}</text></g>'
                )
            return self.diagram_svg([f'<g id="{self.id("layer-nested")}">{"".join(parts)}</g>'], height)
        for index, label in enumerate(st["layers"]):
            y = 32 + index * 142
            parts.append(
                f'<g id="{self.id(f"layer{index}")}" opacity="0">'
                f'<path d="M124 {y + 36}l54 -34h558l-54 34v82h-558z" fill="{colors[index]}" stroke="#59615E" stroke-width="4"/>'
                f'<path d="M682 {y + 36}l54 -34v82l-54 34z" fill="#536D66" opacity=".30"/>'
                f'<path d="M124 {y + 36}h558v82" fill="none" stroke="#59615E" stroke-width="4"/>'
                f'<text x="403" y="{y + 77}" text-anchor="middle" dominant-baseline="central" '
                f'font-size="46" font-weight="800">{esc(label)}</text></g>'
            )
        return self.diagram_svg(parts, 32 + len(parts) * 142)

    def beat_layers(self, action: str, args: dict, t: float) -> None:
        selector = self.id(f'layer{args["index"]}')
        start = -30 if self.p["stage"].get("mode") == "nested" else -85
        self.js.append(f'tl.set("#{selector}", {{x:{start},opacity:0}}, {t:.3f});')
        self.js.append(f'tl.to("#{selector}", {{x:0,opacity:1,duration:.45,ease:"power2.out"}}, {t:.3f});')

    def stage_exchange(self, st: dict) -> str:
        if st.get("mode") == "vertical":
            parts = [
                self.diagram_card("exchange-left", st["sender"], 258, 15, 344, fill="#C9E2DC"),
                self.diagram_card("exchange-right", st["receiver"], 258, 574, 344, fill="#E1DCF4"),
            ]
            for name, x, source, destination, card_x, color in (
                ("request", 385, 132, 551, 69, "#41796E"),
                ("result", 475, 551, 132, 501, "#554887"),
            ):
                tip = -16 if name == "request" else 16
                parts.append(
                    f'<path id="{self.id(f"{name}-lane")}" d="M{x} {source}V{destination}'
                    f'm-13 {tip}l13 {-tip}l13 {tip}" opacity="0" fill="none" stroke="{color}" '
                    'stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>'
                )
                card_y = 152 if name == "request" else 443
                parts.append(self.diagram_card(name, st[name], card_x, card_y, 290, height=84,
                                               fill="#C9E2DC" if name == "request" else "#E1DCF4", shown=False))
            return self.diagram_svg([f'<g id="{self.id("exchange-vertical")}">{"".join(parts)}</g>'], 685)
        parts = [
            self.diagram_card("exchange-left", st["sender"], 14, 45, 276, fill="#C9E2DC"),
            self.diagram_card("exchange-right", st["receiver"], 570, 45, 276, fill="#E1DCF4"),
            '<path d="M152 157v300m556-300v300" stroke="#839D97" stroke-width="4" stroke-dasharray="10 10"/>',
        ]
        for name, y, x, direction, color in (("request", 238, 152, 1, "#41796E"),
                                             ("result", 379, 708, -1, "#554887")):
            end = x + direction * 556
            parts.append(
                f'<path id="{self.id(f"{name}-lane")}" d="M{x} {y + 48}H{end}m{-18 * direction} -13l'
                f'{18 * direction} 13l{-18 * direction} 13" opacity="0" fill="none" stroke="{color}" '
                'stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>'
            )
            parts.append(self.diagram_card(name, st[name], x - 109, y - 43, 218, height=86,
                                           fill="#C9E2DC" if direction == 1 else "#E1DCF4", shown=False))
        return self.diagram_svg(parts, 480)

    def beat_exchange(self, action: str, args: dict, t: float) -> None:
        name, direction = ("request", 1) if action == "send_request" else ("result", -1)
        axis, distance = ("y", 291) if self.p["stage"].get("mode") == "vertical" else ("x", 556)
        self.js.append(f'tl.to("#{self.id(f"{name}-lane")}", {{opacity:1,duration:.3}}, {t:.3f});')
        self.js.append(f'tl.to("#{self.id(name)}", {{{axis}:{direction * distance},opacity:1,duration:.64,ease:"power2.inOut"}}, {t:.3f});')

    def stage_select(self, st: dict) -> str:
        if st.get("mode") == "spotlight":
            parts = []
            for index, label in enumerate(st["options"]):
                x, y = 42 + index % 2 * 410, 36 + index // 2 * 190
                parts.append(self.diagram_card(f"candidate{index}", label, x, y, 366, height=142, shown=False))
            return self.diagram_svg([f'<g id="{self.id("select-spotlight")}">{"".join(parts)}</g>'],
                                    406 if len(parts) > 2 else 214)
        height = 124 * len(st["options"])
        parts = [f'<rect x="502" y="0" width="336" height="{height}" rx="29" '
                 'fill="#E4EFEB" stroke="#58746E" stroke-width="4" stroke-dasharray="13 10"/>',
                 f'<text x="670" y="62" text-anchor="middle" fill="#284D45" '
                 f'font-size="36" font-weight="800">{esc(st["destination"])}</text>']
        for index in range(len(st["options"])):
            parts.append(f'<rect x="23" y="{15 + index * 124}" width="274" height="94" rx="17" '
                         'fill="none" stroke="#B6A88E" stroke-width="3" stroke-dasharray="8 8"/>')
        for index, label in enumerate(st["options"]):
            parts.append(self.diagram_card(f"candidate{index}", label, 23, 15 + index * 124, 274, shown=False))
        return self.diagram_svg(parts, height)

    def beat_select(self, action: str, args: dict, t: float) -> None:
        size = len(self.p["stage"]["options"])
        if action == "show_candidates":
            for index in range(size):
                selector = self.id(f"candidate{index}")
                self.js.append(f'tl.to("#{selector}", {{opacity:1,duration:.25}}, {t + index * .08:.3f});')
            return
        index = args["index"]
        if self.p["stage"].get("mode") == "spotlight":
            for candidate in range(size):
                selector = self.id(f"candidate{candidate}")
                if candidate == index:
                    self.js.append(f'tl.to("#{selector} > rect", {{attr:{{fill:"#C9E2DC",'
                                   f'"stroke-width":7}},duration:.3}}, {t:.3f});')
                else:
                    self.js.append(f'tl.to("#{selector}", {{opacity:.4,duration:.3}}, {t:.3f});')
            return
        y = 124 * size / 2 - 15 - index * 124
        selector = self.id(f"candidate{index}")
        self.js.append(f'tl.to("#{selector}", {{x:510,y:{y},duration:.57,ease:"power2.inOut"}}, {t:.3f});')

    def stage_parts(self, st: dict) -> str:
        labels = st["parts"]
        pages = st.get("mode") == "pages"
        width = 640 / len(labels)
        colors = ("#C9E2DC", "#E1DCF4", "#F4D2B9", "#DEE7EF")
        parts = []
        for index, label in enumerate(labels):
            x, y, w, h = (160, 90 + index * 100, 540, 100) if pages else (110 + index * width, 148, width, 150)
            font = min(39, int((w - 20) / max(1, len(label.replace(" ", "")))))
            parts.append(
                f'<g id="{self.id(f"piece{index}")}"><rect x="{x}" y="{y}" width="{w}" height="{h}" '
                f'fill="{colors[index]}" stroke="#58746E" stroke-width="3"/>'
                f'<text id="{self.id(f"piece-label{index}")}" x="{x + w / 2}" y="{y + h / 2}" '
                f'text-anchor="middle" dominant-baseline="central" font-size="{font}" '
                f'font-weight="800" opacity="0">{esc(label)}</text></g>'
            )
        pieces = f'<g id="{self.id("pieces")}" opacity="0">{"".join(parts)}</g>'
        if pages:
            bottom = 90 + 100 * len(labels)
            whole = (
                f'<g id="{self.id("whole")}">'
                f'<path id="{self.id("parts-pages")}" d="M160 90H644l56 56V{bottom}H160Z" '
                'fill="#FFFCF4" stroke="#58746E" stroke-width="4"/>'
                '<path d="M644 90v56h56" fill="#C9E2DC" stroke="#58746E" stroke-width="4"/>'
                f'<text x="430" y="{(90 + bottom) / 2}" text-anchor="middle" dominant-baseline="central" '
                f'font-size="45" font-weight="800">{esc(st["whole"])}</text></g>'
            )
            return self.diagram_svg([pieces, whole], bottom + 92)
        whole = self.diagram_card("whole", st["whole"], 110, 148, 640, height=150, fill="#D5E7E1")
        return self.diagram_svg([pieces, whole], 440)

    def beat_parts(self, action: str, args: dict, t: float) -> None:
        size = len(self.p["stage"]["parts"])
        separating = action == "separate"
        whole_time = t if separating else t + .4
        visibility_time = t if separating else whole_time + .18
        self.js.append(f'tl.set("#{self.id("pieces")}", {{opacity:{int(separating)}}}, {visibility_time:.3f});')
        self.js.append(f'tl.to("#{self.id("whole")}", {{opacity:{int(not separating)},duration:.18}}, {whole_time:.3f});')
        for index in range(size):
            x = (index - (size - 1) / 2) * 34 if separating else 0
            y = 74 if separating else 0
            if separating and self.p["stage"].get("mode") == "pages":
                x, y = (28 if index % 2 else -28), (index - (size - 1) / 2) * 34
            self.js.append(f'tl.to("#{self.id(f"piece{index}")}", {{x:{x},y:{y},duration:.46,ease:"power2.inOut"}}, {t:.3f});')
            label_time = t + .23 if separating else t
            self.js.append(f'tl.to("#{self.id(f"piece-label{index}")}", '
                           f'{{opacity:{int(separating)},duration:.18}}, {label_time:.3f});')

    def stage_document_trace(self, parts: list[str], *, continuous: bool = False) -> str:
        height = 110 + len(parts) * 126 + 35
        segments = []
        for i, label in enumerate(parts):
            y = 88 + i * 126
            segment_fill = "#FFFCF4" if continuous else "#F0EBE3"
            label_text = "" if continuous else f'<text x="61" y="62" font-size="33" font-weight="800">{esc(label)}</text>'
            lines = ("M72 17h573m-573 34h535m-535 34h490" if continuous else "M320 40h310m-310 31h256")
            segments.append(
                f'<g id="{self.id(f"segment{i}")}" transform="translate(0 {y})">'
                f'<rect id="{self.id(f"document-paint{i}")}" x="32" width="656" height="105" rx="15" fill="{segment_fill}"/>'
                f'<g id="{self.id(f"document-lines{i}")}">{label_text}'
                f'<path d="{lines}" stroke="#7C858C" stroke-width="12" stroke-linecap="round"/></g>'
                f'<path id="{self.id(f"document-gap{i}")}" d="M72 38h573m-573 32h528" opacity="0" '
                'stroke="#AE997C" stroke-width="8" stroke-dasharray="18 17" stroke-linecap="round"/></g>'
            )
        if continuous:
            segments.extend((
                f'<rect id="{self.id("document-frame")}" x="22" y="74" width="676" height="{height - 104}" '
                'rx="22" fill="none" stroke="#2E7160" stroke-width="8" opacity="0"/>',
                f'<path id="{self.id("document-scan")}" d="M49 89h622" stroke="#2E7160" '
                'stroke-width="9" stroke-linecap="round" opacity="0"/>',
            ))
        return (
            f'<svg viewBox="0 0 720 {height}" width="86%" role="img" aria-label="문서의 읽은 구간과 누락된 구간">'
            f'<path d="M4 4H637l79 79V{height-4}H4Z" fill="#FFFCF4" stroke="#BBA98F" stroke-width="7"/>'
            f'<path d="M637 4v79h79" fill="#E8D8BF" stroke="#BBA98F" stroke-width="7"/>{"".join(segments)}</svg>'
        )

    def stage_trace(self, st: dict) -> str:
        if st.get("mode") == "document":
            document = self.stage_document_trace(st["parts"], continuous=st.get("continuous", False))
            outcomes = st.get("outcomes") or []
            if not outcomes:
                return document
            cards = "".join(
                f'<div id="{self.id(f"outcome{i}")}" class="pop" '
                'style="padding:18px 28px;border:3px solid #B9CCC3;border-radius:20px;'
                'background:#E8F2EC;color:#244E43;font-size:40px;font-weight:800;white-space:nowrap">'
                f'{esc(label)} <span aria-label="증가">↑</span></div>'
                for i, label in enumerate(outcomes)
            )
            return (
                f'<div style="width:100%;display:grid;justify-items:center;gap:36px">{document}'
                f'<div style="display:flex;gap:20px">{cards}</div></div>'
            )
        if st.get("mode") == "track":
            gap = 720 / (len(st["parts"]) - 1)
            parts = [f'<path id="{self.id("trace-track")}" d="M70 177H790" stroke="#B6C5BF" '
                     'stroke-width="10" stroke-linecap="round"/>']
            for i, part in enumerate(st["parts"]):
                x = 70 + i * gap
                y = 94 if i % 2 == 0 else 279
                font = min(37, int(136 / max(1, len(part.replace(" ", "")))))
                parts.append(
                    f'<path d="M{x} 177V{y + (23 if i % 2 == 0 else -39)}" stroke="#B6C5BF" stroke-width="4"/>'
                    f'<rect id="{self.id(f"segment{i}")}" x="{x-26}" y="151" width="52" height="52" rx="12" '
                    'fill="#FFFCF4" stroke="#78948D" stroke-width="4"/>'
                    f'<text x="{x}" y="{y}" text-anchor="middle" font-size="{font}" '
                    f'font-weight="800" fill="#23263C">{esc(part)}</text>'
                    f'<text id="{self.id(f"segment-status{i}")}" x="{x}" y="178" text-anchor="middle" '
                    'dominant-baseline="central" font-size="36" font-weight="800" fill="#FFFFFF"></text>'
                )
            return self.diagram_svg(parts, 340)
        parts = "".join(
            f'<div id="{self.id(f"segment{i}")}" class="paper" style="display:flex;align-items:center;'
            'justify-content:space-between;padding:19px 32px;min-height:112px;font-size:43px;font-weight:800;'
            'border:4px solid transparent;box-shadow:none">'
            f'<span>{esc(part)}</span><span id="{self.id(f"segment-status{i}")}" '
            'style="width:44px;text-align:center;color:#403A65;font-weight:800"></span></div>'
            for i, part in enumerate(st["parts"])
        )
        return f'<div style="width:91%;display:grid;gap:16px">{parts}</div>'

    def beat_trace(self, action: str, args: dict, t: float) -> None:
        if action == "outcome":
            self.appear(f'#{self.id(f"outcome{args["index"]}")}', t, 18)
            return
        if action == "frame_all":
            self.js.append(f'tl.to("#{self.id("document-frame")}", {{opacity:1,duration:.3}}, {t:.3f});')
            return
        if action == "scan_all":
            scan = self.id("document-scan")
            travel = len(self.p["stage"]["parts"]) * 126 - 21
            self.js.append(f'tl.fromTo("#{scan}", {{y:0,opacity:1}}, {{y:{travel},duration:1.65,ease:"none"}}, {t:.3f});')
            self.js.append(f'tl.to("#{scan}", {{opacity:0,duration:.22}}, {t + 1.65:.3f});')
            return
        i = args["index"]
        if self.p["stage"].get("mode") == "track":
            fill, mark = ("#8E4F3C", "–") if action == "skip" else ("#397463", "✓")
            self.js.append(f'tl.set("#{self.id(f"segment-status{i}")}", {{textContent:{json.dumps(mark)}}}, {t:.3f});')
            self.js.append(f'tl.to("#{self.id(f"segment{i}")}", '
                           f'{{attr:{{fill:"{fill}",stroke:"{fill}"}},duration:.3}}, {t:.3f});')
            return
        if self.p["stage"].get("mode") == "document":
            skip = action == "skip"
            fill = "#F8EDDE" if skip else "#DAEEE7"
            for element, values in (
                (f"document-paint{i}", f'attr:{{fill:"{fill}"}}'),
                (f"document-lines{i}", f"opacity:{0 if skip else 1}"),
                (f"document-gap{i}", f"opacity:{1 if skip else 0}"),
            ):
                self.js.append(f'tl.to("#{self.id(element)}", {{{values},duration:.3}}, {t:.3f});')
            return
        border, background, mark = ("#A53D43", "#FBE6E6", "×") if action == "skip" else ("#28745F", "#DFF1E8", "✓")
        self.js.append(f'tl.set("#{self.id(f"segment-status{i}")}", {{textContent:{json.dumps(mark)}}}, {t:.3f});')
        self.js.append(f'tl.to("#{self.id(f"segment{i}")}", '
                       f'{{borderColor:"{border}",backgroundColor:"{background}",'
                       f'opacity:{.75 if action == "skip" else 1},duration:.28}}, {t:.3f});')

    def stage_branch(self, st: dict) -> str:
        if st.get("mode") == "gate":
            parts = [
                '<path d="M316 238H429" fill="none" stroke="#AABCB6" stroke-width="7"/>',
                f'<path id="{self.id("branch-gate")}" d="M409 238l36-36 36 36-36 36z" '
                'fill="#C8DED7" stroke="#58746E" stroke-width="5"/>',
                self.diagram_card("branch-condition", st["condition"], 18, 189, 298, fill="#E1EAE7"),
            ]
            for i, label in enumerate(st["paths"]):
                y = 95 + i * 286
                parts.append(
                    f'<path id="{self.id(f"path-edge{i}")}" d="M470 238h27V{y}h53" '
                    'fill="none" stroke="#AABCB6" stroke-width="7" stroke-linejoin="round"/>'
                )
                parts.append(self.diagram_card(f"path{i}", label, 550, y-47, 293))
            parts.append(
                f'<path id="{self.id("branch-marker")}" d="M429 227h22v22h-22z" '
                'fill="#51458B" stroke="#FFFCF4" stroke-width="3" opacity="0"/>'
            )
            return self.diagram_svg(parts, 485)
        paths = "".join(
            f'<div id="{self.id(f"path{i}")}" class="paper" style="box-shadow:none;padding:28px 20px;'
            f'display:grid;place-items:center;min-height:145px;font-size:42px;font-weight:800">{esc(label)}</div>'
            for i, label in enumerate(st["paths"])
        )
        edges = "".join(
            f'<path id="{self.id(f"path-edge{i}")}" d="M400 0 V50 H{x} V104" '
            f'fill="none" stroke="#A598BA" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>'
            for i, x in enumerate((199, 601))
        )
        return (
            '<div style="width:100%;text-align:center">'
            '<div class="paper" style="display:inline-block;padding:27px 48px;background:#423582;'
            f'color:white;font-size:51px;font-weight:800">{esc(st["condition"])}</div>'
            f'<svg viewBox="0 0 800 110" preserveAspectRatio="none" style="width:100%;height:110px;display:block">{edges}</svg>'
            f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:18px">{paths}</div></div>'
        )

    def beat_branch(self, action: str, args: dict, t: float) -> None:
        if self.p["stage"].get("mode") == "gate":
            index = args["index"]
            for i in range(2):
                selected = i == index
                color = "#51458B" if selected else "#AABCB6"
                fill = "#DDD6F4" if selected else "#FFFCF4"
                self.js.append(f'tl.to("#{self.id(f"path-edge{i}")}", {{attr:{{stroke:"{color}"}},duration:.24}}, {t:.3f});')
                self.js.append(f'tl.to("#{self.id(f"path{i}")} > rect", {{attr:{{fill:"{fill}"}},duration:.28}}, {t+.25:.3f});')
            marker = self.id("branch-marker")
            self.js.append(f'tl.set("#{marker}", {{x:0,y:0,opacity:1}}, {t:.3f});')
            self.js.append(f'tl.to("#{marker}", {{x:57,duration:.12}}, {t:.3f});')
            self.js.append(f'tl.to("#{marker}", {{y:{-143 if index == 0 else 143},duration:.24}}, {t+.12:.3f});')
            self.js.append(f'tl.to("#{marker}", {{x:98,duration:.12}}, {t+.36:.3f});')
            return
        for i in range(2):
            selected = i == args["index"]
            background, color = ("#423582", "#FFFFFF") if selected else ("#FFFEFA", "#5F536D")
            self.js.append(f'tl.to("#{self.id(f"path{i}")}", '
                           f'{{backgroundColor:"{background}",color:"{color}",duration:.3}}, {t:.3f});')
            stroke = "#423582" if selected else "#D0C5DF"
            self.js.append(f'tl.to("#{self.id(f"path-edge{i}")}", {{attr:{{stroke:"{stroke}"}}, '
                           f'duration:.3}}, {t:.3f});')

    # ---- 영역과 슬롯 ----
    def stage_region(self, st: dict) -> str:
        self._region_slots = {}
        self._region_cards = {item["id"]: i for i, item in enumerate(st["items"])}
        if st.get("mode") == "tray":
            stride = 704 / st["capacity"]
            width = min(370, stride - 16)
            self._tray_positions = [430 + (i - (st["capacity"] - 1) / 2) * stride - width / 2
                                    for i in range(st["capacity"])]
            parts = [
                f'<path id="{self.id("region-tray")}" d="M59 169H801V325H59Z" '
                'fill="#E1EBE5" stroke="#58746E" stroke-width="5" stroke-linejoin="round"/>',
                f'<text x="430" y="142" text-anchor="middle" font-size="47" font-weight="800" '
                f'fill="#284D45">{esc(st["label"])}</text>',
            ]
            for x in self._tray_positions:
                parts.append(f'<rect x="{x}" y="200" width="{width}" height="94" rx="16" '
                             'fill="#EDF3EF" stroke="#78948D" stroke-width="3" stroke-dasharray="11 8"/>')
            for i, item in enumerate(st["items"]):
                parts.append(self.diagram_card(f"ri{i}", item["label"], 0, 0, width, shown=False))
            return self.diagram_svg(parts, 495)
        slots = "".join(
            f'<div id="{self.id(f"rslot{i}")}" style="position:absolute;top:{138 + i * 142}px;'
            'left:38px;right:38px;height:112px;border:3px dashed #B5A9CC;border-radius:22px"></div>'
            for i in range(st["capacity"])
        )
        cards = "".join(
            f'<div id="{self.id(f"ri{i}")}" class="paper" style="position:absolute;top:0;left:38px;right:38px;'
            'height:112px;display:grid;place-items:center;font-size:48px;font-weight:800;opacity:0">'
            f'{esc(item["label"])}</div>'
            for i, item in enumerate(st["items"])
        )
        height = 138 + st["capacity"] * 142 + 20
        return (
            f'<div id="{self.id("region")}" data-layout-allow-overlap '
            f'style="width:100%;height:{height}px;position:relative;border:7px solid #554887;'
            'border-radius:34px;background:#EFEAF7;box-sizing:border-box">'
            '<div style="margin:16px 20px;text-align:center;padding:22px;background:#423582;color:#fff;'
            f'border-radius:22px;font-size:52px;font-weight:800">{esc(st["label"])}</div>{slots}{cards}</div>'
        )

    def beat_region(self, action: str, args: dict, t: float) -> None:
        item = args["id"]
        selector = f'#{self.id(f"ri{self._region_cards[item]}")}'
        tray = self.p["stage"].get("mode") == "tray"
        if action == "insert":
            slot = args["slot"]
            self._region_slots[item] = slot
        else:
            slot = self._region_slots.pop(item)
            exit_position = "y: 365" if tray else "x: 145"
            self.js.append(f'tl.to("{selector}", {{{exit_position}, opacity: 0, duration: .24}}, {t:.3f});')
            if action == "remove":
                return
            item = args["with"]
            self._region_slots[item] = slot
            selector = f'#{self.id(f"ri{self._region_cards[item]}")}'
            t += .25 if tray else .16
        if tray:
            x = self._tray_positions[slot]
            self.js.append(f'tl.set("{selector}", {{x: {x}, y: 365, opacity: 0}}, {t:.3f});')
            self.js.append(f'tl.to("{selector}", {{y: 200, opacity: 1, duration: .36, ease: "power2.out"}}, {t:.3f});')
            return
        y = 138 + slot * 142
        self.js.append(f'tl.set("{selector}", {{x: -105, y: {y}, opacity: 0}}, {t:.3f});')
        self.js.append(f'tl.to("{selector}", {{x: 0, opacity: 1, duration: .36, ease: "power2.out"}}, {t:.3f});')

    # ---- 범용 무대(board): 전용 무대가 없는 관계를 카드·묶음·화살표로 그린다 ----
    def _bi_color(self, i: int) -> tuple[str, str]:
        """카드 색: 고리(ring)는 순서대로 단계 색, 나머지는 이 장의 색."""
        if (self.p["stage"].get("layout") == "ring"):
            k = i % 3 + 1
            return STEP[k], STEP_SOFT[k]
        return self.color, STEP_SOFT.get(self.step, "#FCE3E5")

    def _bi(self, i: int, it: dict) -> str:
        stamp = f'<div class="stamp" id="{self.id(f"s{i}")}"></div>'
        stage = self.p["stage"]
        default = "nodes" if stage.get("layout") == "ring" else "cards"
        if it.get("icon") and stage.get("mode", default) == "nodes":
            c, s = self._bi_color(i)
            return (f'<div class="bi node{self._pop}" id="{self.id(f"i{i}")}">{self.node(it["icon"], it["label"], c, s)}'
                    f'{stamp}</div>')
        return (f'<div class="bi paper{self._pop}" id="{self.id(f"i{i}")}"><div class="bl">{esc(it["label"])}</div>{stamp}</div>')

    def stage_board(self, st: dict) -> str:
        """layout: row | column | grid | ring(고리: 반복). groups는 점선 상자로 카드를 묶는다(포함·구성).
        links는 카드 사이 화살표(흐름·전달·반복). 카드 위치가 정해진 뒤 화살표를 그린다."""
        items, groups = st["items"], st.get("groups") or []
        acts = {b["action"] for b in self.spec.get("beats", [])}
        self._pop = " pop" if acts & {"show", "show_all", "insert", "replace"} else ""
        self._gpop = " pop" if acts & {"show", "show_all", "group", "insert", "replace"} else ""
        self._ix = {it["id"]: i for i, it in enumerate(items)}
        self._board_anchors = dict(self._ix)
        lay = st.get("layout", "row")
        in_group = {iid: g for g, grp in enumerate(groups) for iid in grp["ids"]}
        parts = []
        if lay == "ring":  # 고리 위에 노드를 고르게 놓고(12시 방향부터 시계 방향), 화살표는 원을 따라 그린다
            import math
            n, r, c0 = len(items), 300, 430
            self.js.append(f'gsap.set("#{self.id("board")} > .bi", {{xPercent: -50, yPercent: -50}});')
            ang = {it["id"]: -90 + 360 * i / n for i, it in enumerate(items)}
            gap = 30 if n <= 3 else 24

            def pt(deg):
                return c0 + r * math.cos(math.radians(deg)), c0 + r * math.sin(math.radians(deg))
            svg = [f'<circle cx="{c0}" cy="{c0}" r="{r}" fill="none" stroke="#E9DFCC" stroke-width="24"/>']
            for k, l in enumerate(st.get("links") or []):
                a0, a1 = ang[l["from"]] + gap, ang[l["to"]] - gap
                while a1 <= a0:
                    a1 += 360
                (x0, y0), (x1, y1) = pt(a0), pt(a1)
                col = "#2563EB" if st.get("link_color") == "blue" else self._bi_color(self._ix[l["from"]])[0]
                svg.append(f'<marker id="{self.id(f"am{k}")}" viewBox="0 0 12 12" refX="7" refY="6" markerWidth="4" markerHeight="4" '
                           f'orient="auto"><path d="M1 1.5L10 6L1 10.5z" fill="{col}"/></marker>'
                           f'<path class="arc" id="{self.id(f"arc{k}")}" pathLength="1" d="M{x0:.1f} {y0:.1f} A{r} {r} 0 '
                           f'{1 if a1 - a0 > 180 else 0} 1 {x1:.1f} {y1:.1f}" fill="none" stroke="{col}" stroke-width="13" '
                           f'stroke-linecap="round"/>')
                if l.get("label"):
                    mx, my = pt((a0 + a1) / 2)
                    lx, ly = c0 + (mx - c0) * 1.22, c0 + (my - c0) * 1.22
                    svg.append(f'<text id="{self.id(f"at{k}")}" x="{lx:.0f}" y="{ly:.0f}" text-anchor="middle" dominant-baseline="middle" '
                               f'font-family="Pretendard" font-weight="800" font-size="40" fill="{col}" opacity="0">{esc(l["label"])}</text>')
            parts.append(f'<svg class="track" viewBox="0 0 860 860">{"".join(svg)}</svg>')
            for i, it in enumerate(items):
                x, y = pt(ang[it["id"]])
                parts.append(self._bi(i, it).replace('class="bi ', f'style="left:{x:.0f}px;top:{y:.0f}px" class="bi ', 1))
        else:
            done = set()
            for i, it in enumerate(items):
                g = in_group.get(it["id"])
                if g is None:
                    parts.append(self._bi(i, it))
                elif g not in done:
                    done.add(g)
                    grp = groups[g]
                    inner = "".join(self._bi(self._ix[x], items[self._ix[x]]) for x in grp["ids"])
                    parts.append(f'<div class="grp{self._gpop}" id="{self.id(f"g{g}")}"><div class="gl" '
                                 f'style="background:{self.color}">{esc(grp["label"])}</div>{inner}</div>')
        links = st.get("links") or []
        if links and lay != "ring":
            self.root_extra += (f'<svg class="links" viewBox="0 0 {W} {H}"><defs><marker id="{self.id("ah")}" viewBox="0 0 10 10" '
                                f'refX="7" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">'
                                f'<path d="M0 0L10 5L0 10z" fill="{self.color}"/></marker></defs>'
                                + "".join(f'<line id="{self.id(f"ln{k}")}" stroke="{self.color}" stroke-width="9" '
                                          f'stroke-linecap="round" opacity="0"/>' for k in range(len(links))) + "</svg>"
                                + "".join(f'<div class="lkl" id="{self.id(f"lk{k}")}">{esc(l["label"])}</div>'
                                          for k, l in enumerate(links) if l.get("label")))
            # 카드 테두리에서 테두리로 잇는 좌표를 레이아웃이 끝난 뒤 계산한다
            pairs = [[self.id(f"i{self._ix[l['from']]}"), self.id(f"i{self._ix[l['to']]}")] for l in links]
            self.js.append(f'const LK_{self.cid} = {json.dumps(pairs)}.map(([a, b]) => edgeLine(a, b));')
        wide = " wide" if st.get("wide") else ""
        return f'<div class="board {lay}{wide}" id="{self.id("board")}">{"".join(parts)}</div>'

    def beat_board(self, a: str, args: dict, t: float):
        st = self.p["stage"]
        items, groups, links = st["items"], st.get("groups") or [], st.get("links") or []
        shown_g = self.__dict__.setdefault("_shown_g", set())
        in_group = {iid: g for g, grp in enumerate(groups) for iid in grp["ids"]}

        def show_group(g, at):
            if g not in shown_g:
                shown_g.add(g)
                self.appear(f'#{self.id(f"g{g}")}', at)

        if a in {"show", "insert"}:
            item = args["id"]
            i = self._ix[item]
            group = in_group.get(item)
            if group is not None:
                show_group(group, t)
                t += .1
            if a == "insert":
                self._board_anchors[item] = i
                selector = f'#{self.id(f"i{i}")}'
                self.js.append(f'tl.set("{selector}", {{x: -105, y: 0, scale: 1, opacity: 0}}, {t:.3f});')
                self.js.append(f'tl.to("{selector}", {{x: 0, opacity: 1, duration: .36, ease: "power2.out"}}, {t:.3f});')
            else:
                self.appear(f'#{self.id(f"i{i}")}', t)
        elif a in {"remove", "replace", "transfer"}:
            self.board_card_motion(a, args, t)
        elif a == "show_all":
            for g in range(len(groups)):
                show_group(g, t)
            for k in range(len(items)):
                self.appear(f'#{self.id(f"i{k}")}', t + .1 + k * .12)
        elif a == "group":
            show_group(args.get("index", 0), t)
        elif a == "link" and st.get("layout") == "ring":  # 원을 따라 화살표가 그려지고, 끝에 화살촉
            k = args.get("index", 0)
            arc = f'#{self.id(f"arc{k}")}'
            self.js.append(f'tl.to("{arc}", {{strokeDashoffset: 0, duration: .6, ease: "power2.inOut"}}, {t:.3f});')
            self.js.append(f'tl.set("{arc}", {{attr: {{"marker-end": "url(#{self.id(f"am{k}")})"}}}}, {t + .55:.3f});')
            if links[k].get("label"):
                self.js.append(f'tl.to("#{self.id(f"at{k}")}", {{opacity: 1, duration: .3}}, {t + .4:.3f});')
        elif a == "link":
            k = args.get("index", 0)
            ln, lk = f'#{self.id(f"ln{k}")}', f"LK_{self.cid}[{k}]"
            self.js.append(f'tl.set("{ln}", {{attr: {{x1: {lk}.x1, y1: {lk}.y1, x2: {lk}.x1, y2: {lk}.y1, '
                           f'"marker-end": "url(#{self.id("ah")})"}}, opacity: 1}}, {t:.3f});')
            self.js.append(f'tl.to("{ln}", {{attr: {{x2: {lk}.x2, y2: {lk}.y2}}, duration: .5, ease: "power3.out"}}, {t:.3f});')
            if links[k].get("label"):
                lid = self.id(f"lk{k}")
                self.js.append(f'tl.set("#{lid}", {{x: ({lk}.x1 + {lk}.x2) / 2 - document.getElementById("{lid}").offsetWidth / 2, '
                               f'y: ({lk}.y1 + {lk}.y2) / 2 - 60}}, 0);')
                self.js.append(f'tl.fromTo("#{lid}", {{opacity: 0}}, {{opacity: 1, duration: .3}}, {t + .35:.3f});')
        elif a == "highlight":
            i = self._ix[args["id"]]
            self.js.append(f'tl.to("#{self.id(f"i{i}")}", {{borderColor: "{self.color}", scale: 1.08, duration: .3}}, {t:.3f});')
        elif a in ("cross", "check"):
            i = self._ix[args["id"]]
            ok = a == "check"
            self.js.append(f'document.getElementById("{self.id(f"s{i}")}").innerHTML = {json.dumps(CHECK if ok else CROSS)};')
            self.js.append(f'tl.set("#{self.id(f"s{i}")}", {{backgroundColor: "{"#1E9E6A" if ok else "#E2505A"}"}}, 0);')
            self.stamp(f'#{self.id(f"s{i}")}', t)
            if not ok:
                self.js.append(f'tl.to("#{self.id(f"i{i}")}", {{opacity: .5, duration: .3}}, {t + .1:.3f});')

    def board_card_motion(self, action: str, args: dict, t: float) -> None:
        item = args["id"]
        current = self._board_anchors[item]
        origin_id = self.id(f"i{self._ix[item]}")
        origin = f"centerOf({json.dumps(origin_id)})"
        anchor_id = self.id(f"i{current}")
        if action in {"remove", "replace"}:
            self.js.append(f'tl.to("#{origin_id}", {{x: centerOf("{anchor_id}").x - {origin}.x + 110, '
                           f'opacity: 0, duration: .24}}, {t:.3f});')
        if action == "replace":
            other = args["with"]
            other_id = self.id(f"i{self._ix[other]}")
            self._board_anchors[other] = current
            dx = f'centerOf("{anchor_id}").x - centerOf("{other_id}").x'
            dy = f'centerOf("{anchor_id}").y - centerOf("{other_id}").y'
            self.js.append(f'tl.set("#{other_id}", {{x: {dx} - 85, y: {dy}, scale: 1, opacity: 0}}, {t + .16:.3f});')
            self.js.append(f'tl.to("#{other_id}", {{x: {dx}, opacity: 1, duration: .33}}, {t + .16:.3f});')
        elif action == "transfer":
            other = args["to"]
            dest = self.id(f'i{self._board_anchors[other]}')
            target = self.id(f'i{self._ix[other]}')
            self.js.append(f'tl.to("#{origin_id}", {{x: centerOf("{dest}").x - {origin}.x, '
                           f'y: centerOf("{dest}").y - {origin}.y, scale: .45, opacity: 0, '
                           f'duration: .52, ease: "power2.inOut"}}, {t:.3f});')
            self.js.append(f'tl.to("#{target}", {{scale: 1.14, duration: .15, repeat: 1, '
                           f'yoyo: true}}, {t + .48:.3f});')

    # ---- 핵심어: 무대 가운데에 크게 떴다가 무대 위쪽 작은 칩으로 남는다 ----
    def keyword(self, text: str, t: float, n: int) -> str:
        kid = self.id(f"kw{n}")
        units = sum(.35 if c.isspace() else .65 if c.isascii() else 1 for c in text)
        size = min(190, int(830 / max(1, units)))
        self.root_extra += (f'<div class="kw" id="{kid}"><span class="kwt" '
                            f'style="--c:{self.color};font-size:{size}px">{esc(text)}</span></div>')
        self.js.append(f'tl.fromTo("#{kid}", {{opacity: 0, scale: .4, y: 0}}, {{opacity: 1, scale: 1, duration: .5, ease: "back.out(1.8)"}}, {t:.3f});')
        self.js.append(f'tl.fromTo("#{self.id("stage")}", {{opacity: 1}}, {{opacity: .15, duration: .25}}, {t:.3f});')
        # 1.1초 머문 뒤 작아지며 무대 위쪽으로 올라가 칩이 되고, 무대가 다시 선명해진다
        self.js.append(f'tl.to("#{kid}", {{scale: .42, y: -520, duration: .45, ease: "power3.inOut"}}, {t + 1.1:.3f});')
        self.js.append(f'tl.to("#{self.id("stage")}", {{opacity: 1, duration: .3}}, {t + 1.2:.3f});')
        return f"#{kid}"

    def motion_objects(self, duration: float) -> tuple[str, list[str]]:
        markup, selectors = [], []
        beats = self.spec.get("beats", [])
        for i, motion in enumerate(self.spec.get("object_motions", [])):
            start, end = motion["start"], motion["end"]
            index = motion["beat_index"]
            if index is not None and index >= len(beats):
                continue
            at = (beats[index].get("at_sec") or 0) if index is not None else 0
            at = min(max(0, at), max(0, duration - .42))
            length = min(motion["duration_sec"], max(.1, duration - .22 - at))
            size = motion["size"]
            opacity = int(motion["starts_visible"])
            object_id = self.id(f"object{i}")
            markup.append(
                f'<svg id="{object_id}" viewBox="0 0 100 100" aria-hidden="true" '
                f'style="position:absolute;left:{start["x"] - size / 2}px;top:{start["y"] - size / 2}px;'
                f'width:{size}px;height:{size}px;opacity:{opacity};pointer-events:none">'
                f'{OBJECT_ART[motion["shape"]]}</svg>'
            )
            selector = f"#{object_id}"
            selectors.append(selector)
            self.js.append(
                f'tl.to("{selector}", {{x: {end["x"] - start["x"]}, y: {end["y"] - start["y"]}, '
                f'scale: {motion["end_scale"]}, opacity: 1, duration: {length:.3f}, ease: "power2.inOut"}}, {at:.3f});'
            )
        return "".join(markup), selectors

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
            if b["action"] != "motion":
                getattr(self, f"beat_{kind}")(b["action"], b.get("args", {}), t)
        dur = self.spec["duration_sec"]
        objects, motion_selectors = self.motion_objects(dur)
        fade = json.dumps([f"#{self.id('stage')}", *kw, *motion_selectors])
        art = ""
        layer_style = ""
        stage_style = ""
        chat_style = ""
        scene_scale = 1
        if self.illustration:
            x, y, width, height = ILLUSTRATION_RECT
            art_id = self.id("illustration")
            art = (f'<img id="{art_id}" src="{esc(self.illustration)}" alt="" '
                   f'style="position:absolute;left:{x}px;top:{y}px;width:{width}px;height:{height}px;'
                   'object-fit:cover">')
            if kind == "chat":
                top = hook_dialogue_top(self.project / self.illustration) if self.idx == 1 else 120
                bottom = H - top - 480 if self.idx == 1 else H - ILLUSTRATED_CHAT_END + 36
                stage_style = f"top:{top}px;bottom:{bottom}px;justify-content:flex-start"
                chat_style = """
                  .stage .chat { gap: 18px; }
                  .stage .msg.user { flex-direction: row; }
                  .stage .msg.ai { flex-direction: row; justify-content: flex-end; }
                  .stage .msg .av { display: none; }
                  .stage .msg .bubble { border-radius: 42px; box-shadow: none; }
                  .stage .msg.user .bubble { background: #FFFEFA; color: #1D2130; }
                  .stage .msg.ai .bubble { background: #3D348A; color: #fff; }
                """
            elif self.idx == 1:
                layer_style = "visibility:hidden"
            else:
                scene_scale = .8
                layer_style = "transform:translateY(320px) scale(.8);transform-origin:47.5% 0"
            if self.idx == 1 and objects:
                objects = f'<div style="visibility:hidden">{objects}</div>'
            if self.idx == 1 or not objects:
                self.js.append(f'tl.fromTo("#{art_id}", {{scale: 1}}, '
                               f'{{scale: 1.025, duration: {max(0.1, dur - .22):.3f}, ease: "none"}}, 0);')
            fade = fade[:-1] + f', "#{art_id}"]'
        return f"""<template>
  <style>{CSS}{chat_style}</style>
  <div id="root" data-composition-id="{self.cid}" data-width="{W}" data-height="{H}"{' style="overflow:hidden"' if art else ''}>
    {art}
    {objects}
    <div id="{self.id("graphics")}" style="position:absolute;inset:0;{layer_style}">
      <div class="stage" id="{self.id("stage")}" style="{stage_style}">{stage_html}</div>
      {self.root_extra}
    </div>
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    const graphics = document.getElementById("{self.id("graphics")}");
    const sceneScale = {scene_scale};
    function centerOf(id) {{
      const r = document.getElementById(id).getBoundingClientRect();
      const o = graphics.getBoundingClientRect();
      return {{ x: (r.left - o.left + r.width / 2) / sceneScale, y: (r.top - o.top + r.height / 2) / sceneScale }};
    }}
    function edgeLine(a, b) {{  // 두 카드의 테두리에서 테두리로 잇는 선분(가운데끼리 잇되 카드 안쪽은 뺀다)
      const o = graphics.getBoundingClientRect();
      const ra = document.getElementById(a).getBoundingClientRect(), rb = document.getElementById(b).getBoundingClientRect();
      const ca = {{ x: ra.left - o.left + ra.width / 2, y: ra.top - o.top + ra.height / 2 }};
      const cb = {{ x: rb.left - o.left + rb.width / 2, y: rb.top - o.top + rb.height / 2 }};
      const dx = cb.x - ca.x, dy = cb.y - ca.y;
      const cut = (r) => Math.min(Math.abs((r.width / 2 + 18) / (dx || 1e-6)), Math.abs((r.height / 2 + 18) / (dy || 1e-6)));
      const ta = cut(ra), tb = cut(rb);
      return {{ x1: (ca.x + dx * ta) / sceneScale, y1: (ca.y + dy * ta) / sceneScale,
               x2: (cb.x - dx * tb) / sceneScale, y2: (cb.y - dy * tb) / sceneScale }};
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


def build_project(specs: list[dict], audio: dict[int, dict], out: Path,
                  illustrations: dict[int, Path] | None = None) -> float:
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

    art_paths = {}
    for sid, source in (illustrations or {}).items():
        asset = out / "assets" / "illustrations" / f"scene_{sid:02d}.png"
        asset.parent.mkdir(exist_ok=True)
        shutil.copyfile(source, asset)
        art_paths[sid] = asset.relative_to(out).as_posix()

    hosts, audios, t = [], [], 0.0
    for i, spec in enumerate(specs, 1):
        sc = Scene(spec, i, len(specs), out, art_paths.get(spec["scene_id"]))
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
      html, body {{ width: {W}px; height: {H}px; overflow: hidden; background: {PAPER}; }}
      #root {{ position: relative; width: 100%; height: 100%; }}
      /* 종이 배경은 영상 내내 그대로 (장이 바뀌어도 바탕은 끊기지 않는다) */
      .bg {{ position: absolute; inset: 0; z-index: 0; background: linear-gradient(180deg, #F8F1E4 0%, {PAPER} 100%); }}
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
