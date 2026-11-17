"""강의자료(PDF/PPTX) → 페이지별 Markdown.

PPTX는 LibreOffice로 PDF로 바꾼 뒤 같은 경로로 처리한다.
수식·도표 페이지를 비전 LLM으로 옮기는 단계는 이후에 추가한다.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pymupdf

from app.schemas import SourcePage


def pptx_to_pdf(pptx: Path, out_dir: Path) -> Path:
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice is None:
        raise RuntimeError("LibreOffice(soffice)가 없어 PPTX를 변환할 수 없습니다.")
    subprocess.run(
        [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(pptx)],
        check=True,
        capture_output=True,
        timeout=180,
    )
    pdf = out_dir / (pptx.stem + ".pdf")
    if not pdf.exists():
        raise RuntimeError(f"PPTX 변환 결과가 없습니다: {pdf}")
    return pdf


def parse_pdf(pdf: Path) -> list[SourcePage]:
    try:
        import pymupdf4llm

        chunks = pymupdf4llm.to_markdown(str(pdf), page_chunks=True)
        pages = []
        for i, ch in enumerate(chunks):
            meta = ch.get("metadata", {}) if isinstance(ch, dict) else {}
            page_no = meta.get("page") or meta.get("page_number") or i + 1
            text = ch.get("text", "") if isinstance(ch, dict) else str(ch)
            pages.append(SourcePage(page=int(page_no), markdown=text.strip()))
        if any(p.markdown for p in pages):
            return pages
    except Exception:
        pass  # 아래의 단순 텍스트 추출로 대체

    with pymupdf.open(pdf) as doc:
        return [SourcePage(page=i + 1, markdown=page.get_text().strip()) for i, page in enumerate(doc)]


def parse_source(path: Path, work_dir: Path) -> list[SourcePage]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return parse_pdf(path)
    if suffix == ".pptx":
        return parse_pdf(pptx_to_pdf(path, work_dir))
    raise ValueError(f"지원하지 않는 형식입니다: {suffix} (PDF, PPTX만 지원)")
