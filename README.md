# Smart Meter Peak Prediction

Household-level consumption peak prediction on a Databricks lakehouse, with streaming ingestion and governed ML features

## Problem

Predicting when a household reaches its consumption peak needs clean, complete, point-in-time
correct half-hourly readings. Raw smart meter data arrives from two sources (historical files and a
stream), with malformed timestamps, non-numeric values, gaps, daylight saving artefacts and
duplicates. Without a governed ingestion layer, every model would have to rediscover and re-fix
these problems, and no result could be reproduced.

The first feature, **METER_INGESTION**, provides that layer for a 60-household sample of the London
smart meter data set: Bronze, Silver and Gold tables with data contracts, quality rules with a
quarantine, and per-household data quality facts. The follow-up feature, PEAK_MODEL, reads these
tables to build features and train models.

## Architecture

**The ingestion spine.** Recent readings are a Kafka stream; earlier ones arrive
as files through Auto Loader, and both land in Bronze. The cutoff is marked
because it is the only rule that decides which path owns a reading: a row on the
wrong side of `2013-12-01T00:00:00Z` aborts the update instead of being
quarantined.

```mermaid
graph LR
    S[(sample<br/>60 households · seed 42)] --> P[replay producer<br/>Docker]
    P --> K[Aiven Kafka<br/>meter-readings]
    K --> SS[Structured Streaming<br/>availableNow]
    SS --> B[(bronze<br/>raw append-only payloads)]
    C([cutoff<br/>2013-12-01 UTC]):::contract -.QR-06 · fail rule.- B
    classDef contract fill:#fdf0d5,stroke:#c8922e,color:#4a3610;
```

**The layers.** Bronze keeps the raw payload and its source, silver checks and
deduplicates it, gold aggregates. Which rows survive is not in the pipeline
code — it is a row in `rules.py`, wired as an expectation.

```mermaid
graph LR
    B[(bronze<br/>raw payload + source)] --> SI[(silver<br/>readings · quarantine)]
    SI --> G[(gold<br/>daily · monthly facts)]
    R[(rules.py)] -.drop · warn · fail rules.- SI
```

**What wakes it.** One daily job, and the Kafka task is the only one that leaves
the workspace. It is marked because an Aiven outage stops there: the task fails
within seconds, Bronze and its checkpoint stay as they were, and silver and gold
wait for the next run.

```mermaid
graph LR
    J([daily job<br/>06:00 UTC]) --> IK([ingest_kafka]):::gate
    IK -.Aiven off · nothing written.- Z([bronze unchanged])
    IK --> CK([check_silver_gold_idle<br/>read-only])
    CK --> RF[refresh_silver_gold<br/>Lakeflow pipeline]
    RF --> G[(silver · gold<br/>recomputed from bronze)]
    classDef gate fill:#fdf0d5,stroke:#c8922e,color:#4a3610;
```

<details>
<summary>Same diagram as plain text</summary>

```
┌───────────────────────┐                        ┌───────────────────────┐
│  Historical files     │                        │  Replay producer      │
│  17 monthly CSVs +    │                        │  (Docker)             │
│  households           │                        │  keyed by household   │
└───────────┬───────────┘                        └───────────┬───────────┘
            │ databricks fs cp                               │
┌───────────▼───────────┐                        ┌───────────▼───────────┐
│  Unity Catalog Volume │                        │  Aiven Kafka          │
│  landing              │                        │  meter-readings       │
└───────────┬───────────┘                        │  2 partitions, SCRAM  │
            │                                    └───────────┬───────────┘
┌───────────▼───────────┐                        ┌───────────▼───────────┐
│  Auto Loader          │                        │  Structured Streaming │
│  availableNow         │                        │  availableNow         │
└───────────┬───────────┘                        └───────────┬───────────┘
            │     files before the cutoff · Kafka after (QR-06)
            └──────────────────────────┬─────────────────────┘
                                       │
┌──────────────────────────────────────▼────────────────────────────────────┐
│  Databricks · Unity Catalog (smart_meter_dev)                             │
│                                                                           │
│   BRONZE ───────────────► SILVER ──────────────────► GOLD                 │
│   3 append-only tables    meter_readings             daily consumption    │
│   raw payload + source    households                 monthly quality      │
│   (the replay source)     quarantine (failed rules)  quality summary view │
│                                                                           │
│   rules.py ── every rule, wired as an expectation ──┘                     │
└───────────────────────────────────────────────────────────────────────────┘
                                       ▲
                                       │ one daily job, serverless
                              ┌────────┴─────────────────────────────────┐
                              │  setup_catalog → ingest_files            │
                              │                → ingest_kafka (Aiven)    │
                              │  → check_silver_gold_idle (read-only)    │
                              │  → refresh_silver_gold (Lakeflow)        │
                              └──────────────────────────────────────────┘
```

