"""로컬 LLM(Ollama) vs API(OpenRouter Sonnet) 비교: 대본 쓰기 과제.

파이프라인의 scriptwriter()를 그대로 돌리고 모델만 바꾼다(초안 → 코드 검증·재시도 → 길이 맞추기).
입력은 품질 측정(2026-11-22) 때 Sonnet이 만든 개요와 조사 결과로 모든 모델에 같다.
같은 프롬프트, 같은 검증, 같은 재시도 규칙이라 결과 차이는 모델 차이다.
편집장 검토는 하지 않는다(대본 작가 혼자 쓴 결과를 비교한다).

지표(코드): 성공 · 초안 검증 실패 횟수와 이유 · 초안/최종 글자 수 · 호출 수 · 걸린 시간 · 출력 속도 · 비용
품질(사람): report.md에서 장면별 문장을 나란히 보고 채점한다.

실행: uv run python scripts/local_llm_compare.py --dry                     (과제만 출력)
      uv run python scripts/local_llm_compare.py --models exaone --out DIR  (로컬, 무료)
      uv run python scripts/local_llm_compare.py --models sonnet --out DIR  (비용 발생)
      같은 --out으로 다시 돌리면 끝난 (모델, 개념)은 건너뛰고 보고서를 다시 만든다.
결과: DIR/results.json, summary.json, report.md
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.adapters.llm import LLM  # noqa: E402
from app.agents import roles  # noqa: E402
from app.job import load_config, load_env  # noqa: E402
from app.schemas import Plan, Research, Script  # noqa: E402
from app.script_rules import check_script  # noqa: E402

OLLAMA = "http://localhost:11434"
NUM_CTX = 12288
MODELS = {  # 이름 → (종류, 모델 id)
    "sonnet": ("api", None),  # config.yaml의 scriptwriter 모델
    "exaone": ("local", "exaone3.5:7.8b"),
    "kanana": ("local", "kanana-1.5-8b"),
}
SOURCES = {  # 개념 → 품질 측정 작업 폴더(plan.json, research.json)
    "임베딩": ROOT / "jobs/20261122-213616-76686f",
    "컨텍스트 윈도우": ROOT / "jobs/20261122-214144-5bb072",
    "에이전트": ROOT / "jobs/20261122-214036-fe8a61",
}


def _post(path: str, body: dict, timeout: float) -> dict:
    req = urllib.request.Request(f"{OLLAMA}{path}", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


class Tracker:
    """LLM._call이 쓰는 Job의 비용 부분만 흉내 낸다(작업 폴더를 만들지 않는다)."""

    def __init__(self):
        self.calls: list[dict] = []

    def add_cost(self, role, usd, tokens_in=0, tokens_out=0):
        self.calls.append({"usd": usd, "in": tokens_in, "out": tokens_out})
        return self.total_cost()

    def total_cost(self):
        return sum(c["usd"] for c in self.calls)


class TimedLLM(LLM):
    """OpenRouter 호출에 걸린 시간을 기록한다."""

    def __init__(self, cfg):
        super().__init__(cfg)
        self.timings: list[dict] = []

    def _call(self, job, role, model, messages, out_cls, use_schema):
        t = time.time()
        text = super()._call(job, role, model, messages, out_cls, use_schema)
        self.timings.append({"sec": round(time.time() - t, 1), "in_tokens": job.calls[-1]["in"],
                             "out_tokens": job.calls[-1]["out"]})
        return text


class OllamaLLM(LLM):
    """structured()의 검증·재시도는 그대로 쓰고, 호출만 로컬 Ollama로 보낸다."""

    def __init__(self, cfg, model: str):
        super().__init__(cfg)
        self.model = model
        self.timings: list[dict] = []

    def model_for(self, role):
        return self.model

    def _call(self, job, role, model, messages, out_cls, use_schema):
        body = {"model": model, "messages": messages, "stream": False, "keep_alive": "30m",
                "options": {"temperature": 0.4, "num_ctx": NUM_CTX}}
        if use_schema:  # Ollama 구조화 출력(JSON 스키마로 디코딩을 제약)
            body["format"] = out_cls.model_json_schema()
        t = time.time()
        d = _post("/api/chat", body, 3600)
        job.add_cost(role, 0.0, d.get("prompt_eval_count", 0), d.get("eval_count", 0))
        ns = 1e9
        self.timings.append({"sec": round(time.time() - t, 1),
                             "in_tokens": d.get("prompt_eval_count", 0),
                             "prefill_sec": round(d.get("prompt_eval_duration", 0) / ns, 1),
                             "gen_sec": round(d.get("eval_duration", 0) / ns, 1),
                             "out_tokens": d.get("eval_count", 0)})
        if d.get("prompt_eval_count", 0) >= NUM_CTX - 50:
            logging.warning("입력이 num_ctx(%d)에 닿아 앞부분이 잘렸을 수 있습니다", NUM_CTX)
        return d["message"]["content"]


class FailLog(logging.Handler):
    """'scriptwriter 출력 검증 실패(시도 n): 이유'를 모은다."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.items: list[str] = []

    def emit(self, record):
        msg = record.getMessage()
        if "출력 검증 실패" in msg or "잘렸을 수" in msg:
            self.items.append(msg[:500])


