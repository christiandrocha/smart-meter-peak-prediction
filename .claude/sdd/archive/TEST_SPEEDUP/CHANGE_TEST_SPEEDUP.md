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
| **Status** | Complete |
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
| E1 | No production file: nothing under `src/`, `resources/`, `notebooks/`, `pipelines/`, nor `databricks.yml` (`git diff --name-only origin/main...HEAD`) | Yes | `git diff --name-status origin/main...HEAD` on a4f4aa0: `M` `CLAUDE.md`, `README.md`, `pyproject.toml`, `tests/conftest.py`; `A` this document, `tests/support/spark_marker.py`, `tests/test_spark_marker.py`. Nothing under `src/`, `resources/`, `notebooks/`, `pipelines/`, no `databricks.yml` |
| E2 | No contract change: nothing under `docs/contracts/` (same output) | Yes | Same output: nothing under `docs/contracts/` |
| E3 | No new ADR: no added `docs/adr/NNNN-*.md` (`git diff --name-status origin/main...HEAD`) | Yes | Same output: `A` only for this document and the two new test files; no `docs/adr/` file |
| E4 | No change to an archived DEFINE or DESIGN, which is `/iterate`; annotating archived BUILD_REPORT or SHIPPED rows is allowed (same output) | Yes | Same output: nothing under `.claude/sdd/archive/` |
| E5 | No change to the gates: neither `scripts/check_specs.py` nor a template that the script or the tests read (same output) | Yes | Same output: neither `scripts/check_specs.py` nor any file under `.claude/sdd/templates/` |
| E6 | No change under `tests/integration/` (same output) | Yes | Same output: nothing under `tests/integration/` |
| E7 | No change to the runtime `dependencies` of `pyproject.toml`; the `dev` extra may change (`git diff origin/main...HEAD -- pyproject.toml`) | Yes | `git diff origin/main...HEAD -- pyproject.toml`: one added line in `[tool.pytest.ini_options]` `markers` (the `spark` marker); `dependencies` and `addopts` unchanged |
| E8 | Agent rules (`docs/conventions/git.md` and the rules for agents in `CLAUDE.md`) change only under a gate. Hardening is `Yes`; relaxing is `Relaxing` and needs a Rule Changes section. In doubt, it is relaxing (`git diff origin/main...HEAD -- docs/conventions/git.md CLAUDE.md`) | Yes | `git diff origin/main...HEAD -- docs/conventions/git.md`: empty. `git diff -U0 origin/main...HEAD -- CLAUDE.md`: one added line in the Commands block (the fast command); no agent rule changed |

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

Evidence commit: a4f4aa0

Process rule D-91 (not checked by the script): the evidence commit is the last commit of the PR
that touches files other than this document. The final commit touches only this document (status
`Complete` and the move to `archive/TEST_SPEEDUP/`). `python scripts/check_specs.py` runs again on
the final head and its output goes in the PR description.

| AC | Result | Evidence |
|---|---|---|
| AC-210 | Pass | `.venv/bin/pytest -q tests/test_spark_marker.py`: `2 passed in 0.93s`. Full run `pytest -q -rs --durations=0` on a4f4aa0 (2026-12-01): `test_ac73_client_limits_are_accepted_by_the_sdk_config` is not among the listed durations, only in `(2519 durations < 0.005s hidden ...)`, so under 0.005 s (69.98 s before). `git diff --stat origin/main...HEAD -- tests/test_pipeline_guard.py`: empty; INGESTION_GUARD AC-92 passes in the same run |
| AC-211 | Pass | Same `tests/test_spark_marker.py` run: `test_ac211_hook_marks_tests_that_use_the_spark_fixture` passed; `pyproject.toml` registers `spark: uses the local Spark session (added by tests/conftest.py); runs by default and in CI` |
| AC-212 | Pass | `pytest --collect-only -q`: default `923/1015 tests collected (92 deselected)`; `-m "spark and not integration and not local_data"`: `130/1015`; `-m "not spark and not integration and not local_data"`: `793/1015`. Node ids compared with `sort`/`comm`: overlap 0, union equals the default selection. A collection plugin comparing `"spark" in item.fixturenames` with the `spark` marker: `MARKCHECK items=923 spark_marked=130 mismatches=0` |
| AC-213 | Pass | Full `pytest -q -rs --durations=0`: `921 passed, 1 skipped, 92 deselected, 1 xfailed, 9 warnings in 397.22s` (the 919 earlier tests plus the 2 new ones); skip: `tests/test_check_specs.py:647: no document of features/ or reports/ is in its phase's final status`. An earlier full run the same day on the same commit (`--durations=30`): same counts in 316.80 s (I-02). Fast command with `--durations=5`: `791 passed, 1 skipped, 222 deselected, 1 xfailed, 6 warnings in 31.16s`, no Spark test selected (slowest: `test_ac160_every_ac66_selector_selects_exactly_one_test` 11.97 s). `ruff check . && ruff format --check .`: `All checks passed!`, `137 files already formatted`. `check_specs.py`: `80 document(s) checked, 0 error(s), 10 warning(s)`. `tests/test_pipeline_guard.py` diff: empty |

---

## Issues & Follow-ups

| ID | Issue | Severity | Follow-up |
|---|---|---|---|
| I-01 | The patch uses a private SDK method (`Config._resolve_host_metadata`). An SDK upgrade that renames it makes every unit test fail at setup with `AttributeError`, which is the intended loud failure; `tests/support/spark_marker.py` then needs the new name | Low | Accepted: `raising=True` makes the break visible; no action planned |
| I-02 | Full-run wall time is not a stable measure on the development machine (4 cores): two full runs on a4f4aa0 the same day took 316.80 s and 397.22 s, the Spark tests alone varying up to about 2x (`test_ac12_wired_pipeline_matches_harness_and_totals_come_from_published_table` 11.25 s and 21.99 s). The 70 s saved by AC-210 is real per test but can be hidden by this noise in a single total; the earlier 369.15 s run (2026-11-13) was such a case | Low | Accepted: compare per-test durations, not totals; no action planned |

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
