"""대본 규칙 검사: 사람 검토로 확정한 말투·연결 규칙 중 코드로 확실히 잡을 수 있는 것.

대본 작가의 출력 검증에 들어가서, 어기면 편집장(LLM)에게 가기 전에 작가에게 바로 돌려보낸다.
문맥을 봐야 하는 규칙(관통 예시와 개념 연결, 새 대상의 이유, 없는 대상을 "그 ~"로 가리키기)은 편집장이 본다.
오탐으로 좋은 대본을 돌려보내지 않도록, 틀린 경우가 분명한 모양만 잡는다.
"""

from __future__ import annotations

import re

# 직접 겪은 일을 전하는 어미. 화자는 설명하는 사람이다
_EXPERIENCE = re.compile(r"(더라고요|더라구요|더라[.,!?\s]|더라$|했었어요|었었어요|았었어요|제가 해 봤|제가 해봤)")
# 직접 겪은 과거를 전하는 연결(물었더니 → 물으면)
_DEONI = re.compile(r"(었더니|았더니|였더니|했더니)")
# 문어체 문장 끝
_WRITTEN = re.compile(r"(한다|된다|이다|있다|없다|않는다|했다)[.!?]?$")
# 부정으로 끝나는 문장(뒤에 "대신"이 올 수 있음)
_NEGATION = ("않", "아니", "없", "못", "안 ")
_SENT = re.compile(r"(?<=[.?!])\s+")


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT.split(text.strip()) if s.strip()]


def _ending(sent: str) -> str:
    """문장 끝 어미 두 글자(문장부호 뺌). 예: '토큰이라고 해요.' → '해요'"""
    return re.sub(r"[.?!,\s]+$", "", sent)[-2:]


def check_script(narrations: list[str], mnemonic: list[str] | None = None,
                 pronounce: dict[str, str] | None = None) -> list[str]:
    """장면 내레이션 목록(1번부터 순서대로)을 검사해 고칠 점을 돌려준다. 비어 있으면 통과."""
    errs: list[str] = []
    all_sents: list[tuple[int, str]] = []
    for sid, text in enumerate(narrations, 1):
        sents = sentences(text)
        all_sents += [(sid, s) for s in sents]
        if m := _EXPERIENCE.search(text):
            errs.append(f"장면 {sid}: '{m.group(1).strip()}'는 직접 겪은 일을 전하는 말투입니다. 화자는 설명하는 사람이니 "
                        "시청자에게 묻거나(~본 적 있으시죠?) 일반적인 사실로(~알려 줘요) 쓰세요.")
        if m := _DEONI.search(text):
            errs.append(f"장면 {sid}: '{m.group(1)}'는 직접 겪은 과거처럼 들립니다. '~하면'으로 일반적인 일로 쓰세요"
                        "(물었더니 지어냈어요 → 물으면 지어내곤 해요).")
        for s in sents:
            if _WRITTEN.search(s):
                errs.append(f"장면 {sid}: '{s}'는 문어체로 끝납니다. 말하듯 '~해요', '~죠'로 쓰세요.")
            if re.search(r"(?<!더라)고요[.!?]?$", s):  # 더라고요는 위 경험담 규칙이 잡는다
                errs.append(f"장면 {sid}: '{s}'처럼 '~고요'로 흐리게 덧붙이지 말고, 제한이면 '다만 ~해요'로 따로 말하세요.")
        # 장 사이 "대신": 앞 장이 하지 않는 것(부정)으로 끝나야 한다
        if sid > 1 and text.lstrip().startswith("대신"):
            prev = sentences(narrations[sid - 2])
            last = prev[-1] if prev else ""
            if not any(n in last for n in _NEGATION) or last.rstrip(".!? ").endswith("거든요"):
                errs.append(f"장면 {sid}: '대신'은 앞 장이 '~하지 않아요'처럼 하지 않는 것으로 끝날 때만 씁니다. "
                            f"앞 장 끝 문장: '{last}'. 접속어를 바꾸거나 앞 문장을 고치세요.")
        # 외우기 공식 낱말 바로 뒤에 서술격 조사(자신 있게예요)
        for w in mnemonic or []:
            if w and re.search(re.escape(w) + r"(예요|이에요|입니다|이죠)", text):
                errs.append(f"장면 {sid}: 외우기 공식 '{w}' 뒤에 '예요/이에요'를 바로 붙이지 마세요"
                            "(자신 있게예요 → 자신 있게 지어내는 거예요).")
        # 약어를 한글 발음으로 적기(래그). 읽는 법은 음성 단계가 처리하고, 자막에는 원문이 나와야 한다
        for src, spoken in (pronounce or {}).items():
            if re.fullmatch(r"[A-Za-z]{2,}", src) and spoken in text:
                errs.append(f"장면 {sid}: '{spoken}' 대신 '{src}'로 쓰세요. 읽는 법은 음성 단계가 처리합니다.")
    # 같은 어미가 세 문장 연속
    for i in range(len(all_sents) - 2):
        trio = all_sents[i:i + 3]
        ends = {_ending(s) for _, s in trio}
        if len(ends) == 1:
            errs.append(f"장면 {trio[0][0]}~{trio[2][0]}: 세 문장 연속 '~{ends.pop()}'로 끝납니다. 어미를 섞으세요"
                        "(~거든요, ~죠, ~잖아요, ~는 거예요).")
            break
    return errs


def check_mnemonic(mnemonic: list[str] | None) -> list[str]:
    """개요 단계: 외우기 공식 낱말이 문장 안에서 문법이 맞게 쓰일 수 있는지."""
    return [f"외우기 공식 '{w}'는 연결 어미(~는데)로 끝나 문장 안에서 쓰기 어렵습니다(모르는데 → 모르는 걸)."
            for w in mnemonic or [] if re.search(r"(는데|은데|ㄴ데)$", w)]
