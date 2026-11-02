from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile
import unittest

from export_training_telemetry import build, campaign_run, legacy_runs, metrics_run


class TrainingTelemetryTest(unittest.TestCase):
    def test_legacy_series_keeps_exact_steps(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "myruns.json"
            path.write_text(
                json.dumps(
                    {
                        "generated": "2026-01-01T00:00:00Z",
                        "runs": [
                            {
                                "id": "one",
                                "status": "Completed",
                                "step": 10,
                                "max_steps": 10,
                                "loss": 0.5,
                                "series": {
                                    "step": [5, 10],
                                    "loss": [1.0, 0.5],
                                    "grad_norm": [0.4, 0.3],
                                    "lr": [0.01, 0.001],
                                },
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            run = legacy_runs(path)[0]
            self.assertEqual([5, 10], [row["step"] for row in run["series"]])
            self.assertEqual(0.3, run["series"][1]["metrics"]["gradient_norm"])

    def test_metrics_jsonl_flattens_supported_scalars(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "arm" / "seed_7"
            root.mkdir(parents=True)
            (root / "metrics.jsonl").write_text(
                '{"step":1,"train_loss":2.0,"seconds":0.25,"development":{"loss":1.8},'
                '"channel_losses":{"math":1.5},"learning_rates":[0.01]}\n'
                '{"step":2,"train_loss":1.0,"seconds":0.5,"development":{"loss":0.9},'
                '"channel_losses":{"math":0.8},"learning_rates":[0.005]}\n',
                encoding="utf-8",
            )
            run = metrics_run(root)
            self.assertEqual([1, 2], [row["step"] for row in run["series"]])
            self.assertEqual(0.8, run["series"][1]["metrics"]["channel_math_loss"])
            self.assertEqual(1.0, run["series"][1]["metrics"]["loss"])
            self.assertEqual(0.9, run["series"][1]["metrics"]["development_loss"])
            self.assertEqual(0.5, run["series"][1]["wall_time_seconds"])

    def test_campaign_never_exports_local_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "campaign"
            root.mkdir()
            (root / "CAMPAIGN_STATUS.json").write_text(
                json.dumps({"status": "RUNNING", "seeds": [1], "completed": []}), encoding="utf-8"
            )
            (root / "CAMPAIGN_LAUNCH.json").write_text(
                json.dumps(
                    {
                        "checkpoint_sha256": "abc",
                        "packet_manifest_sha256": "def",
                        "preregistration_commit": "123",
                        "private_path": r"C:\secret\checkpoint.pt",
                    }
                ),
                encoding="utf-8",
            )
            encoded = json.dumps(campaign_run(root))
            self.assertNotIn("C:\\\\secret", encoded)
            self.assertNotIn("private_path", encoded)

    def test_build_writes_index_and_run_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source.json"
            source.write_text(
                json.dumps(
                    {
                        "runs": [
                            {
                                "id": "one",
                                "status": "Completed",
                                "series": {"step": [1], "loss": [1.25]},
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            output = root / "public"
            args = argparse.Namespace(
                output_dir=output,
                legacy_runs=source,
                metrics_run=[],
                campaign=[],
                probe=[],
                now="2026-01-01T00:00:00Z",
            )
            payload = build(args)
            self.assertEqual("2026-01-01T00:00:00Z", payload["generated_at"])
            self.assertTrue((output / "index.json").is_file())
            self.assertTrue((output / "runs" / "one.json").is_file())


if __name__ == "__main__":
    unittest.main()
