"""웹 UI 실행기: 승인 단계마다 멈추고, 결정이 오면 그 단계부터 이어 가는지(stub, LLM 없음)."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from app.job import ROOT, State, load_config
from app.web.agent import ChatAgent
from app.web.db import WebDB
from app.web.runner import Runner


class WebRunnerTest(unittest.TestCase):
    def test_chat_start_pause_and_decide(self):
        with TemporaryDirectory() as d:
            cfg = load_config()
            cfg["paths"].update(db=f"{d}/jobs.sqlite3", jobs_dir=d, memory=f"{d}/memory.json")
            for role in cfg["agents"].values():
                role["mode"] = "stub"
            db = WebDB(Path(d) / "jobs.sqlite3")
            runner = Runner(cfg, db, Path(d), Path(d) / "jobs.sqlite3")  # 스레드는 띄우지 않고 _run을 직접 부른다
            chat = ChatAgent(cfg, db, runner, Path(d))
            cid = db.create_conversation()

            chat.handle(cid, "스택 영상 만들어 줘", ROOT / "samples" / "stack_lecture.pdf")
            job_id = runner.q.get_nowait()
            self.assertEqual(db.conversation(cid)["title"], "스택 영상")

            def run():
                runner.queued.clear()
                runner._run(job_id)
                return db.job(job_id)["state"]

            self.assertEqual(run(), State.AWAIT_OUTLINE_APPROVAL.value)
            self.assertEqual(run(), State.AWAIT_OUTLINE_APPROVAL.value)  # 결정 없이 다시 돌려도 그대로 기다린다

            chat.handle(cid, "좋아", None)  # 채팅으로 승인
            self.assertEqual(run(), State.AWAIT_SCRIPT_APPROVAL.value)

            runner.decide(job_id, "script", {"decision": "revise", "feedback": "훅을 질문으로"})
            self.assertEqual(run(), State.AWAIT_SCRIPT_APPROVAL.value)
            runner.decide(job_id, "script", {"decision": "approve"})
            self.assertEqual(run(), State.AWAIT_STORYBOARD_APPROVAL.value)

            kinds = [m["kind"] for m in db.messages(cid)]
            self.assertEqual(kinds.count("approval"), 4)
            approvals = [m for m in db.messages(cid) if m["kind"] == "approval"]
            self.assertTrue(all(m["data"].get("resolved") for m in approvals[:-1]))
            self.assertFalse(approvals[-1]["data"].get("resolved"))
            self.assertTrue(db.events(job_id))

            runner.cancel(job_id)
            self.assertEqual(db.job(job_id)["state"], State.CANCELLED.value)

            chat.handle(cid, "큐 영상 만들어 줘", None)
            self.assertEqual(db.conversation(cid)["title"], "큐 영상")
            self.assertEqual(db.conversations()[0]["title"], "큐 영상")


if __name__ == "__main__":
    unittest.main()