</details>

- **Gold facts, no labels.** Daily consumption per household and a dense household-by-month quality
  table with coverage, zero readings and gaps. Thresholds and labels belong to PEAK_MODEL.
- **Contracts.** Every published table and the Kafka topic has a contract in `docs/contracts/`.
- **Idempotent and UTC.** Re-running with the same input gives the same output; all times are UTC,
  and event time (`reading_ts`) is kept apart from processing time (`_ingested_at`).
- **Deployment.** A Databricks Asset Bundle (`databricks.yml`, `resources/`) deploys the job and the
  pipeline to a `dev` target on Databricks Free Edition.

**The peak model (PEAK_MODEL).** A daily path on top of the Gold tables predicts, for each eligible
household, whether the next day's consumption will exceed 1.3 times its same-weekday baseline. It
adds two jobs to the same bundle and no pipeline.

```text
 Gold (read-only) ─┐
 weather CSV ──► Bronze ─► Silver weather ─┴─► ml.household_features_daily (UC feature table)
                                              ml.household_labels_daily (label, eligibility)
                                                       │
 job smart_meter_peak_model (daily 08:00 UTC)          ▼
   check pipeline idle → refresh pipeline → weather → features, labels → score_predictions ─► gold.consumption_spike_predictions
 job smart_meter_peak_model_training (on demand) ─► MLflow run ─► UC model `champion` alias + threshold tag
```

- **Dense, rebuildable tables.** Features and labels are recomputed in full on every run and written
  with a change-only MERGE, so a rerun changes 0 rows and a rebuild reproduces the same content.
- **Point-in-time training.** Splits are temporal (train, validation, test by date); the training set
  joins the label of day T to the feature row of day T - 1 and is kept as a run artifact with the
  table versions it came from.
- **Governed model.** One deterministic gradient boosting model per training run, registered in Unity
  Catalog and promoted with the `champion` alias; the decision threshold is a model version tag.
- **Coexistence with ingestion.** Both jobs refresh the same pipeline, which allows one update at a
  time. The peak job starts with a read-only pre-check, `check_pipeline_idle`, that fails at once,
  naming the blocking run or update, when the ingestion job or a pipeline update is active, and
  fails closed when it cannot read the state ([ADR 0012](docs/adr/0012-read-only-pipeline-pre-check-in-the-daily-peak-job.md);
  see the runbook). The ingestion job checks the pipeline too, with `check_silver_gold_idle` before
  its own `refresh_silver_gold` ([ADR 0013](docs/adr/0013-pipeline-only-pre-check-in-the-ingestion-job.md)),
  so a visible overlap no longer reaches the pipeline from either job.

Operations: [`docs/runbooks/peak_model.md`](docs/runbooks/peak_model.md). Contracts: the five
`bronze_files_weather_hourly`, `silver_weather_hourly`, `ml_household_features_daily`,
`ml_household_labels_daily` and `gold_consumption_spike_predictions` files in
[`docs/contracts/`](docs/contracts). Decisions: ADRs
[0007](docs/adr/0007-peak-model-runtime-and-data-assumptions.md),
[0008](docs/adr/0008-peak-model-jobs-and-pipeline-dependency.md),
[0009](docs/adr/0009-decision-threshold-as-model-version-tag.md),
[0010](docs/adr/0010-consumption-spike-label-definition.md),
[0011](docs/adr/0011-dense-ml-tables-and-run-artifact-training-sets.md) and
[0012](docs/adr/0012-read-only-pipeline-pre-check-in-the-daily-peak-job.md) and
[0013](docs/adr/0013-pipeline-only-pre-check-in-the-ingestion-job.md).

