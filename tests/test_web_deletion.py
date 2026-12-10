import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.job import JobStore, State, load_config
from app.web.db import WebDB
from app.web.server import create_app


class WebDeletionTest(unittest.TestCase):
    def test_completed_job_disappears_without_removing_cost(self):
        with TemporaryDirectory() as tmp, patch("app.web.server.Runner.start"):
            root = Path(tmp)
            db_path = root / "jobs.sqlite3"
            cfg = load_config()
            cfg["paths"].update(jobs_dir=str(root), db=str(db_path))
            app = create_app(cfg)
            db = WebDB(db_path)
            store = JobStore(db_path)
            finished = store.create("완성 영상", "")
            pending = store.create("진행 중인 작업", "")
            store.conn.close()
            cid = db.create_conversation()
            db.link_job(finished, cid)
            db.add_message(cid, "user", "text", "영상 요청")
            db.add_message(cid, "agent", "result", "완성", finished)
            db.set_job_state(finished, State.DONE.value)
            job_dir = root / finished
            job_dir.mkdir()
            (job_dir / "cost.json").write_text(json.dumps({"total_usd": .42}))
            (job_dir / "final.mp4").write_bytes(b"sample video")
            thumbnail = job_dir / "thumbnail.jpg"
            thumbnail.write_bytes(b"prior cover")

            with TestClient(app) as client:
                self.assertEqual(client.delete(f"/api/jobs/{finished}").status_code, 401)
                client.post("/api/login", json={"password": app.state.password}).raise_for_status()
                before = client.get("/api/overview").raise_for_status().json()
                self.assertEqual(sum(j["state"] == "DONE" for j in before["jobs"]), 1)
                self.assertEqual([(j["id"], j["featured"], j["production_cost"]) for j in before["videos"]],
                                 [(finished, True, .42)])
                version = before["videos"][0]["thumbnail_version"]
                self.assertEqual(client.get(f"/api/jobs/{finished}").json()["thumbnail_version"], version)
                thumbnail.write_bytes(b"replacement cover")
                current = client.get("/api/overview").json()["videos"][0]["thumbnail_version"]
                self.assertNotEqual(current, version)
                response = client.get(f"/api/jobs/{finished}/file/thumbnail.jpg?v={current}")
                self.assertEqual(response.content, b"replacement cover")
                self.assertEqual(response.headers["cache-control"], "no-cache")
                self.assertEqual(client.delete(f"/api/jobs/{pending}").status_code, 409)
                client.delete(f"/api/jobs/{finished}").raise_for_status()
                client.delete(f"/api/jobs/{finished}").raise_for_status()
                after = client.get("/api/overview").raise_for_status().json()
                self.assertEqual(sum(j["state"] == "DONE" for j in after["jobs"]), 0)
                self.assertEqual(after["videos"], [])
                self.assertEqual(before["cost_history"], after["cost_history"])
                self.assertEqual(sum(j["cost"] for j in after["cost_history"]), .42)
                self.assertEqual([j["id"] for j in client.get("/api/jobs").json()], [pending])
                for path in ("", "/file/final.mp4", "/events"):
                    self.assertEqual(client.get(f"/api/jobs/{finished}{path}").status_code, 404)
                conversation = client.get(f"/api/conversations/{cid}").json()
                self.assertEqual(conversation["jobs"], [])
                self.assertEqual([m["text"] for m in conversation["messages"]], ["영상 요청"])
            self.assertTrue((job_dir / "cost.json").is_file())

    def test_revision_can_display_original_cost_without_changing_dashboard_cost(self):
        from app.web.views import job_detail, job_summary

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "revision"
            directory.mkdir()
            (directory / "revision.json").write_text(json.dumps({"original_cost": .610111}))
            row = {"id": "revision", "concept": "래그", "source": "", "state": "DONE",
                   "created_at": 0, "updated_at": 0, "conv_id": "chat"}
            self.assertEqual(job_summary(row, root, None, [])["cost"], 0)
            detail = job_detail(row, root, None, [], load_config())
            self.assertEqual(detail["cost_detail"]["total"], 0)
            self.assertEqual(detail["original_cost"], .610111)
