"""디자인 규칙 한 곳: 색, 글꼴, 크기 단계, 간격, 안전 영역.

모든 템플릿은 여기 값만 쓴다. 장면마다 색이나 크기를 새로 정하지 않아야 영상 전체가 한 벌로 보인다.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FONTS_DIR = ROOT / "assets" / "fonts"

# ---- 글꼴 ----
FONT = "Pretendard"
FONT_FILES = ["Pretendard-Regular.otf", "Pretendard-SemiBold.otf", "Pretendard-Bold.otf",
              "Pretendard-ExtraBold.otf"]

# ---- 색 (밝은 아이보리 테마) ----
BG_TOP = "#FCF9F2"      # 배경 위쪽 (아이보리)
BG_BOTTOM = "#F3EDE2"   # 배경 아래쪽 (살짝 짙은 아이보리)
BG_LIGHT = "#FFFFFF"    # 배경 위쪽에 은은하게 까는 빛
ACCENT = "#2F6BF2"      # 강조: 지금 보는 것, 흐름, 화살표
GOOD = "#1FA971"        # 맞아요, 체크
BAD = "#E5484D"         # 아니에요, X
WARM = "#F2A93B"        # 두 번째 강조 (질문, 사용자)
TEXT = "#1D2130"        # 본문 글자
SUBTLE = "#8A8F9E"      # 흐린 글자, 구분선
SURFACE = "#FFFFFF"     # 카드 바탕
SURFACE_EDGE = "#E6DFD2"  # 카드 테두리
SHADOW = "#6B5A3E"      # 그림자 (따뜻한 갈색 계열이 아이보리 위에서 자연스럽다)
SHADOW_OPACITY = 0.12
GLOW = "#FFD98A"        # 주인공 뒤 빛

DIM = 0.35              # 지금 말하지 않는 요소의 불투명도

# ---- 크기 단계 (아이콘 높이) ----
HERO = 2.7      # 장면의 주인공 하나
MAIN = 1.5      # 같은 비중의 요소들
MINOR = 1.15    # 조연
TOKEN = 0.6     # 날아다니는 소품

# ---- 글자 크기 단계 ----
T_TITLE = 64    # 장면 제목
T_HERO = 84     # 타이틀 카드 큰 제목
T_LABEL = 36    # 카드 라벨
T_BODY = 42     # 말풍선, 항목

# ---- 간격 단위: 모든 여백은 GAP의 배수 ----
GAP = 0.25
RADIUS = 0.36   # 카드 모서리

# ---- 화면 영역 (9×16, 가운데가 원점) ----
# 위에서부터: 제목 → 본문 → 자막 상자 → 쇼츠 UI(채널명·설명, 비워 둠)
# (예전의 키워드 캡션 줄은 자막과 내용이 겹쳐서 없앴다)
SAFE_W = 8.0
HEADER_Y = 6.0
CONTENT_TOP, CONTENT_BOTTOM = 4.8, -3.3
CONTENT_MID = (CONTENT_TOP + CONTENT_BOTTOM) / 2
# 자막 상자 자리(최종 합성에서 libass로 그린다). 두 줄이 되어도 이 띠 안에 들어온다.
SUBTITLE_Y = -4.6               # 자막 한 줄의 가운데 (화면 위에서 79%)
SUBTITLE_TOP, SUBTITLE_BOTTOM = -4.0, -5.2
# 그 아래(-5.2 ~ -8, 화면 아래 18%)는 쇼츠의 채널명·설명 글이 덮는 자리라 비워 둔다.
# 쇼츠 화면 오른쪽에는 좋아요·댓글 버튼이 겹친다. 본문 요소는 이 x를 넘지 않는다.
SAFE_LEFT, SAFE_RIGHT = -3.9, 3.5

# 자막 상자 모양
SUB_FONT_PX = 76        # 1080×1920 기준 글자 크기
SUB_TEXT = "#FFFFFF"    # 자막 글자 색
SUB_BOX = "#1D2130"     # 상자 색 (배경이 밝아서 어두운 상자가 잘 보인다)
SUB_BOX_ALPHA = 0.92    # 상자 불투명도
SUB_PAD_PX = 22         # 글자와 상자 테두리 사이


_registered = False


def register_fonts() -> None:
    """프로젝트 안의 Pretendard를 Pango에 등록한다(시스템에 설치하지 않아도 된다)."""
    global _registered
    if _registered:
        return
    import manimpango

    for f in FONT_FILES:
        p = FONTS_DIR / f
        if p.exists():
            manimpango.register_font(str(p))
    _registered = True
