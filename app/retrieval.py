"""Rank passages from an individual job's reference material."""

from math import isfinite, sqrt

from app.adapters.llm import LLM
from app.job import Job
from app.schemas import SourcePage

CHUNK_SIZE = 1600


def passage_chunks(pages: list[SourcePage]) -> list[SourcePage]:
    chunks = []
    for page in pages:
        remaining = page.markdown.strip()
        while len(remaining) > CHUNK_SIZE:
            end = remaining.rfind("\n\n", CHUNK_SIZE // 2, CHUNK_SIZE + 1)
            if end == -1:
                end = remaining.rfind("\n", CHUNK_SIZE // 2, CHUNK_SIZE + 1)
            if end == -1:
                end = remaining.rfind(" ", CHUNK_SIZE // 2, CHUNK_SIZE + 1)
            if end == -1:
                end = CHUNK_SIZE
            chunks.append(SourcePage(page=page.page, markdown=remaining[:end].rstrip()))
            remaining = remaining[end:].lstrip()
        if remaining:
            chunks.append(SourcePage(page=page.page, markdown=remaining))
    return chunks


def rank_passages(llm: LLM, job: Job, model: str, query: str,
                  chunks: list[SourcePage]) -> list[SourcePage]:
    query_vector, *vectors = llm.embed(job, model, [query, *(chunk.markdown for chunk in chunks)])

    def normalize(vector: list[float]) -> list[float]:
        norm = sqrt(sum(value * value for value in vector))
        if len(vector) != len(query_vector) or not norm or not isfinite(norm):
            raise ValueError("임베딩 벡터가 비어 있거나 형식이 올바르지 않습니다.")
        return [value / norm for value in vector]

    query_unit = normalize(query_vector)
    scored = [
        (sum(a * b for a, b in zip(query_unit, normalize(vector), strict=True)), chunk)
        for chunk, vector in zip(chunks, vectors, strict=True)
    ]
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [chunk for _, chunk in scored]
