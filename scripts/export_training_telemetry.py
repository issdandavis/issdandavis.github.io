#!/usr/bin/env python3
"""Export publication-safe training telemetry for the static website.

The exporter reads append-only local artifacts and writes a small static API:

* ``index.json`` lists runs and their publication state.
* ``runs/<run-id>.json`` stores exact scalar samples.
* ``details/<run-id>-step-<step>.json`` stores optional byte/bit probes.

Local paths, command lines, raw checkpoint payloads, and source documents are
never copied.  Historical data stays at its recorded resolution; missing
per-step points are not interpolated.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import time
from typing import Any, Iterable


INDEX_SCHEMA = "aethermoore.training-index.v1"
RUN_SCHEMA = "aethermoore.training-run.v1"
DETAIL_SCHEMA = "aethermoore.training-byte-detail.v1"
SAFE_ID = re.compile(r"[^a-z0-9]+")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def iso_mtime(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat().replace("+00:00", "Z")


def slug(value: str) -> str:
    result = SAFE_ID.sub("-", value.lower()).strip("-")
    if not result:
        raise ValueError("run id has no safe characters")
    return result[:96]


def finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected an object in {path.name}")
    return payload


def atomic_json(path: Path, payload: Any, *, compact: bool = False) -> None:
    options: dict[str, Any] = {"sort_keys": True, "allow_nan": False}
    if compact:
        options["separators"] = (",", ":")
    else:
        options["indent"] = 2
    encoded = json.dumps(payload, **options) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(encoded, encoding="utf-8", newline="\n")
    temporary.replace(path)


def _series_point(step: int, metrics: dict[str, Any], *, wall_time: float | None = None) -> dict[str, Any]:
    clean = {key: float(value) for key, value in metrics.items() if finite_number(value)}
    if not clean:
        raise ValueError(f"step {step} has no finite scalar metrics")
    point: dict[str, Any] = {"step": int(step), "metrics": clean}
    if wall_time is not None and finite_number(wall_time):
        point["wall_time_seconds"] = float(wall_time)
    return point


def _write_run(output: Path, run: dict[str, Any]) -> dict[str, Any]:
    run_id = slug(str(run["id"]))
    run["id"] = run_id
    series = run.get("series", [])
    if series:
        steps = [int(row["step"]) for row in series]
        if steps != sorted(set(steps)):
            raise ValueError(f"{run_id}: scalar steps must be unique and ordered")
    metrics = sorted({key for row in series for key in row.get("metrics", {})})
    run["available_metrics"] = metrics
    run["series_points"] = len(series)
    relative = f"/static/data/training/runs/{run_id}.json"
    atomic_json(output / "runs" / f"{run_id}.json", run, compact=True)
    return {
        "id": run_id,
        "label": run["label"],
        "model": run["model"],
        "experiment": run["experiment"],
        "status": run["status"],
        "updated_at": run["updated_at"],
        "source_kind": run["source_kind"],
        "series_points": len(series),
        "available_metrics": metrics,
        "detail_steps": [int(row["step"]) for row in run.get("detail_snapshots", [])],
        "data_url": relative,
        "claim_boundary": run["claim_boundary"],
    }


def legacy_runs(path: Path) -> list[dict[str, Any]]:
    payload = read_json(path)
    generated = str(payload.get("generated") or iso_mtime(path))
    runs: list[dict[str, Any]] = []
    for source in payload.get("runs", []):
        if not isinstance(source, dict):
            continue
        series = source.get("series") or {}
        steps = series.get("step") or []
        losses = series.get("loss") or []
        if len(steps) != len(losses) or not steps:
            continue
        gradients = series.get("grad_norm") or []
        rates = series.get("lr") or []
        points = []
        for index, (step, loss) in enumerate(zip(steps, losses)):
            values: dict[str, Any] = {"loss": loss}
            if index < len(gradients):
                values["gradient_norm"] = gradients[index]
            if index < len(rates):
                values["learning_rate"] = rates[index]
            points.append(_series_point(int(step), values))
        run_id = slug(str(source.get("id") or source.get("real_id") or "historical-run"))
        runs.append(
            {
                "schema": RUN_SCHEMA,
                "id": run_id,
                "label": str(source.get("real_id") or source.get("id") or run_id),
                "model": "Qwen2.5-Coder-0.5B",
                "experiment": "SCBE code adapter fine-tune",
                "status": str(source.get("status") or "UNKNOWN").upper(),
                "source_kind": "historical-local-series",
                "updated_at": generated,
                "claim_boundary": (
                    "Historical training diagnostics at the trainer's recorded five-step cadence. "
                    "This feed does not supply a held-out capability result for the run."
                ),
                "series_resolution": {"kind": "recorded", "stride_steps": 5},
                "series": points,
                "summary": {
                    "final_step": int(source.get("step") or steps[-1]),
                    "target_steps": int(source.get("max_steps") or steps[-1]),
                    "final_loss": float(source.get("loss") or losses[-1]),
                },
                "detail_snapshots": [],
            }
        )
    return runs


def _flatten_metrics(row: dict[str, Any]) -> dict[str, float]:
    metrics: dict[str, float] = {}
    for key, value in row.items():
        if key in {"step", "wall_time_seconds", "timestamp", "channel", "seconds"}:
            continue
        if finite_number(value):
            metrics[key] = float(value)
        elif key == "development" and isinstance(value, dict):
            for metric, metric_value in value.items():
                if finite_number(metric_value):
                    metrics[f"development_{slug(str(metric))}"] = float(metric_value)
        elif key == "channel_losses" and isinstance(value, dict):
            for channel, channel_value in value.items():
                if finite_number(channel_value):
                    metrics[f"channel_{slug(str(channel))}_loss"] = float(channel_value)
        elif key == "learning_rates" and isinstance(value, list):
            for index, rate in enumerate(value):
                if finite_number(rate):
                    metrics[f"learning_rate_{index}"] = float(rate)
    if "loss" not in metrics and "train_loss" in metrics:
        metrics["loss"] = metrics["train_loss"]
    return metrics


def metrics_run(run_dir: Path) -> dict[str, Any]:
    metrics_path = run_dir / "metrics.jsonl"
    if not metrics_path.is_file():
        raise FileNotFoundError(metrics_path)
    points = []
    for line_number, line in enumerate(metrics_path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if not isinstance(row, dict) or "step" not in row:
            raise ValueError(f"{metrics_path.name}:{line_number}: missing step")
        points.append(
            _series_point(
                int(row["step"]),
                _flatten_metrics(row),
                wall_time=row.get("wall_time_seconds", row.get("seconds")),
            )
        )
    status_payload = read_json(run_dir / "RUN_STATUS.json") if (run_dir / "RUN_STATUS.json").is_file() else {}
    report_payload = read_json(run_dir / "REPORT.json") if (run_dir / "REPORT.json").is_file() else {}
    identity_dir = run_dir.parent if run_dir.name in {"clay_full_system_run", "run"} else run_dir
    run_id = slug("-".join(part for part in identity_dir.parts[-2:] if part))
    model = str(status_payload.get("model") or report_payload.get("model") or "Clay")
    status = str(status_payload.get("status") or report_payload.get("status") or "RUNNING").upper()
    label = identity_dir.name.replace("-20261029-v1", "").replace("-", " ").replace("_", " ")
    return {
        "schema": RUN_SCHEMA,
        "id": run_id,
        "label": label,
        "model": model,
        "experiment": str(report_payload.get("experiment") or identity_dir.name),
        "status": status,
        "source_kind": "append-only-metrics-jsonl",
        "updated_at": iso_mtime(metrics_path),
        "claim_boundary": (
            "Scalar training telemetry from an append-only metrics ledger. "
            "Training loss alone does not establish held-out capability or promotion."
        ),
        "series_resolution": {"kind": "recorded", "stride_steps": None},
        "series": points,
        "summary": {
            "start_step": points[0]["step"] if points else None,
            "final_step": points[-1]["step"] if points else None,
        },
        "detail_snapshots": [],
    }


def campaign_run(path: Path) -> dict[str, Any]:
    status_path = path / "CAMPAIGN_STATUS.json"
    launch_path = path / "CAMPAIGN_LAUNCH.json"
    status = read_json(status_path)
    launch = read_json(launch_path)
    seed_rows = []
    for seed in status.get("seeds", []):
        report_path = path / f"seed-{seed}" / "E70C_ROOT_BYPASS.json"
        if not report_path.is_file():
            seed_rows.append({"seed": int(seed), "status": "RUNNING_OR_PENDING"})
            continue
        report = read_json(report_path)
        arms = []
        for arm in report.get("arms", []):
            heldout = ((arm.get("courses") or {}).get("heldout") or {})
            arms.append(
                {
                    "arm": str(arm.get("arm") or "unknown"),
                    "heldout_loss": heldout.get("loss"),
                    "heldout_byte_accuracy": heldout.get("byte_accuracy"),
                    "train_loss_first": arm.get("train_loss_first"),
                    "train_loss_last": arm.get("train_loss_last"),
                    "train_loss_mean": arm.get("train_loss_mean"),
                    "binding_gap": arm.get("binding_gap_wrong_minus_correct"),
                }
            )
        seed_rows.append(
            {
                "seed": int(seed),
                "status": str(report.get("screen_status") or report.get("status") or "COMPLETE"),
                "arms": arms,
            }
        )
    completed = [int(seed) for seed in status.get("completed", [])]
    aggregate_path = path / str(status.get("summary") or "E71B_PAIRED_REPLICATION_SUMMARY.json")
    aggregate = read_json(aggregate_path) if aggregate_path.is_file() else {}
    run_id = slug(path.name.replace("-20261102-v1", ""))
    return {
        "schema": RUN_SCHEMA,
        "id": run_id,
        "label": "E71b paired root-bypass replication",
        "model": "Clay full-system byte model",
        "experiment": "E71b paired shared-root replication",
        "status": str(status.get("status") or "UNKNOWN").upper(),
        "source_kind": "campaign-receipts",
        "updated_at": iso_mtime(status_path),
        "claim_boundary": str(
            aggregate.get("claim_boundary")
            or (
                "A controlled multi-seed replication. The active feed reports campaign state and sealed seed "
                "summaries. Its E70C trainer did not persist per-step losses, so no missing curve is reconstructed."
            )
        ),
        "lineage": {
            "checkpoint_sha256": launch.get("checkpoint_sha256"),
            "packet_manifest_sha256": launch.get("packet_manifest_sha256"),
            "preregistration_commit": launch.get("preregistration_commit"),
        },
        "series_resolution": {"kind": "summary-only", "stride_steps": None},
        "series": [],
        "summary": {
            "completed_seeds": len(completed),
            "total_seeds": len(status.get("seeds", [])),
            "verdict": aggregate.get("verdict") or status.get("verdict"),
            "mean_heldout_losses": aggregate.get("mean_heldout_losses"),
            "primary_effects": aggregate.get("primary_effects"),
            "primary_gates": aggregate.get("primary_gates"),
            "seeds": seed_rows,
        },
        "detail_snapshots": [],
    }


def _validate_probe_rows(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    clean = []
    for row in rows:
        bit_probabilities = row.get("bit_probability_one") or []
        target_bits = row.get("target_bits") or []
        predicted_bits = row.get("predicted_bits") or []
        if len(bit_probabilities) != 8 or len(target_bits) != 8 or len(predicted_bits) != 8:
            raise ValueError("byte probe rows require eight bit lanes")
        if any(not finite_number(value) or not 0 <= float(value) <= 1 for value in bit_probabilities):
            raise ValueError("bit probabilities must be finite values in [0, 1]")
        clean.append(row)
    return clean


def attach_probe(output: Path, runs: list[dict[str, Any]], probe_path: Path) -> None:
    source = read_json(probe_path)
    checkpoint = source.get("checkpoint") or {}
    probe = source.get("probe") or {}
    rows = _validate_probe_rows(probe.get("rows") or [])
    checkpoint_hash = checkpoint.get("checkpoint_sha256")
    target = next(
        (
            run
            for run in runs
            if checkpoint_hash
            and checkpoint_hash == (run.get("lineage") or {}).get("checkpoint_sha256")
        ),
        None,
    )
    if target is None:
        target = {
            "schema": RUN_SCHEMA,
            "id": "clay-parent-public-byte-probe",
            "label": "Clay parent public byte probe",
            "model": "Clay full-system byte model",
            "experiment": "Frozen checkpoint instrumentation",
            "status": "MEASURED",
            "source_kind": "public-byte-probe",
            "updated_at": iso_mtime(probe_path),
            "claim_boundary": str(source.get("claim_boundary") or "Telemetry demonstration only."),
            "lineage": {"checkpoint_sha256": checkpoint_hash},
            "series_resolution": {"kind": "single-probe", "stride_steps": None},
            "series": [],
            "summary": {},
            "detail_snapshots": [],
        }
        runs.append(target)
    step = int(checkpoint.get("checkpoint_step") or 0)
    run_id = slug(str(target["id"]))
    detail_name = f"{run_id}-step-{step:06d}.json"
    detail = {
        "schema": DETAIL_SCHEMA,
        "run_id": run_id,
        "step": step,
        "label": str(probe.get("label") or "Byte probe"),
        "claim_boundary": str(source.get("claim_boundary") or "Telemetry demonstration only."),
        "source_utf8": probe.get("source_utf8"),
        "mean_cross_entropy": float(probe["mean_cross_entropy"]),
        "byte_accuracy": float(probe["byte_accuracy"]),
        "rows": rows,
    }
    atomic_json(output / "details" / detail_name, detail, compact=True)
    target.setdefault("detail_snapshots", []).append(
        {
            "step": step,
            "label": detail["label"],
            "data_url": f"/static/data/training/details/{detail_name}",
        }
    )
    if not target.get("series"):
        target["series"] = [
            _series_point(
                step,
                {
                    "probe_cross_entropy": probe["mean_cross_entropy"],
                    "probe_byte_accuracy": probe["byte_accuracy"],
                },
            )
        ]
    target.setdefault("summary", {}).update(
        {
            "probe_positions": len(rows),
            "probe_cross_entropy": float(probe["mean_cross_entropy"]),
            "probe_byte_accuracy": float(probe["byte_accuracy"]),
        }
    )


def build(args: argparse.Namespace) -> dict[str, Any]:
    output = args.output_dir.resolve()
    runs: list[dict[str, Any]] = []
    if args.legacy_runs:
        runs.extend(legacy_runs(args.legacy_runs.resolve(strict=True)))
    for path in args.metrics_run:
        runs.append(metrics_run(path.resolve(strict=True)))
    for path in args.campaign:
        runs.append(campaign_run(path.resolve(strict=True)))
    for path in args.probe:
        attach_probe(output, runs, path.resolve(strict=True))
    if not runs:
        raise RuntimeError("no telemetry sources were supplied")
    entries = [_write_run(output, run) for run in runs]
    entries.sort(key=lambda row: (row["status"] != "RUNNING", row["label"].lower()))
    payload = {
        "schema": INDEX_SCHEMA,
        "generated_at": args.now or utc_now(),
        "refresh_seconds": 30,
        "publication_boundary": (
            "Read-only, sanitized snapshots. This feed exposes no local paths, credentials, "
            "checkpoint bytes, source documents, or execution controls."
        ),
        "runs": entries,
    }
    atomic_json(output / "index.json", payload)
    return payload


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--output-dir", type=Path, required=True)
    result.add_argument("--legacy-runs", type=Path)
    result.add_argument("--metrics-run", type=Path, action="append", default=[])
    result.add_argument("--campaign", type=Path, action="append", default=[])
    result.add_argument("--probe", type=Path, action="append", default=[])
    result.add_argument("--now", help="fixed generated_at value for deterministic tests")
    result.add_argument(
        "--watch-seconds",
        type=float,
        default=0,
        help="rebuild the atomic snapshot at this interval; zero performs one export",
    )
    return result


def main() -> int:
    args = parser().parse_args()
    if args.watch_seconds < 0:
        raise ValueError("--watch-seconds must be non-negative")
    try:
        while True:
            payload = build(args)
            print(
                json.dumps({"generated_at": payload["generated_at"], "runs": len(payload["runs"])}, indent=2),
                flush=True,
            )
            if args.watch_seconds == 0:
                break
            time.sleep(args.watch_seconds)
    except KeyboardInterrupt:
        print("telemetry watcher stopped", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
