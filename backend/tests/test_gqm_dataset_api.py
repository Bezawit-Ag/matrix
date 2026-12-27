import os
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

import requests
import uvicorn


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class GqmDatasetApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temp_dir = Path(tempfile.mkdtemp(prefix="sm_gqm_test_"))
        os.environ["SM_DATA_DIR"] = str(cls.temp_dir / "backend_data")
        os.environ["SM_WORKSPACE_DIR"] = str(cls.temp_dir / "workspaces")
        os.environ["DATABASE_URL"] = f"sqlite:///{(cls.temp_dir / 'test.db').as_posix()}"

        from app.main import create_app

        cls.port = _find_free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}/api/v1"
        app = create_app()
        config = uvicorn.Config(app, host="127.0.0.1", port=cls.port, log_level="error")
        cls.server = uvicorn.Server(config)
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()

        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                r = requests.get(f"{cls.base_url}/health", timeout=1)
                if r.status_code == 200:
                    break
            except requests.RequestException:
                time.sleep(0.1)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.should_exit = True
        cls.thread.join(timeout=5)
        from app.core.database import engine

        engine.dispose()

    def test_cors_allows_vite_dev_origin(self) -> None:
        resp = requests.options(
            f"{self.base_url}/summary",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
            timeout=5,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("access-control-allow-origin"), "http://localhost:5173")

    def test_summary_and_goals_and_raw_endpoints(self) -> None:
        summary_resp = requests.get(f"{self.base_url}/summary", timeout=5)
        self.assertEqual(summary_resp.status_code, 200)
        summary = summary_resp.json()
        self.assertEqual(summary["status_counts"]["total"], 27)
        self.assertEqual(len(summary["goals"]), 5)

        goals_resp = requests.get(f"{self.base_url}/goals", timeout=5)
        self.assertEqual(goals_resp.status_code, 200)
        goals = goals_resp.json()
        self.assertEqual([g["goal_id"] for g in goals["goals"]], ["G1", "G2", "G3", "G4", "G5"])

        g1_resp = requests.get(f"{self.base_url}/goals/G1", timeout=5)
        self.assertEqual(g1_resp.status_code, 200)
        g1 = g1_resp.json()
        self.assertIn("v1.14.0", g1["by_version"])
        self.assertIn("v1.15.2", g1["by_version"])
        self.assertIn("g1_size.json", g1["by_version"]["v1.14.0"]["details"])

        g_missing = requests.get(f"{self.base_url}/goals/G99", timeout=5)
        self.assertEqual(g_missing.status_code, 404)

        raw_resp = requests.get(f"{self.base_url}/raw", timeout=5)
        self.assertEqual(raw_resp.status_code, 200)
        raw_payload = raw_resp.json()
        self.assertGreater(raw_payload["total_files"], 10)
        self.assertIn("process", raw_payload["folders"])

        preview_resp = requests.get(
            f"{self.base_url}/raw/content",
            params={"path": "v1.14.0/loc_summary.txt", "max_lines": 10},
            timeout=5,
        )
        self.assertEqual(preview_resp.status_code, 200)
        self.assertIn("relative_path", preview_resp.json())

        download_resp = requests.get(
            f"{self.base_url}/raw/download",
            params={"path": "v1.14.0/loc_summary.txt"},
            timeout=5,
        )
        self.assertEqual(download_resp.status_code, 200)
        self.assertIn("attachment;", download_resp.headers.get("content-disposition", ""))

        traversal_resp = requests.get(
            f"{self.base_url}/raw/content",
            params={"path": "../../config.yaml"},
            timeout=5,
        )
        self.assertEqual(traversal_resp.status_code, 422)


if __name__ == "__main__":
    unittest.main()
