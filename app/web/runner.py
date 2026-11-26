"""파이프라인 실행기: 작업을 큐에 넣고 스레드 하나에서 차례로 돌린다.

사람 승인은 WebApprover가 받는다. 결정이 아직 없으면 'wait'를 돌려줘 파이프라인이 승인 대기 상태로 멈추고,
웹에서 결정이 오면 decision.json에 적은 뒤 같은 작업을 다시 큐에 넣는다. 다시 돌면 승인 단계가
그 결정을 읽어 이어 간다. 그래서 서버를 껐다 켜도 승인 대기 작업은 그대로 남는다.
"""

from __future__ import annotations

import json
import logging
import queue
import threading
import traceback
from pathlib import Path

from app.job import Job, JobStore, State
from app.orchestrator import Pipeline
from app.schemas import FactReport, Plan, Research, Script, ScriptReview, Storyboard
from app.web.db import WebDB
from app.web.views import APPROVAL_STAGE, STAGES, stages

log = logging.getLogger("web")
_current = threading.local()  # 작업 스레드가 지금 돌리는 job id (로그를 작업별로 모은다)


class JobLogHandler(logging.Handler):
    """작업 스레드에서 나온 로그를 events 테이블에 작업별로 남긴다."""

    def __init__(self, db: WebDB):
        super().__init__(logging.INFO)
        self.db = db

    def emit(self, record: logging.LogRecord) -> None:
        job_id = getattr(_current, "job_id", None)
        if not job_id or record.name.startswith(("httpx", "httpcore", "openai", "uvicorn")):
            return
        try:
            self.db.add_event(job_id, record.levelname, record.name, record.getMessage()[:4000])
        except Exception:  # 로그 기록 실패로 작업을 멈추지 않는다
            pass


class WebApprover:
    """결정 파일(jobs/<id>/decision.json)이 있으면 읽어 돌려주고, 없으면 기다린다."""

    def __init__(self, runner: "Runner"):
        self.runner = runner

    def _take(self, stage: str) -> dict | None:
        job_id = _current.job_id
        p = self.runner.jobs_dir / job_id / "decision.json"
        if not p.exists():
            return None
        d = json.loads(p.read_text(encoding="utf-8"))
        if d.get("stage") != stage:
            return None
        p.unlink()
        log.info("사람 결정(%s): %s %s", stage, d.get("decision"), d.get("feedback") or d.get("scenes") or "")
        return d

    def review_outline(self, plan: Plan, research: Research) -> tuple[str, str]:
        d = self._take("outline")
        return (d["decision"], d.get("feedback", "")) if d else ("wait", "")

    def review_script(self, script: Script, report: FactReport, review: ScriptReview | None = None):
        d = self._take("script")
        return (d["decision"], d.get("feedback", "")) if d else ("wait", "")

    def review_storyboard(self, board: Storyboard, script: Script):
        d = self._take("storyboard")
        if not d:
            return "wait", {}, set()
        scenes = {int(k): v for k, v in (d.get("scenes") or {}).items() if v.strip()}
        return d["decision"], scenes, {int(x) for x in d.get("accepted") or []}

    def review_scenes(self, previews: dict[int, Path]):
        d = self._take("scenes")
        if not d:
            return None
        if d["decision"] == "cancel":  # 장면 검토 단계에는 취소가 없어서 실행기에서 처리한다
            return {}
        return {int(k): v for k, v in (d.get("scenes") or {}).items() if v.strip()}

    def escalate(self, message: str) -> None:
        self.runner.post(_current.job_id, "agent", "error", f"사람 확인이 필요해요: {message}")


