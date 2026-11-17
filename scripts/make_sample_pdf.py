"""개발용 샘플 강의자료 PDF(스택) 생성: uv run python scripts/make_sample_pdf.py"""

from pathlib import Path

import pymupdf

PAGES = [
    "자료구조 3강: 스택 (Stack)\n\n스택은 한쪽 끝에서만 데이터를 넣고 뺄 수 있는 선형 자료구조이다.\n"
    "가장 나중에 들어온 데이터가 가장 먼저 나온다. 이를 LIFO(Last In, First Out)라고 한다.",
    "스택의 연산\n\n- push(x): 맨 위(top)에 x를 추가한다.\n- pop(): 맨 위의 원소를 제거하고 반환한다.\n"
    "- peek(): 맨 위의 원소를 제거하지 않고 반환한다.\n- isEmpty(): 비어 있는지 확인한다.\n\n"
    "모든 연산의 시간 복잡도는 O(1)이다.",
    "스택의 활용\n\n- 함수 호출 스택(call stack)\n- 웹 브라우저의 뒤로 가기\n- 편집기의 실행 취소(undo)\n"
    "- 괄호 검사, 후위 표기식 계산",
]


def main() -> None:
    out = Path(__file__).resolve().parent.parent / "samples" / "stack_lecture.pdf"
    out.parent.mkdir(exist_ok=True)
    doc = pymupdf.open()
    font = "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"
    for text in PAGES:
        page = doc.new_page()
        page.insert_font(fontname="noto", fontfile=font)
        page.insert_textbox(pymupdf.Rect(60, 60, 540, 780), text, fontname="noto", fontsize=14)
    doc.save(out)
    print(out)


if __name__ == "__main__":
    main()
