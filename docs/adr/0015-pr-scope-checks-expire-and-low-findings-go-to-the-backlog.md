# 0015. PR-scope checks expire when their feature ships, and Low findings go to the backlog

| Attribute | Value |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-12-01 |
| **Deciders** | Christian |
| **Related** | Retires the PR-scope tests of AC-32, AC-62, AC-67, AC-78, AC-79, AC-84, AC-85, AC-92, AC-99, AC-105, AC-161, AC-171 and AC-197, and the RESET_GUARD DA-61 equivalence test; RESET_GUARD DA-68 (the last re-pin); golden rule 3 of `CLAUDE.md`; `BACKLOG.md` |

Status values: `Proposed`, `Accepted`, `Superseded by NNNN`, `Deprecated`.

## Context

Several shipped features added tests whose job was to prove the scope of their own pull request:
"nothing else changed" (a SHA-256 over every file under `src/`, `resources/`, `notebooks/` and
`databricks.yml`, compared with a release tag), "the shipped tests are kept with at least their
`assert` count", byte-identical pins on a test file, and tests that only run
`scripts/check_specs.py`, which `tests/test_check_specs.py` and the pre-commit gate already run.

After the feature ships these tests keep running, but they check history, not behaviour. As of
v0.8.1 they had the following effects:

- `test_ac105_production_files_equal_v040_except_the_version` and
  `test_ac161_production_files_and_reset_guards_equal_v060` fail on any change to any production
  file. RESET_GUARD had to re-pin three of them (DA-68), and every later feature would have to do
  the same.
- INGESTION_GUARD AC-92 froze `tests/test_pipeline_guard.py` byte for byte, so TEST_SPEEDUP could
  not fix a 70 s network wait in that file and had to work around it in `conftest.py`.
- AC-92 also allowed only additions to `pipeline_guard.py`, which is why RESET_GUARD copied
  `_read_job` into `_read_named_job` and proved the copies equal with a test (DA-61) instead of
  calling one function.
- `check_specs.py` ran in five more tests on top of `tests/test_check_specs.py` and the
  pre-commit gate.

Separately, every Low finding so far has been carried as an open `I-NN` row in an archived
document. Some of them opened a CHANGE track or a full cycle of their own. As of 2026-12-01, 10
open Low findings and about 55 follow-up rows are spread over the archive, none of them blocking a
deliverable.

## Decision drivers

- Tests should fail on wrong behaviour, not on a legitimate later change.
- The scope of a pull request is already visible in its diff, its review and the git history.
- A Low finding should cost one line to record and nothing until it matters.
- Severity should follow impact, not how carefully a finding was written down.

## Options considered

| Option | Pros | Cons |
|---|---|---|
| **PR-scope checks expire when their feature ships; Low findings become one line in `BACKLOG.md`** | Later features change production code without re-pinning; the suite tests behaviour; small findings cost nothing until they block something or work touches their area | The scope proof of an old PR now lives only in its diff and archived evidence; a Low finding can stay in the backlog for a long time |
| Keep the pins and re-pin them in each feature (status quo, DA-68) | Each release is compared with every earlier one | Every feature pays for edits to tests unrelated to its goal; frozen files block fixes (TEST_SPEEDUP, DA-61) |
| Keep the pins but run them only when a release tag is present | No failure in a clone without tags | Still fails on legitimate changes wherever tags exist, so the cost stays |
| Keep findings as open rows in archived documents | One place per feature | Findings are scattered, warnings grow, and small findings start tracks of their own |

## Decision

We will treat a PR-scope check as expiring when its feature ships. A PR-scope check is any test or
assertion that compares files with a release tag or a stored hash ("nothing else changed",
byte-identical or SHA-256 freezes), counts the `assert`s of shipped tests ("kept with asserts"), or
only re-runs the spec gate. A new PR-scope check must say in its docstring that it expires when its
feature ships, and the ship step removes it and notes the removal in the archived evidence row.
Golden outputs, which fix what the code returns for fixed inputs, are behaviour tests and do not
expire.

We will record a Low finding as one line in `BACKLOG.md`, with no spec of its own. It never opens a
feature or a CHANGE track on its own. It is picked up only when it blocks a deliverable or when work
already in progress touches its area. A finding is Medium or above only if it names a concrete
impact: wrong data, data loss or a failing job. Otherwise it is Low.

This decision was applied in one pull request together with the retirement it describes, at the
user's request, instead of an ADR followed by a CHANGE track. That pull request also changed one
production file (`pipeline_guard.py`, the `_read_job` duplicate below), which golden rule 1 would
normally route through a DESIGN.

Applied on 2026-12-01:

- Removed: `test_ac105_production_files_equal_v040_except_the_version`,
  `test_ac105_shipped_ac97_asserts_and_mechanics_are_kept`,
  `test_ac161_production_files_and_reset_guards_equal_v060`,
  `test_ac161_snapshot_test_and_its_helpers_are_kept`, `test_ac161_specs_are_clean`,
  `test_ac171_v070_unit_tests_are_kept_with_their_asserts`,
  `test_ac171_rule_constants_and_reset_script_equal_v070`,
  `test_ac197_shipped_guard_and_reset_tests_are_kept_with_their_asserts`,
  `test_ac197_bundle_files_equal_v073`, `test_ac92_shipped_guard_tests_are_byte_identical_to_v030`,
  `test_ac92_guard_module_changes_are_additions_only`, `test_ac85_v010_fixture_is_the_shipped_file`,
  `test_ac85_ingestion_job_differs_from_v010_only_by_the_listed_changes`,
  `test_ac32_check_specs_reports_no_errors` and `test_ac67_check_specs_reports_no_errors`.
- Trimmed: the AC-78 test keeps only the retry check of `refresh_silver_gold`
  (`test_ac78_refresh_silver_gold_retry_is_kept`); the AC-62 and AC-84 tests lose their hash and
  tag pins and keep the one-pipeline check (`test_ac62_bundle_has_exactly_one_pipeline`,
  `test_ac84_bundle_has_exactly_one_pipeline`); the AC-79 and AC-99 ADR tests no longer run the
  spec gate.
- `pipeline_guard.check` calls `_read_named_job(..., INGESTION_JOB, ...)`, `_read_job` is removed,
  and so is the RESET_GUARD DA-61 test `test_ac197_job_reader_matches_the_shipped_reader`. The
  golden-output tests `test_ac92_peak_mode_signatures_and_output_are_unchanged` and
  `test_ac197_shipped_modes_equal_v073_byte_for_byte` stay and pass unchanged.

## Consequences

- **Positive:**
  - A feature can change any production or test file without editing the tests of earlier features.
  - One job reader in `pipeline_guard`, not two identical copies.
  - The default suite goes from 923 to 889 tests (15 pin tests and the 19 cases of the DA-61
    test) and runs the spec gate in five fewer places.
  - Small findings stop starting tracks of their own; the backlog is one file.
- **Negative:**
  - Golden rule 3 ("every AC has a test") holds for behaviour ACs only. AC-85, AC-105, AC-161 and
    AC-171 have no test left; their archived evidence rows record the removal.
  - The proof that an old pull request changed nothing else is now only its diff and its archived
    evidence.
  - A Low finding with no owner can stay in `BACKLOG.md` indefinitely.
- **What would make us revisit this:**
  - A regression that a removed pin would have caught: add a behaviour test for it, not a pin.
  - A Low finding that turns out to cause wrong data, data loss or a failing job: raise it to
    Medium and handle it through the normal workflow.
