"""대본 작가 모델·추론 강도 비교 실험.

조사 결과와 개요는 tests/eval/*.json에 고정해 두고(사람/Claude Code가 작성), 대본 작가 호출만
OpenRouter로 한다. 채점은 OpenRouter 편집장 대신 사람(또는 Claude Code)이 결과 파일을 읽고 한다.

실행: uv run python -W ignore scripts/eval_scriptwriter.py
결과: jobs/eval/<설정>/<개념>/script.json, cost.json  +  jobs/eval/summary.json
"""

from __future__ import annotations

import copy
import json
import logging
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.adapters.llm import LLM  # noqa: E402
from app.agents import roles  # noqa: E402
from app.job import ROOT, Job, load_config  # noqa: E402
from app.schemas import Plan, Research  # noqa: E402

CONFIGS = {
    "sonnet55-low": {"model": "anthropic/claude-sonnet-5.5", "reasoning": "low"},
    "sonnet5-low": {"model": "anthropic/claude-sonnet-5", "reasoning": "low"},
    "gemini35flash-low": {"model": "google/gemini-3.5-flash", "reasoning": "low"},
}


def run_one(base_cfg: dict, name: str, conf: dict, case: Path) -> dict:
    cfg = copy.deepcopy(base_cfg)
    cfg["agents"]["scriptwriter"] = {"mode": "llm", "cache": True, **conf}
    data = json.loads(case.read_text(encoding="utf-8"))
    research, plan = Research.model_validate(data["research"]), Plan.model_validate(data["plan"])
    job = Job(f"{name}/{case.stem}", plan.concept, case, ROOT / "jobs" / "eval")
    if (job.dir / "cost.json").exists():
        (job.dir / "cost.json").unlink()
    row = {"config": name, "concept": case.stem}
    try:
        script = roles.scriptwriter(cfg, LLM(cfg), job, plan, research)
        job.save("script", script)
        row["chars"] = script.total_chars
    except Exception as e:  # 검증 3번 실패 등
        row["error"] = str(e)[:300]
    cost = json.loads((job.dir / "cost.json").read_text())
    row |= {"usd": round(cost["total_usd"], 4), "calls": len(cost["calls"]),
            "in": sum(c["in"] for c in cost["calls"]), "out": sum(c["out"] for c in cost["calls"])}
    return row


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    cfg = load_config()
    cases = sorted((ROOT / "tests" / "eval").glob("*.json"))
    jobs = [(n, c, case) for n, c in CONFIGS.items() for case in cases]
    with ThreadPoolExecutor(max_workers=6) as ex:
        rows = list(ex.map(lambda a: run_one(cfg, *a), jobs))
    out = ROOT / "jobs" / "eval" / "summary.json"
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    for r in rows:
        print(r)
    print("합계 $%.4f" % sum(r["usd"] for r in rows))


if __name__ == "__main__":
    main()