class Runner:
    def __init__(self, cfg: dict, db: WebDB, jobs_dir: Path, db_path: Path):
        self.cfg, self.db, self.jobs_dir, self.db_path = cfg, db, jobs_dir, db_path
        self.q: queue.Queue[str] = queue.Queue()
        self.queued: list[str] = []
        self.running: str | None = None
        self.stop_requested: set[str] = set()
        self.lock = threading.Lock()
        self._cancel_after_stop: str | None = None
        self.thread = threading.Thread(target=self._loop, name="pipeline", daemon=True)
        root = logging.getLogger()
        root.addHandler(JobLogHandler(db))
        if root.level > logging.INFO:  # 단계 전환 로그(INFO)가 작업 로그에 남도록
            root.setLevel(logging.INFO)

    def start(self) -> None:
        self.thread.start()

    # ---- 외부에서 부르는 것 ----
    def create_job(self, concept: str, source: Path | None, conv_id: str, direct: bool = False) -> str:
        store = JobStore(self.db_path)
        job_id = store.create(concept, str(source.resolve()) if source else "")
        store.conn.close()
        job = Job(job_id, concept, source or Path(""), self.jobs_dir)
        if direct:
            job.save("direct", [])
        self.db.link_job(job_id, conv_id)
        return job_id

    def enqueue(self, job_id: str) -> None:
        with self.lock:
            if job_id in self.queued or job_id == self.running:
                return
            self.queued.append(job_id)
        self.q.put(job_id)

    def decide(self, job_id: str, stage: str, decision: dict) -> None:
        (self.jobs_dir / job_id / "decision.json").write_text(
            json.dumps({"stage": stage, **decision}, ensure_ascii=False), encoding="utf-8")
        for m in self.db.open_messages(job_id, "approval"):
            self.db.update_message_data(m["id"], resolved=decision["decision"])
        if stage == "scenes" and decision["decision"] == "cancel":
            (self.jobs_dir / job_id / "decision.json").unlink()
            self.db.set_job_state(job_id, State.CANCELLED.value, "사람이 취소")
            self.post(job_id, "agent", "text", "작업을 취소했어요.")
            return
        self.enqueue(job_id)

    def stop(self, job_id: str) -> None:
        self.stop_requested.add(job_id)

    def cancel(self, job_id: str) -> None:
        """실행 중이면 현재 단계가 끝난 뒤 멈추고 취소, 아니면 바로 취소."""
        if job_id == self.running:
            self.stop_requested.add(job_id)
            self._cancel_after_stop = job_id
            return
        with self.lock:
            if job_id in self.queued:
                self.queued.remove(job_id)
        for m in self.db.open_messages(job_id, "approval"):
            self.db.update_message_data(m["id"], resolved="cancel")
        self.db.set_job_state(job_id, State.CANCELLED.value, "사람이 취소")
        self.post(job_id, "agent", "text", "작업을 취소했어요.")

    def post(self, job_id: str, role: str, kind: str, text: str = "", data: dict | None = None) -> None:
        cid = self.db.conv_of(job_id)
        if cid:
            self.db.add_message(cid, role, kind, text, job_id, data)

    # ---- 작업 스레드 ----
    def _stage_index(self, job_id: str, state: str) -> int:
        st = stages(self.jobs_dir / job_id, state, True)
        return next((i for i, s in enumerate(st) if s["status"] not in ("done", "skipped")), len(STAGES) - 1)

    def _loop(self) -> None:
        while True:
            job_id = self.q.get()
            with self.lock:
                if job_id in self.queued:
                    self.queued.remove(job_id)
                self.running = job_id
            try:
                self._run(job_id)
            except Exception:  # 실행기 자체는 죽지 않는다
                log.exception("작업 실행기 오류")
            finally:
                _current.job_id = None
                with self.lock:
                    self.running = None
                self.stop_requested.discard(job_id)

    def _run(self, job_id: str) -> None:
        _current.job_id = job_id
        row = self.db.job(job_id)
        if row is None or row["state"] in ("DONE", "CANCELLED"):
            return
        if row["state"] == "ESCALATED":  # 실패한 작업을 다시 돌리면 실패 직전 단계부터
            self.db.set_job_state(job_id, self._resume_state(job_id).value)
            row = self.db.job(job_id)
        start = self._stage_index(job_id, row["state"])
        run_msgs = self.db.open_messages(job_id, "run")
        for m in run_msgs:  # 서버가 꺼지며 끝나지 못한 카드
            self.db.update_message_data(m["id"], end_state="STOPPED")
        cid = self.db.conv_of(job_id)
        mid = self.db.add_message(cid, "agent", "run", "", job_id, {"start": start}) if cid else None

        pipe = Pipeline(WebApprover(self), self.cfg)
        pipe.should_stop = lambda: job_id in self.stop_requested
        try:
            state = pipe.run(job_id)
        except Exception as e:
            log.error("작업 실패: %s\n%s", e, traceback.format_exc()[-3000:])
            pipe.store.set_state(job_id, State.ESCALATED, str(e)[:500])
            state = State.ESCALATED
            self.post(job_id, "agent", "error", f"작업이 실패했어요: {str(e)[:400]}")
        finally:
            pipe.store.conn.close()

        if self._cancel_after_stop == job_id:
            self._cancel_after_stop = None
            self.db.set_job_state(job_id, State.CANCELLED.value, "사람이 취소")
            state = State.CANCELLED
        end = self._stage_index(job_id, state.value)
        if mid:
            self.db.update_message_data(mid, end=end, end_state=state.value)

        stage = APPROVAL_STAGE.get(state.value)
        if stage and any(m["data"].get("stage") == stage for m in self.db.open_messages(job_id, "approval")):
            pass  # 같은 단계의 승인 카드가 아직 열려 있다(결정 없이 다시 돌린 경우)
        elif stage:
            labels = {"outline": "개요를", "script": "대본을", "storyboard": "콘티를", "scenes": "장면 미리보기를"}
            self.post(job_id, "agent", "approval", f"{labels[stage]} 확인해 주세요.", {"stage": stage})
        elif state == State.DONE:
            cost = json.loads((self.jobs_dir / job_id / "cost.json").read_text()).get("total_usd", 0) \
                if (self.jobs_dir / job_id / "cost.json").exists() else 0
            self.post(job_id, "agent", "result", f"영상이 완성됐어요. LLM 비용 ${cost:.2f}.")
        elif state == State.CANCELLED:
            self.post(job_id, "agent", "text", "작업을 취소했어요.")
        elif state == State.ESCALATED:
            pass  # escalate()나 예외 처리에서 이미 알렸다
        elif job_id in self.stop_requested:
            self.post(job_id, "agent", "text", "요청대로 멈췄어요. 이어서 실행하면 멈춘 단계부터 다시 시작해요.")

    def _resume_state(self, job_id: str) -> State:
        """실패한 작업을 이어 갈 상태: 마지막으로 끝난 산출물 바로 다음."""
        d = self.jobs_dir / job_id
        order = [("final.mp4", State.FINAL_RENDERED), ("preview/preview.mp4", State.PREVIEWED),
                 ("specs.json", State.SPECCED), ("audio.json", State.VOICED),
                 ("storyboard.json", State.STORYBOARDED), ("factcheck.json", State.FACT_CHECKED),
                 ("script.json", State.SCRIPTED), ("plan.json", State.OUTLINED),
                 ("research.json", State.RESEARCHED), ("pages.json", State.INGESTED)]
        for marker, state in order:
            if (d / marker).exists():
                return state
        return State.CREATED

    def recover(self) -> None:
        """서버 시작 때: 실행 중이던 카드를 닫는다. 작업은 자동으로 다시 돌리지 않는다(비용이 드니 사람이 누른다)."""
        for row in self.db.jobs(limit=1000):
            for m in self.db.open_messages(row["id"], "run"):
                self.db.update_message_data(m["id"], end_state="STOPPED",
                                            end=self._stage_index(row["id"], row["state"]))