def load_case(concept: str) -> tuple[Plan, Research]:
    d = SOURCES[concept]
    return (Plan.model_validate_json((d / "plan.json").read_text(encoding="utf-8")),
            Research.model_validate_json((d / "research.json").read_text(encoding="utf-8")))


def run_case(llm, cfg: dict, concept: str) -> dict:
    plan, research = load_case(concept)
    tracker, fails, drafts = Tracker(), FailLog(), []
    orig_fit = roles.fit_length

    def record_fit(cfg_, llm_, job_, plan_, script_, rounds=3):  # 길이 맞추기 전 초안을 남긴다
        drafts.append(script_)
        return orig_fit(cfg_, llm_, job_, plan_, script_, rounds)

    roles.fit_length = record_fit
    logging.getLogger("llm").addHandler(fails)
    t = time.time()
    try:
        out, ok, err = roles.scriptwriter(cfg, llm, tracker, plan, research), True, ""
    except Exception as e:  # 검증 3번 실패, 길이 못 맞춤, 서버 오류
        out, ok, err = None, False, f"{type(e).__name__}: {str(e)[:600]}"
    finally:
        roles.fit_length = orig_fit
        logging.getLogger("llm").removeHandler(fails)
    draft = drafts[0] if drafts else None
    final = out or draft
    narr = [s.narration for s in final.scenes] if final else []
    return {"concept": concept, "ok": ok, "error": err, "sec": round(time.time() - t, 1),
            "calls": len(llm.timings), "fails": fails.items,
            "target": plan.target_chars, "num_scenes": plan.num_scenes,
            "draft_chars": draft.total_chars if draft else None,
            "draft_scene_chars": [len(s.narration) for s in draft.scenes] if draft else None,
            "final_chars": sum(map(len, narr)) if final else None,
            "final_is_draft": out is None and draft is not None,
            "rule_errors": check_script(narr, plan.mnemonic, cfg.get("tts", {}).get("pronounce")) if narr else [],
            "draft": draft.model_dump() if draft else None,
            "final": final.model_dump() if final else None,
            "usd": round(tracker.total_cost(), 4), "timings": llm.timings}


def summarize(name: str, rows: list[dict]) -> dict:
    t = [x for r in rows for x in r["timings"]]
    gen = sum(x.get("gen_sec", x["sec"]) for x in t)
    return {"model": name, "cases": len(rows), "success": sum(r["ok"] for r in rows),
            "calls": len(t), "validation_fails": sum(len(r["fails"]) for r in rows),
            "sec_total": round(sum(r["sec"] for r in rows), 1),
            "sec_per_call": round(sum(x["sec"] for x in t) / max(1, len(t)), 1),
            "out_tok_per_sec": round(sum(x["out_tokens"] for x in t) / gen, 1) if gen else None,
            "usd": round(sum(r["usd"] for r in rows), 4)}


