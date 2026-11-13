# CHANGE: Offline SDK config test and a spark marker

> One document for a small tooling or process change that meets every eligibility criterion.
> It replaces DEFINE, DESIGN, BUILD_REPORT and SHIPPED. If any criterion fails, use the full
> cycle (`/define`, `/design`, `/build`, `/ship`).

## Metadata

| Attribute | Value |
|---|---|
| **Feature** | TEST_SPEEDUP |
| **Date** | 2026-11-13 |
| **Author** | christiandrocha (with Claude Code) |
| **Branch** | `change/test-speedup` |
| **Status** | Ready for Build |
| **Source** | User request 2026-11-13 ("simplify the testing"): options #1 (offline SDK test) and #2 (spark marker) of the timing review |

Allowed status values: `Draft`, `Ready for Build`, `Complete`.

---

## Problem Statement

Measured on 2026-11-13 on `change/venv-commands-closure` (same tests as `main` 94ac012):
`pytest -q --durations=40` ran `919 passed, 1 skipped, 92 deselected, 1 xfailed` in 367.48 s.

1. `tests/test_pipeline_guard.py::test_ac73_client_limits_are_accepted_by_the_sdk_config` took
   69.98 s, 19 % of the run. With `databricks-sdk` 0.153.0, `Config(host=...)` calls
   `_resolve_host_metadata`, which fetches `https://example.invalid/.well-known/databricks-config`
   and retries for `retry_timeout_seconds` (60 s) before it logs "Failed to automatically resolve
   config from host metadata" and falls back to the explicit values. The unit test needs the
   network and waits a minute on every run, in CI too.
2. 130 of the 922 default tests use the `spark` fixture and start local Spark; they hold most of the
   remaining time (the next slowest tests take 5 to 16 s each, Spark start-up about 10 s). There is
   no way to run only the tests that do not need Spark while editing documents or scripts.

---

## Eligibility

Every criterion must hold for the files the PR changes. Result: `Yes` (E8 may also be
`Relaxing`). The evidence cell is never empty: paste or cite the command output.

| ID | Criterion | Result | Evidence |
|---|---|---|---|
| E1 | No production file: nothing under `src/`, `resources/`, `notebooks/`, `pipelines/`, nor `databricks.yml` (`git diff --name-only origin/main...HEAD`) | Yes | Predicted, filled from `git diff --name-status` at build |
| E2 | No contract change: nothing under `docs/contracts/` (same output) | Yes | Predicted, filled at build |
| E3 | No new ADR: no added `docs/adr/NNNN-*.md` (`git diff --name-status origin/main...HEAD`) | Yes | Predicted, filled at build |
| E4 | No change to an archived DEFINE or DESIGN, which is `/iterate`; annotating archived BUILD_REPORT or SHIPPED rows is allowed (same output) | Yes | Predicted, filled at build |
| E5 | No change to the gates: neither `scripts/check_specs.py` nor a template that the script or the tests read (same output) | Yes | Predicted, filled at build |
| E6 | No change under `tests/integration/` (same output) | Yes | Predicted, filled at build |
| E7 | No change to the runtime `dependencies` of `pyproject.toml`; the `dev` extra may change (`git diff origin/main...HEAD -- pyproject.toml`) | Yes | Predicted, filled at build |
| E8 | Agent rules (`docs/conventions/git.md` and the rules for agents in `CLAUDE.md`) change only under a gate. Hardening is `Yes`; relaxing is `Relaxing` and needs a Rule Changes section. In doubt, it is relaxing (`git diff origin/main...HEAD -- docs/conventions/git.md CLAUDE.md`) | Yes | Predicted, filled at build |

---

## Scope

**In scope:**
- An autouse fixture in `tests/conftest.py` replaces the SDK's host-metadata probe
  (`Config._resolve_host_metadata`) with a no-op through `monkeypatch.setattr(..., raising=True)`
  for every test without the `integration` marker, so a renamed hook fails loudly instead of
  silently reaching the network again. Integration tests keep the SDK's own behaviour.
  `tests/test_pipeline_guard.py` is not edited: INGESTION_GUARD AC-92
  (`test_ac92_shipped_guard_tests_are_byte_identical_to_v030`) pins it byte for byte to v0.3.0.
- The helpers live in `tests/support/spark_marker.py`, so the unit test imports them without
  importing a `conftest` module (`tests/integration/` has its own).
- A `spark` marker, registered in `[tool.pytest.ini_options]` of `pyproject.toml`, added by a
  `pytest_collection_modifyitems` hook in `tests/conftest.py` to every test whose fixture closure
  holds the `spark` fixture. No test file is edited for it, and new Spark tests are marked on
  their own.
- The default run and CI are unchanged: `addopts` keeps `-m 'not integration and not local_data'`
  and every `spark` test still runs by default.
- The fast command in `CLAUDE.md` (Commands block) and `README.md`:
  `.venv/bin/pytest -m "not spark and not integration and not local_data"`. A `-m` on the command
  line replaces the one in `addopts`, so the command repeats both exclusions.
- Unit tests for the hook and the patch (AC-210 to AC-212).

**Out of scope:**
- Parallel runs (`pytest-xdist`): each worker would start its own Spark JVM with a 2 GB driver on
  a machine with 7 GB of memory.