Specifications: active features in [`.claude/sdd/features/`](.claude/sdd/features); shipped
features (brainstorm, define, design, build report and the ship record) in
[`.claude/sdd/archive/`](.claude/sdd/archive), for example
[`METER_INGESTION`](.claude/sdd/archive/METER_INGESTION) and
[`PEAK_MODEL`](.claude/sdd/archive/PEAK_MODEL). Decisions:
[`docs/adr/`](docs/adr/README.md).

## Getting started

Local development (unit tests run on local Spark and need Java 17). Commands name the tools in
`.venv/bin/`, so they work without activating the environment and on a system with no bare
`python`:

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pre-commit install
cp .env.example .env   # fill in locally; never commit
.venv/bin/pytest
```

While editing documents or scripts, skip the tests that start local Spark (`spark` marker, added
by `tests/conftest.py`); a `-m` on the command line replaces the default one, so repeat its
exclusions. CI and the default run keep every Spark test:

```bash
.venv/bin/pytest -m "not spark and not integration and not local_data"
```

Generate the sample (needs the Kaggle raw files in `data/raw`, which git ignores):

```bash
.venv/bin/pip install -e ".[sample]"
.venv/bin/python scripts/prepare_sample.py build --out data/sample/seed42
```

Deploy, load and verify on Databricks: follow the
[runbook](docs/runbooks/meter_ingestion.md). In short:

```bash
databricks bundle validate -t dev -p dev
databricks bundle deploy -t dev -p dev      # first time: deploy, run setup_catalog, deploy again
databricks bundle run -t dev -p dev smart_meter_ingestion
```

The integration tests target the deployed environment, carry the `integration` marker and are
excluded from the default run and from CI. Some are before/after pairs that need a real operation
in between, so run them per step as listed in the runbook ("Evidence order"):

```bash
.venv/bin/pip install -e ".[dev,integration]"
.venv/bin/pytest -m integration tests/integration/<file>::<test>
```

## Repository layout

| Path | Content |
|---|---|
| `src/smart_meter_peak_prediction/` | Library: sampling, producer, settings, rule catalog, Bronze, Silver, Gold, metrics, weather, features, labels, training, scoring, pipeline pre-check (tested) |
| `pipelines/` | Lakeflow pipeline sources (Python wiring, SQL summary view) |
| `notebooks/` | Job notebooks: catalog setup, file and Kafka ingestion, weather, features, labels, training, scoring |
| `resources/`, `databricks.yml` | Asset Bundle: job, pipeline, variables, targets |
| `docker/producer/` | Replay producer image |
| `config/` | Sample plan, pinned household selection and reference manifest |
| `tests/` | Unit tests, `tests/local_data` (needs raw data), `tests/integration` (needs a deployed workspace) |
| `docs/contracts/` | Data contracts of the tables and the Kafka topic |
| `docs/runbooks/` | Operations runbooks: meter ingestion, peak model |
| `scripts/` | Spec checks, data profiling, sampling, guarded reset of the peak model tables |
| `.claude/sdd/` | Feature specifications (brainstorm, define, design, build) |
| `docs/adr/` | Architecture decision records |
| `docs/profiling/` | Data profiles of the sources |
| `spikes/` | Feasibility checks; not part of the product |

## Design decisions

See [`docs/adr/`](docs/adr/README.md).

## Known limitations & roadmap

- Silver and Gold are recomputed in full on every update. This is fine at about 1.7 M rows; the
  revisit trigger (an update over 15 minutes, or Bronze over 50 M rows) is recorded in ADR 0005.
- The Kafka service is a free tier that powers off when idle, and the pipeline refresh waits for the
  Kafka task. An Aiven outage therefore stalls the refresh of Silver and Gold until the next
  successful run (see the runbook).
- Free Edition limits apply: one active pipeline per type, five concurrent tasks, a daily compute
  quota.
- Only the `dev` target is deployed; `prod` is documented.
- The peak job and the ingestion job share one pipeline. The peak job's pre-check refuses to start
  while the ingestion job or a pipeline update is active, and the schedules are offset (06:00 and
  08:00 UTC); a race between the check and the pipeline task can still end the pipeline task
  refused, and the next daily run is the retry.
- Roadmap: monitoring of data quality trends and model drift.

## License

Released under the MIT License. See [LICENSE](LICENSE).
