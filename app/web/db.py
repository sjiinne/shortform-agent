"""웹 UI용 기록: 대화, 메시지, 작업↔대화 연결, 작업 로그.

작업 상태(jobs 테이블)는 파이프라인의 JobStore가 쓰는 같은 SQLite 파일에 함께 둔다.
웹 서버 요청과 파이프라인 작업 스레드가 동시에 쓰므로 호출마다 연결을 새로 연다(WAL 모드).
"""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    cost_usd REAL NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conv_id TEXT NOT NULL,
    role TEXT NOT NULL,          -- user | agent
    kind TEXT NOT NULL,          -- text | approval | run | result | error
    text TEXT NOT NULL DEFAULT '',
    job_id TEXT,
    data TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS messages_conv ON messages(conv_id, id);
CREATE TABLE IF NOT EXISTS job_links (
    job_id TEXT PRIMARY KEY,
    conv_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS deleted_jobs (
    job_id TEXT PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL,
    ts REAL NOT NULL,
    level TEXT NOT NULL,
    logger TEXT NOT NULL,
    text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_job ON events(job_id, id);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY, concept TEXT NOT NULL, source TEXT NOT NULL, state TEXT NOT NULL,
    note TEXT DEFAULT '', created_at REAL NOT NULL, updated_at REAL NOT NULL
);
"""


class WebDB:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.conn() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)

    @contextmanager
    def conn(self):
        c = sqlite3.connect(self.path, timeout=15)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        finally:
            c.close()

    # ---- 대화 ----
    def create_conversation(self, title: str = "새 대화") -> str:
        cid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        now = time.time()
        with self.conn() as c:
            c.execute("INSERT INTO conversations VALUES (?,?,?,?,?)", (cid, title, 0.0, now, now))
        return cid

    def conversations(self) -> list[dict]:
        with self.conn() as c:
            rows = c.execute("""
                SELECT v.*, (SELECT j.id FROM job_links l JOIN jobs j ON j.id = l.job_id
                             WHERE l.conv_id = v.id AND NOT EXISTS (
                                 SELECT 1 FROM deleted_jobs d WHERE d.job_id = j.id
                             ) ORDER BY j.created_at DESC LIMIT 1) AS job_id
                FROM conversations v ORDER BY v.updated_at DESC""").fetchall()
            out = []
            for r in rows:
                d = dict(r)
                if d["job_id"]:
                    j = c.execute("SELECT state FROM jobs WHERE id=?", (d["job_id"],)).fetchone()
                    d["job_state"] = j["state"] if j else None
                out.append(d)
            return out

    def conversation(self, cid: str) -> dict | None:
        with self.conn() as c:
            r = c.execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()
            return dict(r) if r else None

    def rename(self, cid: str, title: str) -> None:
        with self.conn() as c:
            c.execute("UPDATE conversations SET title=? WHERE id=?", (title, cid))

    def delete_conversation(self, cid: str) -> None:
        """대화 기록만 지운다. 작업 폴더와 작업 상태는 남긴다(작업 기록에서 계속 보인다)."""
        with self.conn() as c:
            c.execute("DELETE FROM messages WHERE conv_id=?", (cid,))
            c.execute("DELETE FROM job_links WHERE conv_id=?", (cid,))
            c.execute("DELETE FROM conversations WHERE id=?", (cid,))

    def add_chat_cost(self, cid: str, usd: float) -> float:
        with self.conn() as c:
            c.execute("UPDATE conversations SET cost_usd = cost_usd + ? WHERE id=?", (usd, cid))
            r = c.execute("SELECT cost_usd FROM conversations WHERE id=?", (cid,)).fetchone()
            return float(r["cost_usd"]) if r else 0.0

    # ---- 메시지 ----
    def add_message(self, cid: str, role: str, kind: str, text: str = "", job_id: str | None = None,
                    data: dict | None = None) -> int:
        now = time.time()
        with self.conn() as c:
            cur = c.execute("INSERT INTO messages (conv_id, role, kind, text, job_id, data, created_at) "
                            "VALUES (?,?,?,?,?,?,?)",
                            (cid, role, kind, text, job_id, json.dumps(data or {}, ensure_ascii=False), now))
            c.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now, cid))
            return int(cur.lastrowid)

    def update_message_data(self, mid: int, **changes) -> None:
        with self.conn() as c:
            r = c.execute("SELECT data, conv_id FROM messages WHERE id=?", (mid,)).fetchone()
            if r is None:
                return
            data = json.loads(r["data"]) | changes
            c.execute("UPDATE messages SET data=? WHERE id=?", (json.dumps(data, ensure_ascii=False), mid))
            # 카드 내용이 바뀐 것도 실시간 갱신에 잡히게 대화의 시각을 올린다
            c.execute("UPDATE conversations SET updated_at=? WHERE id=?", (time.time(), r["conv_id"]))

    def messages(self, cid: str, limit: int = 500) -> list[dict]:
        with self.conn() as c:
            rows = c.execute("""
                SELECT * FROM messages m WHERE conv_id=?
                AND (m.kind NOT IN ('approval', 'run', 'result') OR NOT EXISTS (
                    SELECT 1 FROM deleted_jobs d WHERE d.job_id = m.job_id
                ))
                ORDER BY id DESC LIMIT ?
            """, (cid, limit)).fetchall()
        return [_msg(r) for r in reversed(rows)]

    def open_messages(self, job_id: str, kind: str) -> list[dict]:
        """아직 끝나지 않은(resolved/end가 없는) 승인·실행 카드."""
        with self.conn() as c:
            rows = c.execute("SELECT * FROM messages WHERE job_id=? AND kind=?", (job_id, kind)).fetchall()
        key = "resolved" if kind == "approval" else "end_state"
        return [m for m in map(_msg, rows) if not m["data"].get(key)]

    # ---- 작업 ----
    def link_job(self, job_id: str, cid: str) -> None:
        with self.conn() as c:
            c.execute("INSERT OR REPLACE INTO job_links VALUES (?,?)", (job_id, cid))

    def conv_of(self, job_id: str) -> str | None:
        with self.conn() as c:
            r = c.execute("SELECT conv_id FROM job_links WHERE job_id=?", (job_id,)).fetchone()
            return r["conv_id"] if r else None

    def jobs(self, limit: int = 200, conv_id: str | None = None, *, include_deleted: bool = False) -> list[dict]:
        q = ("SELECT j.*, l.conv_id, d.job_id IS NOT NULL AS deleted FROM jobs j "
             "LEFT JOIN job_links l ON l.job_id = j.id LEFT JOIN deleted_jobs d ON d.job_id = j.id "
             "WHERE (? OR d.job_id IS NULL)")
        args: tuple = (include_deleted,)
        if conv_id:
            q += " AND l.conv_id = ?"
            args += (conv_id,)
        with self.conn() as c:
            rows = c.execute(q + " ORDER BY j.created_at DESC LIMIT ?", (*args, limit)).fetchall()
        return [dict(r) for r in rows]

    def job(self, job_id: str) -> dict | None:
        with self.conn() as c:
            r = c.execute("SELECT j.*, l.conv_id FROM jobs j LEFT JOIN job_links l ON l.job_id = j.id "
                          "WHERE j.id=? AND NOT EXISTS (SELECT 1 FROM deleted_jobs d WHERE d.job_id=j.id)",
                          (job_id,)).fetchone()
            return dict(r) if r else None

    def delete_completed_job(self, job_id: str) -> bool:
        """Remove a completed job from the web app and retain its cost records."""
        with self.conn() as c:
            c.execute("""
                INSERT OR IGNORE INTO deleted_jobs (job_id)
                SELECT id FROM jobs WHERE id=? AND state='DONE'
            """, (job_id,))
            return c.execute("SELECT 1 FROM deleted_jobs WHERE job_id=?", (job_id,)).fetchone() is not None

    def set_job_state(self, job_id: str, state: str, note: str = "") -> None:
        with self.conn() as c:
            c.execute("UPDATE jobs SET state=?, note=?, updated_at=? WHERE id=?", (state, note, time.time(), job_id))

    # ---- 로그 ----
    def add_event(self, job_id: str, level: str, logger: str, text: str) -> None:
        with self.conn() as c:
            c.execute("INSERT INTO events (job_id, ts, level, logger, text) VALUES (?,?,?,?,?)",
                      (job_id, time.time(), level, logger, text))

    def events(self, job_id: str, after: int = 0, limit: int = 1000) -> list[dict]:
        with self.conn() as c:
            rows = c.execute("SELECT * FROM events WHERE job_id=? AND id>? ORDER BY id LIMIT ?",
                             (job_id, after, limit)).fetchall()
        return [dict(r) for r in rows]

    def last_event(self, job_id: str) -> dict | None:
        with self.conn() as c:
            r = c.execute("SELECT * FROM events WHERE job_id=? AND level != 'DEBUG' ORDER BY id DESC LIMIT 1",
                          (job_id,)).fetchone()
            return dict(r) if r else None

    # ---- 변경 감지(실시간 갱신용) ----
    def version(self) -> tuple:
        with self.conn() as c:
            return tuple(c.execute("""SELECT (SELECT IFNULL(MAX(id),0) FROM messages),
                                             (SELECT IFNULL(MAX(id),0) FROM events),
                                             (SELECT IFNULL(MAX(updated_at),0) FROM jobs),
                                             (SELECT IFNULL(MAX(updated_at),0) FROM conversations),
                                             (SELECT COUNT(*) FROM conversations),
                                             (SELECT COUNT(*) FROM deleted_jobs)""").fetchone())


def _msg(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["data"] = json.loads(d["data"] or "{}")
    return d