- The documentation-pinning tests and their subprocess collections (about 25 s): a separate
  design decision (golden rule 3, several shipped specs).
- A `--no-spark` option or any change to `addopts`.

---

## Acceptance Criteria

| ID | Given | When | Then |
|---|---|---|---|
| AC-210 | A unit test (no `integration` marker) and the autouse fixture of `tests/conftest.py` | The test builds `Config(host="https://example.invalid", ...)`, and the unchanged `test_ac73_client_limits_are_accepted_by_the_sdk_config` runs in the full suite | The probe is the no-op and `Config()` returns at once; the AC-73 test passes in under 5 s (69.98 s before) with its file byte-identical to v0.3.0 (INGESTION_GUARD AC-92 passes); the patch names `Config._resolve_host_metadata` with `raising=True` |
| AC-211 | The collection hook in `tests/conftest.py` and fake items, one whose fixture names hold `spark` and one without | The hook runs | The first gets the `spark` marker, the second none; the marker is registered in `pyproject.toml` with a description |
| AC-212 | The repository | `pytest --collect-only -q -m "spark and not integration and not local_data"` and the same with `not spark` | The two selections are disjoint and together equal the default selection; every selected `spark` test uses the `spark` fixture and no `not spark` test does |
| AC-213 | The changed files | The full `pytest`, the fast command, `ruff check . && ruff format --check .`, `.venv/bin/python scripts/check_specs.py` and `git diff --stat origin/main...HEAD -- tests/test_pipeline_guard.py` | 0 failures and 0 errors; the full run keeps the 919 passed tests plus the new ones; the fast command runs no Spark test and its time is recorded; `tests/test_pipeline_guard.py` is unchanged (empty diff) |

---

## Test Strategy

| AC | Test type | Test location | How it proves the criterion |
|---|---|---|---|
| AC-210 | Unit + Command | `tests/test_spark_marker.py::test_ac210_unit_tests_do_not_reach_the_sdk_host_probe`; the AC-73 duration from the full run with `--durations=0` | The probe is the no-op and `Config()` builds; the AC-73 duration line is pasted in Evidence |
| AC-211 | Unit | `tests/test_spark_marker.py::test_ac211_hook_marks_tests_that_use_the_spark_fixture` | Calls the hook with two fake items and reads their markers; reads `pyproject.toml` with `tomllib` |
| AC-212 | Command | `pytest --collect-only -q` with the three selections, compared by a short script in Evidence | Counts and set relations pasted in Evidence; no subprocess test is added (the suite already spends about 25 s on them) |
| AC-213 | Command | `pytest -q -rs`; the fast command with `--durations=5`; `ruff`; `check_specs.py`; `git diff -U0` | Summaries pasted in Evidence |

---

## File Manifest

| # | File | Action | Purpose |
|---|---|---|---|
| 1 | `tests/support/spark_marker.py` | Create | `mark_spark_tests` and `disable_sdk_host_probe` |
| 2 | `tests/conftest.py` | Modify | Collection hook that adds the `spark` marker; unit-only autouse fixture that disables the SDK probe |
| 3 | `pyproject.toml` | Modify | Register the `spark` marker (pytest settings only, not `dependencies`) |
| 4 | `tests/test_spark_marker.py` | Create | AC-210, AC-211 |
| 5 | `CLAUDE.md` | Modify | One line in the Commands block: the fast command |
| 6 | `README.md` | Modify | The fast command under "Getting started" |
| 7 | `.claude/sdd/features/CHANGE_TEST_SPEEDUP.md` | Create | This document; moved to `archive/TEST_SPEEDUP/` when `Complete` |

---

## Evidence

Evidence commit: pending

Process rule D-91 (not checked by the script): the evidence commit is the last commit of the PR
that touches files other than this document. The final commit touches only this document (status
`Complete` and the move to `archive/TEST_SPEEDUP/`). `python scripts/check_specs.py` runs again on
the final head and its output goes in the PR description.

| AC | Result | Evidence |
|---|---|---|
| AC-210 | Not run | Filled at build |
| AC-211 | Not run | Filled at build |
| AC-212 | Not run | Filled at build |
| AC-213 | Not run | Filled at build |

---

## Issues & Follow-ups

| ID | Issue | Severity | Follow-up |
|---|---|---|---|
| I-01 | The patch uses a private SDK method (`Config._resolve_host_metadata`). An SDK upgrade that renames it makes every unit test fail at setup with `AttributeError`, which is the intended loud failure; `tests/support/spark_marker.py` then needs the new name | Low | Accepted: `raising=True` makes the break visible; no action planned |

---

## Self-Review

- **Weak points:** the marker follows the `spark` fixture only; a test that built its own Spark
  session would not be marked (none does today: every Spark use goes through the fixture).
- **Risks:** the fast command is long because a command-line `-m` replaces `addopts`; a person
  who types only `-m "not spark"` also selects the integration tests, which then fail on missing
  credentials rather than doing harm.
- **What I would do differently:** pin network-free behaviour for every SDK test from the start
  (for example a socket guard in the unit-test conftest).
- **Next improvement:** decide on the documentation-pinning tests (about 25 s and frequent edits).
