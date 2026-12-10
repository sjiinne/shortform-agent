"""OpenRouter 호출은 전부 이 파일을 거친다 (비용 기록, 예산 상한, 출력 검증을 한곳에서).

structured()는 JSON 스키마를 지정해 호출하고 pydantic으로 검증한다.
검증에 실패하거나 validate()가 오류를 돌려주면, 오류를 모델에게 보여주고 다시 받는다.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
from typing import Callable, TypeVar

from pydantic import BaseModel, ValidationError

from app.job import ROOT, Job

M = TypeVar("M", bound=BaseModel)
log = logging.getLogger("llm")

PROMPTS = ROOT / "app" / "prompts"


class BudgetExceeded(RuntimeError):
    pass


def prompt(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8")


def _extract_json(text: str) -> str:
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        return m.group(1)
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=0)
    return text[start:]


def _with_cache(messages: list) -> list:
    """시스템 프롬프트와 첫 사용자 메시지(재시도해도 바뀌지 않는 앞부분)에 캐시 표시를 단다.

    검증 실패로 재시도하면 같은 앞부분을 다시 보내므로 캐시 읽기(입력 단가의 약 10%)로 처리된다.
    첫 호출은 캐시 쓰기(약 125%)라, 재시도가 잦은 역할에만 켠다.
    """
    out = []
    for i, m in enumerate(messages):
        if i < 2 and isinstance(m["content"], str):
            out.append({"role": m["role"], "content": [
                {"type": "text", "text": m["content"], "cache_control": {"type": "ephemeral"}}]})
        else:
            out.append(m)
    return out


class LLM:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self._client = None
        self.last_annotations: list[dict] = []

    @property
    def client(self):
        if self._client is None:
            from openai import OpenAI

            key = os.environ.get(self.cfg["openrouter"]["api_key_env"])
            if not key:
                raise RuntimeError(
                    "OPENROUTER_API_KEY가 없습니다. 프로젝트 폴더의 .env 파일에 "
                    "OPENROUTER_API_KEY=... 를 추가하세요.")
            self._client = OpenAI(base_url=self.cfg["openrouter"]["base_url"], api_key=key)
        return self._client

    def model_for(self, role: str) -> str:
        return self.cfg["agents"][role]["model"]

    def _check_budget(self, job: Job) -> None:
        limit = self.cfg["budget"]["per_video_usd"]
        if job.total_cost() >= limit:
            raise BudgetExceeded(f"영상 1편 예산 ${limit}를 넘었습니다 (현재 ${job.total_cost():.3f}).")

    def generate_illustration(self, job: Job, model: str, text: str, reference: bytes,
                              style_references: tuple[bytes, ...] = ()) -> bytes:
        self._check_budget(job)
        content = [{"type": "text", "text": text}]
        for frame in (*style_references, reference):
            if frame:
                url = "data:image/png;base64," + base64.b64encode(frame).decode("ascii")
                content.append({"type": "image_url", "image_url": {"url": url}})
        response = self.client.with_options(max_retries=0).chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": content}],
            extra_body={
                "modalities": ["image", "text"],
                "image_config": {"aspect_ratio": "9:16", "image_size": "1K"},
                "provider": {"allow_fallbacks": False},
                "usage": {"include": True},
            },
            timeout=120.0,
        )
        usage = response.usage
        job.add_cost("illustration", float(getattr(usage, "cost", 0) or 0),
                     getattr(usage, "prompt_tokens", 0) or 0,
                     getattr(usage, "completion_tokens", 0) or 0)
        message = response.choices[0].message.model_dump()
        images = message.get("images") or []
        url = (images[0].get("image_url") or {}).get("url", "") if images else ""
        header, _, encoded = url.partition(",")
        if header != "data:image/png;base64":
            raise ValueError("이미지 모델이 PNG를 반환하지 않았습니다.")
        return base64.b64decode(encoded, validate=True)

    def embed(self, job: Job, model: str, texts: list[str]) -> list[list[float]]:
        vectors = []
        batch_size = 16
        price = self.cfg.get("research", {}).get("embedding_usd_per_million_tokens", 0.0)
        for start in range(0, len(texts), batch_size):
            self._check_budget(job)
            batch = texts[start:start + batch_size]
            response = self.client.embeddings.create(
                model=model, input=batch, encoding_format="float", timeout=20.0,
            )
            usage = response.usage
            tokens = getattr(usage, "prompt_tokens", 0) or 0
            reported_cost = getattr(usage, "cost", None)
            cost = float(reported_cost) if reported_cost is not None else tokens * price / 1_000_000
            job.add_cost("research_embeddings", cost, tokens)
            ordered = sorted(response.data, key=lambda item: item.index)
            if [item.index for item in ordered] != list(range(len(batch))):
                raise ValueError("임베딩 응답의 인덱스가 요청과 일치하지 않습니다.")
            vectors.extend(item.embedding for item in ordered)
        return vectors

    def _call(self, job: Job, role: str, model: str, messages: list, out_cls: type[BaseModel],
              use_schema: bool):
        self._check_budget(job)
        kwargs = {}
        if use_schema:
            kwargs["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": out_cls.__name__, "schema": out_cls.model_json_schema()},
            }
        acfg = self.cfg["agents"][role]
        extra: dict = {"usage": {"include": True}}
        if acfg.get("reasoning"):  # OpenRouter 공통 추론 강도: low | medium | high
            extra["reasoning"] = {"effort": acfg["reasoning"]}
        if acfg.get("cache"):
            messages = _with_cache(messages)
        if acfg.get("web"):  # OpenRouter 웹 검색 플러그인 (engine, max_results, include_domains ...)
            extra["plugins"] = [{"id": "web", **acfg["web"]}]
        if "max_tokens" in acfg:
            kwargs["max_tokens"] = acfg["max_tokens"]
        client = self.client
        if "max_retries" in acfg:
            client = client.with_options(max_retries=acfg["max_retries"])
        resp = client.chat.completions.create(
            model=model, messages=messages, temperature=0.4, extra_body=extra, **kwargs,
        )
        usage = resp.usage
        cost = float(getattr(usage, "cost", 0.0) or 0.0) if usage else 0.0
        total = job.add_cost(role, cost, getattr(usage, "prompt_tokens", 0) or 0,
                             getattr(usage, "completion_tokens", 0) or 0)
        cached = getattr(getattr(usage, "prompt_tokens_details", None), "cached_tokens", 0) or 0
        reasoning = getattr(getattr(usage, "completion_tokens_details", None), "reasoning_tokens", 0) or 0
        log.info("%s(%s) $%.4f, 누적 $%.4f (입력 %s, 캐시 %s, 출력 %s, 추론 %s)", role, model, cost, total,
                 getattr(usage, "prompt_tokens", "?"), cached, getattr(usage, "completion_tokens", "?"), reasoning)
        msg = resp.choices[0].message
        # 웹 검색 출처(url_citation). OpenRouter가 붙이는 content 발췌는 SDK의 추가 필드로 들어온다.
        self.last_annotations = []
        for a in getattr(msg, "annotations", None) or []:
            d = a.model_dump() if hasattr(a, "model_dump") else dict(a)
            if d.get("type") == "url_citation":
                self.last_annotations.append(d.get("url_citation") or {})
        return msg.content or ""

    def structured(self, job: Job, role: str, system: str, user: str | list, out_cls: type[M],
                   validate: Callable[[M], list[str]] | None = None, retries: int = 2) -> M:
        model = self.model_for(role)
        schema_hint = ("\n\n출력은 아래 JSON 스키마를 따르는 JSON 하나만. 설명이나 코드블록 없이.\n"
                       + json.dumps(out_cls.model_json_schema(), ensure_ascii=False))
        messages = [{"role": "system", "content": system + schema_hint},
                    {"role": "user", "content": user}]
        # 엄격한 JSON 스키마 모드는 자유 형식 dict(SceneSpec.params, Beat.args)를 빈 {}로 만든다.
        # 그런 출력을 쓰는 역할은 config에서 schema: false로 끄고, 프롬프트 지시 + pydantic 검증으로 받는다.
        use_schema = self.cfg["agents"][role].get("schema", True)
        last_err = ""
        for attempt in range(retries + 1):
            try:
                text = self._call(job, role, model, messages, out_cls, use_schema)
            except BudgetExceeded:
                raise
            except Exception as e:  # 일부 모델은 json_schema를 지원하지 않는다 → 프롬프트 지시로 대체
                if use_schema and "response_format" in str(e).lower() or use_schema and "schema" in str(e).lower():
                    log.warning("%s: json_schema 미지원으로 일반 모드로 재시도", model)
                    use_schema = False
                    continue
                raise
            try:
                obj = out_cls.model_validate(json.loads(_extract_json(text)))
                errs = validate(obj) if validate else []
            except (ValidationError, json.JSONDecodeError) as e:
                errs = [f"JSON/스키마 오류: {str(e)[:800]}"]
                obj = None
            if not errs:
                return obj
            last_err = "\n".join(errs)
            log.warning("%s 출력 검증 실패(시도 %d): %s", role, attempt + 1, last_err[:300])
            messages += [{"role": "assistant", "content": text},
                         {"role": "user", "content": "다음 오류를 고쳐서 JSON 전체를 다시 출력하세요. 고친 부분만 보내지 말고, "
                                                         "오류가 없던 부분까지 포함해 처음 요청한 결과 전체를 보내세요.\n" + last_err}]
        raise ValueError(f"{role} 출력이 {retries + 1}번 모두 검증에 실패했습니다:\n{last_err}")
