"""Original lecture files shared by the web app and video jobs."""

from __future__ import annotations

import hashlib
import re
import tempfile
import zipfile
from functools import lru_cache
from xml.etree import ElementTree
from pathlib import Path
from typing import BinaryIO

import pymupdf

SOURCE_TYPES = {".pdf", ".pptx"}
MAX_SOURCE_SIZE = 100 * 1024 * 1024
SOURCE_ID = re.compile(r"[0-9a-f]{64}")


class SourceLibrary:
    def __init__(self, root: Path):
        self.root = root
        root.mkdir(parents=True, exist_ok=True)

    def path(self, source_id: str) -> Path | None:
        if not SOURCE_ID.fullmatch(source_id):
            return None
        folder = self.root / source_id
        if not folder.is_dir() or folder.is_symlink():
            return None
        return next((p for p in folder.iterdir() if p.is_file() and not p.is_symlink()), None)

    @staticmethod
    def _entry(path: Path) -> dict:
        stat = path.stat()
        return {"id": path.parent.name, "name": path.name, "size": stat.st_size, "added_at": stat.st_mtime}

    def list(self) -> list[dict]:
        files = (self.path(folder.name) for folder in self.root.iterdir())
        return sorted((self._entry(path) for path in files if path),
                      key=lambda entry: (-entry["added_at"], entry["name"]))

    def search_context(self, question: str) -> str:
        terms = set(re.findall(r"[a-z0-9가-힣]{2,}", question.lower()))
        terms -= {"영상", "만들어", "해주세요", "해줘", "강의자료", "자료", "설명", "알려줘"}
        rows = []
        for entry in self.list():
            path = self.path(entry["id"])
            if path is None:
                continue
            pages = _source_text(path, entry["added_at"])
            ranked = sorted(enumerate(pages, 1), key=lambda item: -sum(
                term in item[1].lower() for term in terms
            ))
            excerpts = " | ".join(f"p.{page} {body[:420]}" for page, body in ranked[:3] if body)
            rows.append(f"- {entry['id']} {entry['name']} | {excerpts}")
        return "\n".join(rows) or "(자료 없음)"

    def import_file(self, path: Path) -> dict:
        with path.open("rb") as stream:
            return self.add(path.name, stream)

    def add(self, name: str, stream: BinaryIO) -> dict:
        name = name.replace("\\", "/").rsplit("/", 1)[-1]
        suffix = Path(name).suffix.lower()
        if suffix not in SOURCE_TYPES:
            raise ValueError("참고자료는 PDF나 PPTX만 올릴 수 있어요.")
        if any(ord(char) < 32 for char in name) or len(name.encode("utf-8")) > 255:
            raise ValueError("파일 이름이 너무 길거나 지원하지 않는 문자가 있어요.")

        digest, size = hashlib.sha256(), 0
        with tempfile.TemporaryDirectory(dir=self.root, prefix=".incoming-") as tmp:
            incoming = Path(tmp)
            candidate = incoming / name
            with candidate.open("wb") as out:
                while chunk := stream.read(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_SOURCE_SIZE:
                        raise ValueError("파일 하나는 100MB까지 올릴 수 있어요.")
                    out.write(chunk)
                    digest.update(chunk)
            self._verify(candidate, suffix)
            source_id = digest.hexdigest()
            try:
                incoming.rename(self.root / source_id)
            except OSError:
                if not self.path(source_id):
                    raise
            path = self.path(source_id)
            if path is None:
                raise OSError("저장한 자료를 찾지 못했어요.")
            return self._entry(path)

    @staticmethod
    def _verify(path: Path, suffix: str) -> None:
        if suffix == ".pdf":
            with path.open("rb") as stream:
                if b"%PDF-" in stream.read(1024):
                    return
        else:
            try:
                with zipfile.ZipFile(path) as archive:
                    if "ppt/presentation.xml" in archive.namelist():
                        return
            except zipfile.BadZipFile:
                pass
        raise ValueError("파일 내용이 확장자와 맞는 PDF 또는 PPTX인지 확인해 주세요.")


@lru_cache(maxsize=64)
def _source_text(path: Path, modified_at: float) -> tuple[str, ...]:
    """Read searchable text without invoking the video pipeline or OCR."""
    try:
        if path.suffix.lower() == ".pdf":
            with pymupdf.open(path) as pdf:
                return tuple(" ".join(page.get_text().split()) for page in pdf)
        with zipfile.ZipFile(path) as archive:
            slides = [name for name in archive.namelist() if re.fullmatch(r"ppt/slides/slide[0-9]+\.xml", name)]
            slides.sort(key=lambda name: int(Path(name).stem[5:]))
            return tuple(" ".join(node.text or "" for node in ElementTree.fromstring(archive.read(slide))
                                  .iter("{http://schemas.openxmlformats.org/drawingml/2006/main}t"))
                         for slide in slides)
    except (OSError, RuntimeError, ValueError, zipfile.BadZipFile, ElementTree.ParseError):
        return ()
