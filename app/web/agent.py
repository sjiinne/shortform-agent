"""채팅 에이전트: 사용자의 말을 행동(새 작업, 승인, 수정 요청, 취소 ...) 하나와 답으로 바꾼다.

LLM은 행동을 고르기만 한다. 실제 실행(작업 생성, 결정 기록)은 코드가 하고, 결과는 카드로 대화에 남긴다.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from app.adapters.llm import LLM, prompt
from app.knowledge import load_concepts
from app.web.db import WebDB
from app.web.runner import Runner
from app.web.views import APPROVAL_STAGE, TERMINAL

log = logging.getLogger("chat")


class SceneNote(BaseModel):
    scene_id: int
    note: str


class ChatAction(BaseModel):
    reply: str = Field(description="사용자에게 할 답. 한국어 존댓말 한두 문장")
    action: Literal["none", "start", "approve", "revise", "cancel", "stop", "resume"]
    concept: str = Field("", description="start일 때 개념 이름")
    direct: bool = Field(False, description="start일 때 개요 없이 바로 집필")
    feedback: str = Field("", description="revise일 때 사용자의 수정 요청 전체")
    scene_notes: list[SceneNote] = Field(default_factory=list, description="장면별 수정 요청(콘티·장면 검토)")
    accept_rewrites: list[int] = Field(default_factory=list, description="콘티의 대본 교체 제안 중 받아들일 장면 번호")
    job_id: str = Field("", description="특정 작업을 가리킬 때만")


class ChatLedger:
    """채팅 호출 비용을 대화별로 기록한다(LLM 어댑터가 쓰는 Job의 비용 부분만 흉내 낸다)."""

    def __init__(self, db: WebDB, conv_id: str):
        self.db, self.conv_id = db, conv_id

    def total_cost(self) -> float:
        return 0.0  # 채팅은 영상 예산에 넣지 않는다

    def add_cost(self, role: str, usd: float, tokens_in: int = 0, tokens_out: int = 0) -> float:
        return self.db.add_chat_cost(self.conv_id, usd)


class ChatAgent:
    def __init__(self, cfg: dict, db: WebDB, runner: Runner, jobs_dir: Path):
        self.cfg, self.db, self.runner, self.jobs_dir = cfg, db, runner, jobs_dir
        self.llm = LLM(cfg)

    # ---- 진입점 ----
    def handle(self, conv_id: str, text: str, attachment: Path | None) -> None:
        conv_jobs = self.db.jobs(limit=20, conv_id=conv_id)
        try:
            act = self._decide(conv_id, text, attachment, conv_jobs)
        except Exception as e:
            log.exception("채팅 해석 실패")
            self.db.add_message(conv_id, "agent", "error", f"요청을 이해하지 못했어요: {str(e)[:300]}")
            return
        target = self._target(act, conv_jobs)
        error = self._execute(conv_id, act, target, attachment)
        if error:
            self.db.add_message(conv_id, "agent", "text", error)
        elif act.reply.strip():
            self.db.add_message(conv_id, "agent", "text", act.reply.strip(),
                                job_id=target["id"] if target else None)

    # ---- 해석 ----
    def _decide(self, conv_id: str, text: str, attachment: Path | None, conv_jobs: list[dict]) -> ChatAction:
        if self.cfg["agents"].get("chat", {}).get("mode", "llm") == "stub":
            return self._stub(text, conv_jobs)
        concepts = ", ".join(_korean_name(k, c) for k, c in load_concepts().items())
        system = prompt("chat").replace("{concepts}", concepts)
        history = [m for m in self.db.messages(conv_id, limit=30) if m["kind"] in ("text", "approval", "result", "error")]
        lines = [f"{'사용자' if m['role'] == 'user' else '에이전트'}: {m['text']}" for m in history[:-1]]
        user = ("[이 대화의 작업]\n" + (self._jobs_context(conv_jobs) or "(없음)")
                + "\n\n[최근 전체 작업 기록]\n" + self._history_context()
                + "\n\n[지금까지 대화]\n" + ("\n".join(lines[-20:]) or "(처음)")
                + (f"\n\n[이번 메시지 첨부] {attachment.name}" if attachment else "")
                + f"\n\n[이번 메시지]\n{text}")
        ledger = ChatLedger(self.db, conv_id)
        return self.llm.structured(ledger, "chat", system, user, ChatAction, retries=1)

    def _jobs_context(self, conv_jobs: list[dict]) -> str:
        out = []
        for i, j in enumerate(conv_jobs):
            stage = APPROVAL_STAGE.get(j["state"])
            run = " (실행 중)" if self.runner.running == j["id"] else " (대기열)" if j["id"] in self.runner.queued else ""
            out.append(f"- {j['id']} {j['concept']}: 상태 {j['state']}{run}"
                       + (f", 승인 대기: {stage}" if stage else "") + (f", 메모: {j['note']}" if j.get("note") else ""))
            if i == 0 and stage:
                out.append(self._awaiting_brief(j["id"], stage))
        return "\n".join(out)

    def _awaiting_brief(self, job_id: str, stage: str) -> str:
        d = self.jobs_dir / job_id

        def read(name):
            p = d / f"{name}.json"
            return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

        if stage == "outline" and (plan := read("plan")):
            rows = [f"  [{s['scene_id']}] {s['purpose']}: {' / '.join(s['points'])}" for s in plan["outline"]]
            return f"  개요 핵심 메시지: {plan['key_message']}, 비유: {plan.get('analogy')}\n" + "\n".join(rows)
        if stage in ("script", "scenes") and (script := read("script")):
            return "\n".join(f"  [{s['scene_id']}] {s['narration']}" for s in script["scenes"])
        if stage == "storyboard" and (board := read("storyboard")):
            return "\n".join(f"  [{s['scene_id']}] {s['relation']['statement']} ({s['layout']})"
                             + (f" 교체 제안: {s['rewrite']['new']}" if s.get("rewrite") else "")
                             for s in board["shots"])
        return ""

    def _history_context(self) -> str:
        rows = []
        for j in self.db.jobs(limit=15):
            p = self.jobs_dir / j["id"] / "cost.json"
            cost = json.loads(p.read_text()).get("total_usd", 0) if p.exists() else 0
            rows.append(f"- {j['id'][:15]} {j['concept']}: {j['state']}, ${cost:.2f}")
        return "\n".join(rows) or "(없음)"

    def _stub(self, text: str, conv_jobs: list[dict]) -> ChatAction:
        """키 없이 시험할 때: 간단한 규칙으로 해석한다."""
        t = text.strip()
        waiting = next((j for j in conv_jobs if APPROVAL_STAGE.get(j["state"])), None)
        if re.search(r"취소", t):
            return ChatAction(reply="취소할게요.", action="cancel")
        if waiting and re.match(r"(좋아|승인|진행|ok|오케이|넵|네)", t, re.I) and len(t) <= 12:
            return ChatAction(reply="승인했어요. 다음 단계로 넘어갈게요.", action="approve")
        if "영상" in t and ("만들" in t or "해 줘" in t or "해줘" in t):
            concept = re.split(r"\s*(에 대한|에 관한|관련|으로|로|의)?\s*영상", t)[0].strip(" \"'")
            return ChatAction(reply=f"{concept} 영상을 시작할게요.", action="start", concept=concept)
        if waiting:
            return ChatAction(reply="수정 요청을 반영할게요.", action="revise", feedback=t)
        return ChatAction(reply="어떤 개념의 영상을 만들까요? 예: 임베딩 영상 만들어 줘", action="none")

    # ---- 실행 ----
    def _target(self, act: ChatAction, conv_jobs: list[dict]) -> dict | None:
        if act.job_id:
            j = self.db.job(act.job_id) or next((x for x in self.db.jobs(limit=500) if x["id"].startswith(act.job_id)), None)
            if j:
                return j
        if act.action in ("approve", "revise"):
            return next((j for j in conv_jobs if APPROVAL_STAGE.get(j["state"])), None)
        return conv_jobs[0] if conv_jobs else None

    def _execute(self, conv_id: str, act: ChatAction, target: dict | None, attachment: Path | None) -> str | None:
        """실행하고, 못 하면 사용자에게 보여 줄 이유를 돌려준다."""
        if act.action == "none":
            return None
        if act.action == "start":
            concept = act.concept.strip()
            if not concept:
                return "어떤 개념의 영상을 만들지 알려 주세요."
            source = attachment or self._unused_attachment(conv_id)
            job_id = self.runner.create_job(concept, source, conv_id, direct=act.direct)
            conv = self.db.conversation(conv_id)
            if conv and conv["title"] in ("새 대화", ""):
                self.db.rename(conv_id, f"{concept} 영상")
            self.runner.enqueue(job_id)
            return None
        if target is None:
            return "대상 작업이 없어요. 먼저 영상을 요청해 주세요."
        job_id, state = target["id"], target["state"]
        if act.action in ("approve", "revise"):
            stage = APPROVAL_STAGE.get(state)
            if not stage:
                return "지금 승인을 기다리는 단계가 없어요."
            return decision_from_action(self.runner, job_id, stage, act)
        if act.action == "cancel":
            if state in TERMINAL:
                return "이미 끝난 작업이에요."
            self.runner.cancel(job_id)
            return None
        if act.action == "stop":
            if self.runner.running != job_id:
                return "지금 실행 중인 작업이 아니에요."
            self.runner.stop(job_id)
            return None
        if act.action == "resume":
            if state in TERMINAL or APPROVAL_STAGE.get(state):
                return "이어서 실행할 작업이 아니에요. 승인 대기 중이면 승인하거나 수정을 요청해 주세요."
            self.runner.enqueue(job_id)
            return None
        return None

    def _unused_attachment(self, conv_id: str) -> Path | None:
        """대화에서 앞서 올렸지만 아직 작업에 쓰지 않은 첨부."""
        used = {j["source"] for j in self.db.jobs(limit=50, conv_id=conv_id)}
        for m in reversed(self.db.messages(conv_id)):
            path = m["data"].get("attachment_path")
            if path and str(Path(path).resolve()) not in used and Path(path).exists():
                return Path(path)
        return None


def decision_from_action(runner: Runner, job_id: str, stage: str, act: ChatAction) -> str | None:
    if act.action == "approve":
        runner.decide(job_id, stage, {"decision": "approve", "accepted": act.accept_rewrites})
        return None
    scenes = {n.scene_id: n.note for n in act.scene_notes if n.note.strip()}
    if stage in ("storyboard", "scenes") and not scenes:
        if not act.feedback.strip():
            return "어느 장면을 어떻게 고칠지 알려 주세요."
        scenes = _all_scenes(runner, job_id, act.feedback)
    if stage in ("outline", "script") and not act.feedback.strip():
        return "무엇을 고칠지 알려 주세요."
    runner.decide(job_id, stage, {"decision": "revise", "feedback": act.feedback, "scenes": scenes})
    return None


def _all_scenes(runner: Runner, job_id: str, note: str) -> dict[int, str]:
    p = runner.jobs_dir / job_id / "script.json"
    ids = [s["scene_id"] for s in json.loads(p.read_text(encoding="utf-8"))["scenes"]] if p.exists() else []
    return {i: note for i in ids}


def _korean_name(key: str, c: dict) -> str:
    return next((a for a in c.get("aliases", []) if re.search("[가-힣]", a)), key)
