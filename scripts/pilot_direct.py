"""저장된 임베딩 조사로 직접 집필 초안 한 번만 측정한다. --live가 없으면 입력만 확인한다."""
import argparse
import os
import sys
from pathlib import Path

from openai import OpenAI

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.adapters.llm import LLM
from app.agents.roles import direct_script
from app.job import ROOT, Job, load_config
from app.schemas import Research


class PilotLLM(LLM):
    calls = 0

    def _call(self, job, *args):
        if self.calls:
            raise ValueError("파일럿 호출 1회를 사용했습니다. 추가 수정은 생략합니다.")
        self.calls += 1
        raw = super()._call(job, *args)
        (job.dir / "response.txt").write_text(raw)
        return raw

    def structured(self, *args, **kwargs):
        return super().structured(*args, **kwargs, retries=0)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--case", choices=["embedding", "agent", "context"], default="embedding")
    models = ap.add_mutually_exclusive_group()
    models.add_argument("--haiku", action="store_true", help="Claude Haiku 5.5 작가로 시험")
    models.add_argument("--solar", action="store_true", help="Solar Mini 4 작가로 시험")
    args = ap.parse_args()
    cases = {
        "embedding": ("20261122-213616-76686f", []),
        "agent": ("20261122-214036-fe8a61", ["F1", "F4", "F19"]),
        "context": ("20261122-214144-5bb072", ["F1", "F3", "F7", "F9", "F14"]),
    }
    folder, selected = cases[args.case]
    source = ROOT / "jobs" / folder / "research.json"
    research = Research.model_validate_json(source.read_bytes())
    if selected:
        facts = [f for f in research.facts if f.id in selected]
        if len(facts) != len(selected):
            raise ValueError("비교 입력에서 지정한 근거가 누락됐습니다.")
        research = research.model_copy(update={"facts": facts, "summary": research.core_idea, "prerequisites": []})
    print(f"{research.concept}, 조사 사실 {len(research.facts)}개", flush=True)
    if not args.live:
        return
    cfg = load_config()
    label = f"direct-{args.case}"
    if args.solar:
        cfg["agents"]["scriptwriter"]["model"] = "upstage/solar-mini4"
        label += "-solar-mini4"
    elif args.haiku:
        cfg["agents"]["scriptwriter"]["model"] = "anthropic/claude-haiku-5.5"
        label += "-haiku-5.5"
    job = Job(label, research.concept, source, ROOT / "jobs/pilot")
    if job.cost_path.exists() or job.has("script"):
        raise SystemExit("기존 실행 기록이 있어 추가 호출을 생략합니다.")
    job.save("research", research)
    llm = PilotLLM(cfg)
    llm._client = OpenAI(base_url=cfg["openrouter"]["base_url"],
                         api_key=os.environ[cfg["openrouter"]["api_key_env"]],
                         timeout=60, max_retries=0)
    try:
        plan, script = direct_script(cfg, llm, job, research)
    except ValueError as exc:
        (job.dir / "validation.txt").write_text(str(exc))
        raise SystemExit(str(exc)) from exc
    job.save("script", script)
    job.save("plan", plan)
    print(f"{script.total_chars}자, ${job.total_cost():.4f}")


if __name__ == "__main__":
    main()
