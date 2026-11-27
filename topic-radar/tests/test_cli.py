import json
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "topic_radar.py"
SYNC_SCRIPT = ROOT / "scripts" / "sync_feishu.py"
FIXTURE = ROOT / "tests" / "fixtures" / "sample.json"


class TopicRadarCliTest(unittest.TestCase):
    def test_feishu_sync_separates_new_rows_and_metric_only_updates(self):
        spec = importlib.util.spec_from_file_location("sync_feishu", SYNC_SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        class FakeClient:
            base_token = "secret_base_token"

            def __init__(self):
                self.calls = []

            def run(self, args):
                self.calls.append(args)
                if "+record-list" in args:
                    return {"data": {"fields": ["选题"], "data": [["旧选题"]], "record_id_list": ["rec1"], "has_more": False}}
                return {"data": {}}

        client = FakeClient()
        result = module.sync_table(client, "全平台热点", "table1", "选题", [
            {"选题": "旧选题", "雷达分": 75, "处理状态": "待处理", "证据缺口": None},
            {"选题": "新选题", "雷达分": 60, "起爆等级": "证据不足"},
        ])
        self.assertEqual(result, {"created": 1, "updated": 1})
        update = next(call for call in client.calls if "+record-batch-update" in call)
        update_payload = json.loads(update[update.index("--json") + 1])
        self.assertEqual(update_payload, {"update_records": {"rec1": {"雷达分": 75}}})
        create = next(call for call in client.calls if "+record-batch-create" in call)
        create_payload = json.loads(create[create.index("--json") + 1])
        self.assertEqual(create_payload, {"create_records": [{"选题": "新选题", "雷达分": 60, "起爆等级": ["证据不足"]}]})

    def test_cli_keeps_platform_and_competitor_topics_in_separate_streams(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "radar.json"
            completed = subprocess.run(
                [sys.executable, str(SCRIPT), "--input", str(FIXTURE), "--output", str(output)],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(completed.returncode, 0, completed.stderr)
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual([item["topic"] for item in payload["platform_topics"]], ["AI 硬件盘点"])
            platform_topic = payload["platform_topics"][0]
            self.assertEqual(platform_topic["evidence_count"], 1)
            self.assertIsNone(platform_topic["competitor_anomaly_score"])

            self.assertEqual([item["topic"] for item in payload["competitor_topics"]], ["用 AI 自动生成选题"])
            competitor_topic = payload["competitor_topics"][0]
            self.assertEqual(competitor_topic["evidence_count"], 2)
            self.assertEqual(competitor_topic["competitor_anomaly_score"], 80)
            self.assertEqual(competitor_topic["accounts"], ["Mandy", "Winnie"])

            self.assertEqual(len(payload["feishu_rows"]["全平台热点"]), 1)
            self.assertEqual(len(payload["feishu_rows"]["对标账号选题"]), 1)
            self.assertEqual(payload["coverage"]["posts"], 4)

    def test_cli_preserves_missing_growth_as_missing_evidence(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "radar.json"
            subprocess.run(
                [sys.executable, str(SCRIPT), "--input", str(FIXTURE), "--output", str(output)],
                check=True,
            )

            payload = json.loads(output.read_text(encoding="utf-8"))
            hardware = payload["platform_topics"][0]
            self.assertIsNone(hardware["growth_score"])
            self.assertIn("增长速度", hardware["missing_evidence"])
            self.assertLess(hardware["confidence"], 0.8)

    def test_cli_builds_same_age_baseline_and_mad_from_history(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "radar.json"
            subprocess.run(
                [sys.executable, str(SCRIPT), "--input", str(FIXTURE), "--output", str(output)],
                check=True,
                capture_output=True,
                text=True,
            )
            payload = json.loads(output.read_text(encoding="utf-8"))
            mandy = next(item for item in payload["posts"] if item["post_id"] == "x1")
            self.assertEqual(mandy["baseline"]["same_age_median"], 200)
            self.assertEqual(mandy["baseline"]["same_age_mad"], 20)
            self.assertEqual(mandy["baseline"]["sample_size"], 5)
            self.assertEqual(mandy["relative_r"], 6)
            self.assertGreater(mandy["robust_z"], 10)

    def test_cross_platform_presence_without_growth_is_not_full_resonance(self):
        payload = {
            "run": {"keyword_cluster": "AI", "sampled_at": "2026-08-07 12:00:00", "coverage": {"time_window": "24小时"}},
            "topics": [{"topic": "智能体", "demand_score": 80, "fit_score": 70, "supply_gap_score": 60}],
            "posts": [
                {"platform": "xiaohongshu", "post_id": "x", "topic": "智能体", "source_type": "platform_hotspot", "source_query": "AI", "published_at": "2026-08-07 10:00:00", "snapshots": [{"age_hours": 2, "engagement": 100}]},
                {"platform": "bilibili", "post_id": "b", "topic": "智能体", "source_type": "platform_hotspot", "source_query": "AI", "published_at": "2026-08-07 10:00:00", "snapshots": [{"age_hours": 2, "engagement": 100}]}
            ]
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "input.json"
            output = Path(temp_dir) / "output.json"
            input_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            subprocess.run([sys.executable, str(SCRIPT), "--input", str(input_path), "--output", str(output)], check=True)
            result = json.loads(output.read_text(encoding="utf-8"))["platform_topics"][0]
            self.assertEqual(result["cross_platform_score"], 50)
            self.assertIn("增长速度", result["missing_evidence"])

    def test_platform_radar_rejects_posts_outside_the_time_window(self):
        payload = {
            "run": {"keyword_cluster": "AI", "sampled_at": "2026-08-07 12:00:00", "coverage": {"time_window": "24小时"}},
            "topics": [{"topic": "旧闻", "demand_score": 90, "fit_score": 90, "supply_gap_score": 90}],
            "posts": [{
                "platform": "bilibili", "post_id": "old", "topic": "旧闻",
                "source_type": "platform_hotspot", "source_query": "AI",
                "published_at": "2026-05-01 12:00:00", "snapshots": [{"age_hours": 2000, "engagement": 999999}]
            }]
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "input.json"
            output = Path(temp_dir) / "output.json"
            input_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            subprocess.run([sys.executable, str(SCRIPT), "--input", str(input_path), "--output", str(output)], check=True)
            result = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(result["platform_topics"], [])
            self.assertEqual(result["coverage"]["dropped_outside_window"], 1)

    def test_cli_rejects_unclassified_sources(self):
        payload = {
            "run": {"keyword_cluster": "AI", "sampled_at": "2026-08-07 12:00:00", "coverage": {"time_window": "24小时"}},
            "topics": [{"topic": "智能体"}],
            "posts": [{"platform": "bilibili", "post_id": "x", "topic": "智能体", "source_type": "unknown", "published_at": "2026-08-07 11:00:00"}]
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "input.json"
            output = Path(temp_dir) / "output.json"
            input_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            completed = subprocess.run([sys.executable, str(SCRIPT), "--input", str(input_path), "--output", str(output)], capture_output=True, text=True)
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("source_type", completed.stderr)

    def test_feishu_preview_does_not_expose_token(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "radar.json"
            subprocess.run(
                [sys.executable, str(SCRIPT), "--input", str(FIXTURE), "--output", str(output)],
                check=True,
                capture_output=True,
                text=True,
            )
            completed = subprocess.run(
                [
                    sys.executable,
                    str(SYNC_SCRIPT),
                    "--input",
                    str(output),
                    "--base-token",
                    "secret_base_token",
                    "--platform-topic-table",
                    "platform_topic_table",
                    "--competitor-topic-table",
                    "competitor_topic_table",
                    "--evidence-table",
                    "evidence_table",
                    "--run-table",
                    "run_table",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertNotIn("secret_base_token", completed.stdout)
            preview = json.loads(completed.stdout)
            self.assertEqual(preview["mode"], "preview")
            self.assertEqual(preview["tables"]["全平台热点"], 1)
            self.assertEqual(preview["tables"]["对标账号选题"], 1)


if __name__ == "__main__":
    unittest.main()
