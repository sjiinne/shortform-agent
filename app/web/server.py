"""웹 서버: 채팅으로 영상 요청, 실행 현황, 작업 기록, 대화 기록.

실행: uv run python -m app.web.server            (config.yaml의 web.host/port, 기본은 Tailscale 주소에만)
      uv run python -m app.web.server --stub     (LLM 없이 전부 고정 결과로 시험)
비밀번호: .env의 WEB_PASSWORD. 없으면 처음 실행할 때 만들어 jobs/.web_password에 저장하고 화면에 알려 준다.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import hmac
import json
import logging
import os
import secrets
import subprocess
import threading
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel

from app.job import ROOT, load_config
from app.web.agent import ChatAction, ChatAgent, decision_from_action
from app.web.db import WebDB
from app.web.runner import Runner
from app.web.sources import SourceLibrary
from app.web.views import APPROVAL_STAGE, TERMINAL, gallery_video, job_cost, job_detail, job_summary

log = logging.getLogger("web")
DIST = ROOT / "web" / "dist"
COOKIE = "sf_session"


# 요청 본문. 함수 안에 두면 FastAPI가 지연 평가된 타입 이름을 찾지 못한다
class Login(BaseModel):
    password: str


class Rename(BaseModel):
    title: str


class Decision(BaseModel):
    stage: str
    decision: str  # approve | revise | cancel
    feedback: str = ""
    scenes: dict[int, str] = {}
    accepted: list[int] = []


def _password(jobs_dir: Path) -> str:
    if pw := os.environ.get("WEB_PASSWORD"):
        return pw
    p = jobs_dir / ".web_password"
    if not p.exists():
        p.write_text(secrets.token_urlsafe(9))
        p.chmod(0o600)
    return p.read_text().strip()


def _secret(jobs_dir: Path) -> bytes:
    p = jobs_dir / ".web_secret"
    if not p.exists():
        p.write_text(secrets.token_hex(32))
        p.chmod(0o600)
    return p.read_text().strip().encode()


def create_app(cfg: dict) -> FastAPI:
    jobs_dir = ROOT / cfg["paths"]["jobs_dir"]
    db_path = ROOT / cfg["paths"]["db"]
    jobs_dir.mkdir(parents=True, exist_ok=True)
    db = WebDB(db_path)
    runner = Runner(cfg, db, jobs_dir, db_path)
    runner.recover()
    runner.start()
    chat = ChatAgent(cfg, db, runner, jobs_dir)
    sources = SourceLibrary(jobs_dir / "_sources")
    password = _password(jobs_dir)
    token = hmac.new(_secret(jobs_dir), password.encode(), hashlib.sha256).hexdigest()
    thinking: set[str] = set()  # 채팅 에이전트가 답을 만드는 중인 대화

    app = FastAPI(title="shortform-agent", docs_url=None, redoc_url=None)
    app.state.password = password

    @app.middleware("http")
    async def auth(request: Request, call_next):
        path = request.url.path
        if path.startswith("/api/") and path not in ("/api/login",):
            if not hmac.compare_digest(request.cookies.get(COOKIE, ""), token):
                return JSONResponse({"detail": "로그인이 필요해요."}, status_code=401)
        return await call_next(request)

    # ---- 로그인 ----
    @app.post("/api/login")
    def login(body: Login):
        if not hmac.compare_digest(body.password, password):
            raise HTTPException(401, "비밀번호가 맞지 않아요.")
        resp = JSONResponse({"ok": True})
        resp.set_cookie(COOKIE, token, max_age=60 * 60 * 24 * 30, httponly=True, samesite="lax")
        return resp

    @app.post("/api/logout")
    def logout():
        resp = JSONResponse({"ok": True})
        resp.delete_cookie(COOKIE)
        return resp

    def status() -> dict:
        return {"running": runner.running, "queued": list(runner.queued)}

    @app.get("/api/status")
    def get_status():
        stub = all(r.get("mode") == "stub" for r in cfg["agents"].values())
        return {**status(), "stub": stub, "budget": cfg["budget"]["per_video_usd"]}

    # ---- 자료 저장소 ----
    @app.get("/api/sources")
    def source_list():
        return sources.list()

    @app.post("/api/sources")
    def source_upload(file: UploadFile = File(...)):
        try:
            return sources.add(file.filename or "", file.file)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    def source_path(source_id: str) -> Path:
        attachment = sources.path(source_id)
        if attachment is None:
            raise HTTPException(404, "저장소에 해당 자료가 없어요.")
        return attachment

    @app.get("/api/sources/{source_id}/file")
    def source_download(source_id: str):
        attachment = source_path(source_id)
        return FileResponse(attachment, filename=attachment.name)

    # ---- 대화 ----
    @app.get("/api/conversations")
    def conversations():
        return [c | {"thinking": c["id"] in thinking, "running": c.get("job_id") == runner.running}
                for c in db.conversations()]

    @app.post("/api/conversations")
    def new_conversation():
        return {"id": db.create_conversation()}

    @app.patch("/api/conversations/{cid}")
    def rename(cid: str, body: Rename):
        db.rename(cid, body.title.strip()[:80] or "새 대화")
        return {"ok": True}

    @app.delete("/api/conversations/{cid}")
    def delete_conversation(cid: str):
        db.delete_conversation(cid)
        return {"ok": True}

    @app.get("/api/conversations/{cid}")
    def conversation(cid: str):
        conv = db.conversation(cid)
        if not conv:
            raise HTTPException(404, "대화가 없어요.")
        s = status()
        jobs = [job_summary(j, jobs_dir, s["running"], s["queued"]) for j in db.jobs(conv_id=cid)]
        return {"conversation": conv, "messages": db.messages(cid), "jobs": jobs, "thinking": cid in thinking}

    @app.post("/api/conversations/{cid}/messages")
    def send(cid: str, text: str = Form(""), file: UploadFile | None = File(None), source_id: str = Form("")):
        if not db.conversation(cid):
            raise HTTPException(404, "대화가 없어요.")
        text = text.strip()
        attachment: Path | None = None
        if source_id and file and file.filename:
            raise HTTPException(400, "참고자료는 한 개만 첨부할 수 있어요.")
        if source_id:
            attachment = source_path(source_id)
        if file and file.filename:
            attachment = source_path(source_upload(file)["id"])
        if not text and not attachment:
            raise HTTPException(400, "메시지를 입력해 주세요.")
        data = {"attachment": attachment.name, "attachment_path": str(attachment)} if attachment else {}
        db.add_message(cid, "user", "text", text, data=data)
        if not text:  # 파일만 올렸으면 다음 요청에서 쓴다
            db.add_message(cid, "agent", "text", f"{attachment.name}을(를) 받았어요. 어떤 개념의 영상을 만들까요?")
            return {"ok": True}
        thinking.add(cid)

        def work():
            try:
                chat.handle(cid, text, attachment)
            finally:
                thinking.discard(cid)

        threading.Thread(target=work, daemon=True).start()
        return {"ok": True}

    # ---- 작업 ----
    @app.get("/api/jobs")
    def jobs():
        s = status()
        return [job_summary(j, jobs_dir, s["running"], s["queued"]) for j in db.jobs(limit=500)]

    @app.get("/api/overview")
    def overview():
        s = status()
        rows = db.jobs(limit=-1, include_deleted=True)
        history = []
        visible = []
        videos = []
        archived = set(cfg.get("web", {}).get("gallery_archived_jobs", []))
        for row in rows:
            if row["deleted"]:
                cost = job_cost(jobs_dir / row["id"])
            else:
                summary = job_summary(row, jobs_dir, s["running"], s["queued"])
                visible.append(summary)
                cost = summary["cost"]
                if summary["state"] == "DONE" and summary["has_final"]:
                    videos.append(gallery_video(summary, jobs_dir, summary["id"] not in archived))
            history.append({"created_at": row["created_at"], "state": row["state"], "cost": cost})
        return {"jobs": visible, "cost_history": history, "videos": videos}

    def _row(job_id: str) -> dict:
        row = db.job(job_id)
        if not row:
            raise HTTPException(404, "작업이 없어요.")
        return row

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str):
        s = status()
        return job_detail(_row(job_id), jobs_dir, s["running"], s["queued"], cfg)

    @app.delete("/api/jobs/{job_id}")
    def delete_job(job_id: str):
        with runner.lock:
            if job_id == runner.running or job_id in runner.queued:
                raise HTTPException(409, "진행 중인 작업은 삭제할 수 없어요.")
            if not db.delete_completed_job(job_id):
                _row(job_id)
                raise HTTPException(409, "완성된 작업만 삭제할 수 있어요.")
        return {"ok": True}

    @app.get("/api/jobs/{job_id}/events")
    def events(job_id: str, after: int = 0):
        _row(job_id)
        return db.events(job_id, after)

    @app.post("/api/jobs/{job_id}/decision")
    def decide(job_id: str, body: Decision):
        row = _row(job_id)
        stage = APPROVAL_STAGE.get(row["state"])
        if stage != body.stage:
            raise HTTPException(409, "이 단계는 이미 결정됐거나 승인 대기 중이 아니에요.")
        labels = {"outline": "개요", "script": "대본", "storyboard": "콘티", "scenes": "장면"}
        cid = row.get("conv_id")
        if body.decision == "cancel":
            runner.cancel(job_id) if stage != "scenes" else runner.decide(job_id, stage, {"decision": "cancel"})
            if cid:
                db.add_message(cid, "user", "text", "취소할게요.", job_id)
            return {"ok": True}
        act = ChatAction(reply="", action="approve" if body.decision == "approve" else "revise",
                         feedback=body.feedback,
                         scene_notes=[{"scene_id": k, "note": v} for k, v in body.scenes.items() if v.strip()],
                         accept_rewrites=body.accepted)
        if cid:
            if body.decision == "approve":
                extra = f" (대본 교체 제안 {', '.join(map(str, body.accepted))}번 받아들임)" if body.accepted else ""
                msg = f"{labels[stage]} 승인{extra}"
            else:
                parts = [body.feedback.strip()] if body.feedback.strip() else []
                parts += [f"{k}번: {v}" for k, v in sorted(body.scenes.items()) if v.strip()]
                msg = f"{labels[stage]} 수정 요청\n" + "\n".join(parts)
        error = decision_from_action(runner, job_id, stage, act)
        if error:
            raise HTTPException(400, error)
        if cid:
            db.add_message(cid, "user", "text", msg, job_id)
        return {"ok": True}

    @app.post("/api/jobs/{job_id}/stop")
    def stop(job_id: str):
        if runner.running != job_id:
            raise HTTPException(409, "실행 중인 작업이 아니에요.")
        runner.stop(job_id)
        return {"ok": True}

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel(job_id: str):
        if _row(job_id)["state"] in TERMINAL:
            raise HTTPException(409, "이미 끝난 작업이에요.")
        runner.cancel(job_id)
        return {"ok": True}

    @app.post("/api/jobs/{job_id}/resume")
    def resume(job_id: str):
        row = _row(job_id)
        if row["state"] in TERMINAL or APPROVAL_STAGE.get(row["state"]):
            raise HTTPException(409, "이어서 실행할 작업이 아니에요.")
        if not row.get("conv_id"):  # 터미널에서 만든 작업은 이어 갈 때 대화를 하나 붙인다
            cid = db.create_conversation(f"{row['concept']} 영상")
            db.link_job(job_id, cid)
        runner.enqueue(job_id)
        return {"ok": True}

    @app.get("/api/jobs/{job_id}/file/{rel:path}")
    def job_file(job_id: str, rel: str):
        _row(job_id)
        base = (jobs_dir / job_id).resolve()
        p = (base / rel).resolve()
        if not p.is_relative_to(base) or not p.is_file():
            raise HTTPException(404, "파일이 없어요.")
        headers = {"Cache-Control": "no-cache"} if rel == "thumbnail.jpg" else None
        return FileResponse(p, headers=headers)

    # ---- 실시간 갱신: 무언가 바뀌면 알려 주고, 화면이 필요한 것을 다시 불러온다 ----
    @app.get("/api/stream")
    async def stream(request: Request):
        async def gen():
            last = None
            n = 0
            while not await request.is_disconnected():
                v = (db.version(), runner.running, tuple(runner.queued), tuple(sorted(thinking)))
                if v != last:
                    last = v
                    yield f"data: {json.dumps({'v': str(hash(v))})}\n\n"
                elif n % 15 == 0:
                    yield ": ping\n\n"
                n += 1
                await asyncio.sleep(1.0)

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # ---- 화면(빌드된 React 앱) ----
    @app.get("/{rest:path}")
    def spa(rest: str):
        p = (DIST / rest).resolve()
        if rest and p.is_relative_to(DIST.resolve()) and p.is_file():
            return FileResponse(p)
        index = DIST / "index.html"
        if not index.exists():
            return JSONResponse({"detail": "화면이 빌드되지 않았어요: cd web && npm install && npm run build"}, 503)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return app


def _host(setting: str) -> str:
    if setting != "tailscale":
        return setting
    try:
        ip = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=5).stdout.split()
        if ip:
            return ip[0]
    except (OSError, subprocess.TimeoutExpired):
        pass
    log.warning("Tailscale 주소를 찾지 못해 이 컴퓨터(127.0.0.1)에서만 열어요.")
    return "127.0.0.1"


def main() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s",
                        datefmt="%H:%M:%S")
    ap = argparse.ArgumentParser(prog="shortform-agent web")
    ap.add_argument("--stub", action="store_true", help="LLM 없이 전부 stub으로 실행")
    ap.add_argument("--host", help="config.yaml의 web.host 대신")
    ap.add_argument("--port", type=int)
    args = ap.parse_args()
    cfg = load_config()
    if args.stub:
        for role in cfg["agents"].values():
            role["mode"] = "stub"
    wcfg = cfg.get("web", {})
    host, port = _host(args.host or wcfg.get("host", "tailscale")), args.port or wcfg.get("port", 8420)
    app = create_app(cfg)
    src = "WEB_PASSWORD(.env)" if os.environ.get("WEB_PASSWORD") else "jobs/.web_password"
    print(f"\n  웹 UI: http://{host}:{port}\n  비밀번호: {src}에 있어요.\n", flush=True)
    uvicorn.run(app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
