import os
import shutil
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from git import Repo
import requests
import uvicorn


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class BackendApiIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temp_dir = Path(tempfile.mkdtemp(prefix="sm_backend_test_"))
        cls.data_dir = cls.temp_dir / "data"
        cls.workspace_dir = cls.temp_dir / "workspaces"
        cls.repo_dir = cls.temp_dir / "sample-project"

        os.environ["SM_DATA_DIR"] = str(cls.data_dir)
        os.environ["SM_WORKSPACE_DIR"] = str(cls.workspace_dir)
        os.environ["DATABASE_URL"] = f"sqlite:///{(cls.temp_dir / 'test.db').as_posix()}"

        # Create a real local Git repository with two tagged versions
        cls.repo_dir.mkdir(parents=True)
        git_repo = Repo.init(cls.repo_dir)
        with git_repo.config_writer() as cw:
            cw.set_value("user", "name", "Test Engineer")
            cw.set_value("user", "email", "test@example.com")

        # v1.0.0 files:
        # app.py: 1 docstring line + 1 comment + 1 blank + 2 code = 5 lines (2 SLOC, 2 comments, 1 blank)
        (cls.repo_dir / "app.py").write_text(
            '"""App module"""\n# Main entry\n\ndef hello():\n    return "hi"\n',
            encoding="utf-8",
        )
        # utils.js: 3 block comment lines + 1 line comment + 1 blank + 3 code = 8 lines (3 SLOC, 4 comments, 1 blank)
        (cls.repo_dir / "utils.js").write_text(
            "/*\n * Utils\n */\n// helper\n\nexport function add(a, b) {\n  return a + b;\n}\n",
            encoding="utf-8",
        )
        git_repo.index.add(["app.py", "utils.js"])
        git_repo.index.commit("Initial release v1.0.0 #101")
        git_repo.create_tag("v1.0.0")

        # v2.0.0 changes: modify app.py (+2 SLOC), add helper.py with OO classes, remove utils.js
        (cls.repo_dir / "app.py").write_text(
            '"""App module"""\n# Main entry\n\ndef hello():\n    return "hi"\n\ndef bye():\n    return "bye"\n',
            encoding="utf-8",
        )
        (cls.repo_dir / "helper.py").write_text(
            "# Helper classes\nclass BaseService:\n    def ping(self):\n        return True\n\nclass MathService(BaseService):\n    def __init__(self, factor):\n        self.factor = factor\n    def double(self, x):\n        if x > 0:\n            return x * self.factor\n        return 0\n",
            encoding="utf-8",
        )
        git_repo.index.remove(["utils.js"], working_tree=True)
        git_repo.index.add(["app.py", "helper.py"])
        git_repo.index.commit("Release v2.0.0 #102")
        git_repo.create_tag("v2.0.0")

        # Import app after env vars are configured
        from app.main import create_app

        cls.port = _find_free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}/api/v1"

        app = create_app()
        config = uvicorn.Config(
            app, host="127.0.0.1", port=cls.port, log_level="error"
        )
        cls.server = uvicorn.Server(config)
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()

        # Wait until server responds
        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                resp = requests.get(f"{cls.base_url}/health", timeout=1)
                if resp.status_code == 200:
                    break
            except requests.RequestException:
                time.sleep(0.1)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.should_exit = True
        cls.thread.join(timeout=5)
        from app.core.database import engine

        engine.dispose()
        shutil.rmtree(cls.temp_dir, ignore_errors=True)

    def test_01_health_and_collectors(self) -> None:
        resp = requests.get(f"{self.base_url}/health", timeout=5)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "ok")
        collectors = {c["collector_id"]: c for c in data["collectors"]}
        self.assertTrue(collectors["loc_metrics"]["implemented"])
        self.assertTrue(collectors["complexity_metrics"]["implemented"])
        self.assertTrue(collectors["oo_metrics"]["implemented"])
        self.assertTrue(collectors["quality_metrics"]["implemented"])
        self.assertTrue(collectors["requirements_change_metrics"]["implemented"])
        self.assertTrue(collectors["cost_effort_metrics"]["implemented"])
        self.assertTrue(collectors["wrapped_tools"]["implemented"])

        tools_resp = requests.get(f"{self.base_url}/tools", timeout=5)
        self.assertEqual(tools_resp.status_code, 200)
        tool_ids = {t["tool_id"]: t for t in tools_resp.json()}
        self.assertTrue(tool_ids["lizard"]["available"])
        self.assertTrue(tool_ids["radon"]["available"])
        self.assertTrue(tool_ids["sonarqube"]["available"])

    def test_02_validation_errors_and_local_repo(self) -> None:
        # Empty input -> 422
        empty_resp = requests.post(
            f"{self.base_url}/repositories/validate",
            json={"remote_url": "   "},
            timeout=5,
        )
        self.assertEqual(empty_resp.status_code, 422)

        # Invalid source -> 422
        bad_resp = requests.post(
            f"{self.base_url}/repositories/validate",
            json={"remote_url": "not-a-valid-repo-or-path"},
            timeout=5,
        )
        self.assertEqual(bad_resp.status_code, 422)

        # Valid local repo -> 200
        ok_resp = requests.post(
            f"{self.base_url}/repositories/validate",
            json={"remote_url": str(self.repo_dir)},
            timeout=5,
        )
        self.assertEqual(ok_resp.status_code, 200)
        payload = ok_resp.json()
        self.assertTrue(payload["valid"])
        self.assertEqual(payload["provider"], "LocalGit")
        self.assertEqual(payload["name"], "sample-project")

    def test_03_github_validation_and_tag_unit_behavior(self) -> None:
        from app.modules.github_integration import GitHubClient, parse_github_url

        owner, repo = parse_github_url("https://github.com/fastapi/fastapi.git")
        self.assertEqual((owner, repo), ("fastapi", "fastapi"))

        mock_repo_resp = MagicMock(status_code=200)
        mock_repo_resp.json.return_value = {
            "owner": {"login": "fastapi"},
            "name": "fastapi",
            "full_name": "fastapi/fastapi",
            "html_url": "https://github.com/fastapi/fastapi",
            "clone_url": "https://github.com/fastapi/fastapi.git",
            "default_branch": "master",
            "language": "Python",
            "private": False,
            "description": "FastAPI framework",
            "stargazers_count": 100,
        }
        mock_tags_resp = MagicMock(status_code=200)
        mock_tags_resp.json.return_value = [
            {"name": "0.115.0", "commit": {"sha": "abc123"}}
        ]

        client = GitHubClient()
        with patch.object(client.session, "get", side_effect=[mock_repo_resp, mock_tags_resp]):
            meta = client.validate_repository("fastapi", "fastapi")
            tags = client.list_tags("fastapi", "fastapi")

        self.assertEqual(meta["full_name"], "fastapi/fastapi")
        self.assertEqual(tags[0]["name"], "0.115.0")
        self.assertEqual(tags[0]["commit_sha"], "abc123")

    def test_04_end_to_end_repo_tags_analysis_compare_and_report(self) -> None:
        # 1. Register repository
        reg_resp = requests.post(
            f"{self.base_url}/repositories",
            json={"remote_url": str(self.repo_dir)},
            timeout=5,
        )
        self.assertEqual(reg_resp.status_code, 201)
        repo_id = reg_resp.json()["id"]

        # Duplicate registration -> 409 Conflict
        dup_resp = requests.post(
            f"{self.base_url}/repositories",
            json={"remote_url": str(self.repo_dir)},
            timeout=5,
        )
        self.assertEqual(dup_resp.status_code, 409)

        # 2. Retrieve Git tags
        tags_resp = requests.get(f"{self.base_url}/repositories/{repo_id}/tags", timeout=5)
        self.assertEqual(tags_resp.status_code, 200)
        tag_names = [t["name"] for t in tags_resp.json()]
        self.assertEqual(set(tag_names), {"v1.0.0", "v2.0.0"})

        # 3. Select versions
        sel1 = requests.post(
            f"{self.base_url}/repositories/{repo_id}/versions/select",
            json={"ref_name": "v1.0.0", "ref_type": "tag"},
            timeout=5,
        )
        self.assertEqual(sel1.status_code, 201)
        sel2 = requests.post(
            f"{self.base_url}/repositories/{repo_id}/versions/select",
            json={"ref_name": "v2.0.0", "ref_type": "tag"},
            timeout=5,
        )
        self.assertEqual(sel2.status_code, 201)

        # 4. Run LOC analysis for v1.0.0
        an1_resp = requests.post(
            f"{self.base_url}/repositories/{repo_id}/analyses",
            json={"version_ref": "v1.0.0"},
            timeout=15,
        )
        self.assertEqual(an1_resp.status_code, 201)
        an1 = an1_resp.json()
        self.assertEqual(an1["status"], "completed")
        self.assertEqual(an1["files_scanned"], 2)

        by_collector_v1 = {m["collector_id"]: m for m in an1["metric_results"]}
        loc_v1 = by_collector_v1["loc_metrics"]
        self.assertEqual(loc_v1["status"], "completed")
        # app.py (2 SLOC, 2 comments, 1 blank, 5 total) + utils.js (3 SLOC, 4 comments, 1 blank, 8 total)
        self.assertEqual(loc_v1["summary_json"]["files_analyzed"], 2)
        self.assertEqual(loc_v1["summary_json"]["total_sloc"], 5)
        self.assertEqual(loc_v1["summary_json"]["total_comment_lines"], 6)
        self.assertEqual(loc_v1["summary_json"]["total_blank_lines"], 2)
        self.assertEqual(loc_v1["summary_json"]["total_lines"], 13)

        # Verify OO collector reports 0 classes cleanly without fabricating averages when no classes exist in v1
        self.assertEqual(by_collector_v1["oo_metrics"]["status"], "completed")
        self.assertEqual(by_collector_v1["oo_metrics"]["summary_json"]["classes_analyzed"], 0)
        self.assertIsNone(by_collector_v1["oo_metrics"]["summary_json"]["avg_wmc"])

        # 5. Compare before v2.0.0 is analyzed -> 404
        missing_cmp = requests.post(
            f"{self.base_url}/repositories/{repo_id}/compare",
            json={"base_version": "v1.0.0", "target_version": "v2.0.0"},
            timeout=5,
        )
        self.assertEqual(missing_cmp.status_code, 404)

        # 6. Run full analysis for v2.0.0
        an2_resp = requests.post(
            f"{self.base_url}/repositories/{repo_id}/analyses",
            json={"version_ref": "v2.0.0"},
            timeout=15,
        )
        self.assertEqual(an2_resp.status_code, 201)
        an2 = an2_resp.json()
        by_collector_v2 = {m["collector_id"]: m for m in an2["metric_results"]}
        # app.py (4 SLOC) + helper.py (10 SLOC) = 14 SLOC
        self.assertEqual(by_collector_v2["loc_metrics"]["summary_json"]["total_sloc"], 14)
        self.assertEqual(by_collector_v2["oo_metrics"]["summary_json"]["classes_analyzed"], 2)
        self.assertGreater(by_collector_v2["oo_metrics"]["summary_json"]["avg_wmc"], 0)
        self.assertEqual(by_collector_v2["requirements_change_metrics"]["summary_json"]["traceability_coverage_pct"], 100.0)

        # 7. Retrieve metric results + 4-Goal GQM evaluation
        met_resp = requests.get(
            f"{self.base_url}/repositories/{repo_id}/metrics",
            params={"version": "v2.0.0"},
            timeout=5,
        )
        self.assertEqual(met_resp.status_code, 200)
        met_data = met_resp.json()
        self.assertEqual(met_data["version_ref"], "v2.0.0")
        self.assertEqual(len(met_data["gqm_evaluation"]), 4)
        g1 = met_data["gqm_evaluation"][0]
        self.assertEqual(g1["goal_id"], "G1")
        self.assertEqual(g1["questions"][0]["metrics"][0]["value"], 14)

        # 8. Compare v1.0.0 -> v2.0.0
        cmp_resp = requests.post(
            f"{self.base_url}/repositories/{repo_id}/compare",
            json={"base_version": "v1.0.0", "target_version": "v2.0.0"},
            timeout=5,
        )
        self.assertEqual(cmp_resp.status_code, 200)
        cmp_data = cmp_resp.json()
        deltas = {d["metric_key"]: d for d in cmp_data["summary_deltas"]}
        self.assertEqual(deltas["total_sloc"]["base_value"], 5)
        self.assertEqual(deltas["total_sloc"]["target_value"], 14)
        self.assertEqual(deltas["total_sloc"]["delta"], 9)

        changed_by_path = {f["file_path"]: f for f in cmp_data["changed_files"]}
        self.assertEqual(changed_by_path["app.py"]["change_type"], "modified")
        self.assertEqual(changed_by_path["helper.py"]["change_type"], "added")
        self.assertEqual(changed_by_path["utils.js"]["change_type"], "removed")

        # 9. Verify wrapped CLI tools (Lizard + Radon) & external tool importers + aggregation
        ckjm_sample = "com.example.App 12 2 1 5 24 2 1 8\ncom.example.Helper 4 1 0 2 9 1 2 3\n"
        imp_ckjm = requests.post(
            f"{self.base_url}/repositories/{repo_id}/tools/import",
            json={"tool_name": "ckjm", "raw_content": ckjm_sample, "version_ref": "v2.0.0"},
            timeout=5,
        )
        self.assertEqual(imp_ckjm.status_code, 201)
        self.assertEqual(imp_ckjm.json()["normalized_metrics_json"]["avg_wmc"], 8.0)

        cc_sample = '[{"type":"issue","check_name":"MethodComplexity","categories":["Complexity"],"severity":"major","remediation_points":50000,"location":{"path":"helper.py"}}]'
        imp_cc = requests.post(
            f"{self.base_url}/repositories/{repo_id}/tools/import",
            json={"tool_name": "codeclimate", "raw_content": cc_sample, "version_ref": "v2.0.0"},
            timeout=5,
        )
        self.assertEqual(imp_cc.status_code, 201)
        self.assertEqual(imp_cc.json()["normalized_metrics_json"]["complexity_issues"], 1)

        agg_resp = requests.get(
            f"{self.base_url}/repositories/{repo_id}/tools/aggregated",
            params={"version": "v2.0.0"},
            timeout=5,
        )
        self.assertEqual(agg_resp.status_code, 200)
        agg = agg_resp.json()
        self.assertIn("lizard", agg["wrapped_tools_active"])
        self.assertIn("radon", agg["wrapped_tools_active"])
        self.assertIn("ckjm", agg["external_tools_synced"])
        rows_by_metric = {r["metric"]: r for r in agg["comparison_rows"]}
        self.assertGreater(rows_by_metric["Source Lines (SLOC / NLOC)"]["lizard"], 0)
        self.assertEqual(rows_by_metric["Avg. WMC"]["ckjm"], 8.0)

        # 10. Generate report for v2.0.0 compared against v1.0.0
        rep_resp = requests.post(
            f"{self.base_url}/repositories/{repo_id}/reports",
            json={
                "version_ref": "v2.0.0",
                "compare_to_version": "v1.0.0",
                "format": "json",
            },
            timeout=5,
        )
        self.assertEqual(rep_resp.status_code, 201)
        report = rep_resp.json()
        self.assertEqual(report["content_json"]["loc_summary"]["total_sloc"], 14)
        self.assertIn("insights", report["content_json"])
        self.assertIn("Version Comparison (v1.0.0 -> v2.0.0)", report["content_markdown"])
        self.assertIn("## 5. Recommendations", report["content_markdown"])

        # Fetch report by ID
        get_rep = requests.get(f"{self.base_url}/reports/{report['id']}", timeout=5)
        self.assertEqual(get_rep.status_code, 200)
        self.assertEqual(get_rep.json()["id"], report["id"])


if __name__ == "__main__":
    unittest.main()