def report(out: Path, results: dict[str, dict[str, dict]], summary: list[dict]) -> None:
    names = list(results)
    L = ["# 로컬 LLM vs API 비교: 대본 쓰기", "",
         "같은 개요·조사 결과(2026-11-22 품질 측정 때 Sonnet이 만든 것)로 파이프라인의 scriptwriter()를 돌리고 모델만 바꿨어요. "
         "초안 → 코드 검증·재시도 → 길이 맞추기까지, 편집장 검토는 없어요.", "",
         "## 코드로 잰 지표", "",
         "| 모델 | 성공 | 호출 | 검증 실패 | 총 시간(초) | 호출당(초) | 출력 토큰/초 | 비용 |",
         "|---|---|---|---|---|---|---|---|"]
    for s in summary:
        L.append(f"| {s['model']} | {s['success']}/{s['cases']} | {s['calls']} | {s['validation_fails']} | {s['sec_total']} "
                 f"| {s['sec_per_call']} | {s['out_tok_per_sec']} | ${s['usd']} |")
    concepts = [c for c in SOURCES if any(c in results[n] for n in names)]
    for c in concepts:
        plan, _ = load_case(c)
        L += ["", f"## {c}  (목표 {plan.target_chars}자, {plan.num_scenes}장)", ""]
        for n in names:
            r = results[n].get(c)
            if not r:
                continue
            state = "성공" if r["ok"] else ("실패(초안만 있음)" if r["final_is_draft"] else "실패")
            L.append(f"- **{n}**: {state} · 초안 {r['draft_chars']}자 → 최종 {r['final_chars']}자 · 호출 {r['calls']}번 · "
                     f"{r['sec']}초 · ${r['usd']}")
            for f in r["fails"]:
                L.append(f"  - 검증 실패: {f[:300]}")
            if r["error"]:
                L.append(f"  - 오류: {r['error'][:300]}")
            if r["rule_errors"]:
                L.append(f"  - 최종 대본의 말투 규칙 위반: {' / '.join(r['rule_errors'])[:300]}")
        L += ["", "| 장 | 개요(말할 내용) | " + " | ".join(names) + " |", "|---|---|" + "---|" * len(names)]
        for sc in plan.outline:
            row = [str(sc.scene_id), " / ".join(sc.points)]
            for n in names:
                r = results[n].get(c)
                scenes = {s["scene_id"]: s["narration"] for s in (r["final"]["scenes"] if r and r["final"] else [])}
                row.append(f"{scenes[sc.scene_id]} ({len(scenes[sc.scene_id])}자)" if sc.scene_id in scenes else "—")
            L.append("| " + " | ".join(x.replace("|", "/") for x in row) + " |")
        L += ["", "> 점수(1~5): " + " · ".join(f"{n} ___" for n in names) + "  · 의견:", ""]
    L += ["", "점수: 5 그대로 써도 됨 · 4 한두 군데 손보면 됨 · 3 여러 군데 고쳐야 함 · 2 다시 써야 함 · 1 방향부터 틀림"]
    (out / "report.md").write_text("\n".join(L), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=list(MODELS), choices=list(MODELS))
    ap.add_argument("--concepts", nargs="+", default=list(SOURCES), choices=list(SOURCES))
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    load_env()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s", datefmt="%H:%M:%S")
    cfg = load_config()
    for c in a.concepts:
        p, _ = load_case(c)
        print(c, f"{p.num_scenes}장, 목표 {p.target_chars}자")
    if a.dry:
        return
    out = a.out or ROOT / "jobs/localcmp" / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    res_path = out / "results.json"
    results: dict[str, dict[str, dict]] = json.loads(res_path.read_text()) if res_path.exists() else {}
    for name in a.models:
        kind, model = MODELS[name]
        results.setdefault(name, {})
        for c in a.concepts:
            if c in results[name]:
                continue
            print(f"== {name} {c}", flush=True)
            llm = OllamaLLM(cfg, model) if kind == "local" else TimedLLM(cfg)
            results[name][c] = run_case(llm, cfg, c)
            r = results[name][c]
            print(f"   ok={r['ok']} {r['sec']}초 호출 {r['calls']} ${r['usd']}", flush=True)
            res_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        if kind == "local":
            _post("/api/generate", {"model": model, "keep_alive": 0}, 120)
    summary = [summarize(n, list(r.values())) for n, r in results.items() if r]
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    report(out, results, summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("보고서:", out / "report.md")


if __name__ == "__main__":
    main()
