import unittest

from app.cli import TerminalApprover
from app.schemas import FactIssue, FactReport, Script


class FactGateTest(unittest.TestCase):
    def test_auto_waits_only_for_confirmed_errors(self):
        cli = TerminalApprover(auto=True)
        for grounding, expected in [("error", "wait"), ("model_knowledge", "approve")]:
            report = FactReport(issues=[FactIssue(scene_id=1, sentence="문장", grounding=grounding)])
            decision, _ = cli.review_script(Script(concept="예시", scenes=[]), report)
            self.assertEqual(decision, expected)

    def test_repeated_auto_resume_stays_pending_until_manual_decision(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from app.job import Job, JobStore, State
        from app.orchestrator import Pipeline

        with TemporaryDirectory() as directory:
            pipe = Pipeline.__new__(Pipeline)
            pipe.jobs_dir = Path(directory)
            pipe.store = JobStore(pipe.jobs_dir / "jobs.db")
            pipe.approver = TerminalApprover(auto=True)
            source = Path("example.pdf")
            job_id = pipe.store.create("예시", str(source))
            job = Job(job_id, "예시", source, pipe.jobs_dir)
            job.save("script", Script(concept="예시", scenes=[]))
            job.save("factcheck", FactReport(issues=[FactIssue(scene_id=1, sentence="문장", grounding="error")]))
            pipe.store.set_state(job_id, State.FACT_CHECKED)
            for _ in range(2):
                self.assertEqual(pipe.run(job_id), State.AWAIT_SCRIPT_APPROVAL)
            pipe.approver = TerminalApprover(auto=False)
            with patch("builtins.input", return_value="c"):
                self.assertEqual(pipe.run(job_id), State.CANCELLED)
            self.assertFalse(job.has("storyboard"))
            pipe.store.conn.close()
