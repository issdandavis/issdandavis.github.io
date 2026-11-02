# Training telemetry system map

Status: **IMPLEMENTED** for the static website and exporter. The current E71b
campaign is **summary-only** because its trainer did not persist the in-memory
per-step arrays. Missing history is never interpolated.

## Capability

The public monitor compares recorded scalar series, preserves raw points beside
optional browser-only smoothing, zooms and pans by optimizer step, and loads
declared byte snapshots. A byte snapshot exposes per-position cross entropy,
target and predicted byte, top byte candidates, and eight derived bit
confidences.

The page is a read-only publication surface. It does not start, stop, resume, or
modify training.

## Reused nodes

| Node | Path | Status | Role |
|---|---|---|---|
| Historical run ledger | `C:\dev\scbe-finetune\myruns.json` | MEASURED | Exact recorded steps, loss, gradient norm, and learning rate for two adapter runs. |
| Existing dashboard aggregator | `C:\dev\training-dashboard\aggregate_runs.py` | IMPLEMENTED, narrow | Prior real-data aggregation pattern. Its React dashboard still contains mock inventory and generated curves, so it is not the public authority. |
| Clay scalar convention | `home/training/full_system_pretrain/*/metrics.jsonl` | IMPLEMENTED | Append-only, one JSON object per measured step. |
| Clay full-system recovery ledger | `S:\ClayRuns\cloud\clay-full-system-best-recovery-20261029-v1\clay_full_system_run\metrics.jsonl` | MEASURED | 13,400 exact optimizer steps, including loss, gradient, learning-rate, byte, and lane metrics. |
| E71b campaign receipts | `S:\ClayRuns\e71b-paired-root-bypass-replication-20261102-v1` | MEASURED | Campaign status, lineage hashes, and sealed per-seed summaries. |
| Frozen Clay probe | generated from the E71b parent checkpoint over an authored public ASCII sentence | MEASURED, narrow | Demonstrates the real 256-logit to byte/bit telemetry path without copying private corpus text. |
| Public exporter | `scripts/export_training_telemetry.py` | IMPLEMENTED | Sanitizes local artifacts into the versioned static feed. |
| Browser monitor | `training-monitor.html` + `static/site/training-monitor.js` | IMPLEMENTED | Polling, overlays, zoom, pan, hover, raw/smoothed readout, and byte microscope. |

## Data flow

```text
trainer
  -> append-only metrics.jsonl / immutable campaign receipts
  -> publication-safe exporter
  -> static/data/training/index.json
  -> static/data/training/runs/<id>.json
  -> optional static/data/training/details/<id>-step-<step>.json
  -> browser polling (30 seconds)
  -> scalar canvas + selected-step ledger + byte/bit microscope
```

The exporter copies scalar values and declared public probes. It strips local
paths, command lines, checkpoint tensors, optimizer state, credentials, and raw
training documents. Publishing still requires the normal repository review and
deployment path.

## Schemas

### `aethermoore.training-index.v1`

Lists run identity, model, experiment, status, available metrics, update time,
point count, detail steps, claim boundary, and a URL for the run payload.

### `aethermoore.training-run.v1`

Stores exact points as:

```json
{
  "step": 25,
  "metrics": {
    "loss": 1.5802,
    "gradient_norm": 0.6653,
    "learning_rate": 0.0001977
  }
}
```

Raw points are immutable inputs to the graph. Exponential smoothing is computed
in the browser and never replaces the source value.

### `aethermoore.training-byte-detail.v1`

For a 256-class byte distribution `p(c)`, bit-lane probability is:

\[
P(b_k = 1) = \sum_{c=0}^{255} p(c)\,\mathbf{1}[\operatorname{bit}_k(c)=1].
\]

The bit lanes are marginal views of one byte distribution. They are not eight
independent observations and do not add Shannon information to the logits.

## Interface choices

The design follows established experiment-tracking behavior:

- run overlays, hover values, rectangular/continuous zoom, raw values, and
  optional smoothing follow TensorBoard scalar conventions;
- append-only scalar records with explicit global step follow PyTorch's
  `SummaryWriter` model;
- run metadata, step-indexed metrics, and separately loaded artifacts follow
  MLflow's run/metric/artifact split;
- heavy detail is loaded only after selecting a step, matching TensorBoard's
  generic data API guidance to separate list metadata from value payloads and
  downsample along the step axis.

Primary references:

- <https://www.tensorflow.org/tensorboard/scalars_and_keras>
- <https://github.com/tensorflow/tensorboard/blob/master/docs/design/generic_data_apis.md>
- <https://docs.pytorch.org/docs/main/utils/tensorboard.html>
- <https://mlflow.org/docs/latest/ml/tracking/>

## Run the exporter

```powershell
python scripts\export_training_telemetry.py `
  --output-dir static\data\training `
  --legacy-runs C:\dev\scbe-finetune\myruns.json `
  --metrics-run S:\ClayRuns\cloud\clay-full-system-best-recovery-20261029-v1\clay_full_system_run `
  --campaign S:\ClayRuns\e71b-paired-root-bypass-replication-20261102-v1 `
  --probe data\training-probes\clay-parent-public-byte-probe.json
```

Generic Clay runs that already have `metrics.jsonl` can be added with repeated
`--metrics-run <run-directory>` arguments. Add `--watch-seconds 30` to keep an
atomically replaced local or publisher snapshot current while a trainer appends
new rows. On the static public site, the normal reviewed deployment still has to
publish those changed JSON files.

## Verification and remaining limits

- Exporter unit tests verify exact step preservation, scalar flattening, file
  output, and local-path redaction.
- Browser tests cover feed loading, zoom, metric selection, and detail rendering.
- Historical SCBE curves were recorded every five steps, so the monitor reports
  that cadence instead of calling them per-step.
- E71b saved first/last/mean training loss per arm but not its 64 raw points.
  The monitor reports that run as summary-only.
- A falling curve is optimization evidence. Capability and promotion still
  require held-out, retention, evaluator, control, and multi-seed receipts.
