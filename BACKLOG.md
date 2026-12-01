# Backlog

Low findings, one line each, with no spec of their own (ADR 0015). A finding is picked up only
when it blocks a deliverable or when work already in progress touches its area. A finding that
names wrong data, data loss or a failing job is Medium or above and does not belong here.

Line format: `- SPEC I-NN (Low): what is wrong, and where. Source: <document or PR>`

## Open

- AC66_ZERO_NEW_RUNS I-08 (Low): `raise ... from error` in the AC-66 leg reader keeps the reader exception, so pytest prints its text although the message omits it (G-57, DA-52); `from None` would hide it. Source: `.claude/sdd/archive/AC66_ZERO_NEW_RUNS/BUILD_REPORT_AC66_ZERO_NEW_RUNS.md`
- ALIGN_CONFIRMATION_RULES I-01 (Low): the R1 conditions of `docs/conventions/git.md` (branch of the current task, ruleset read before each use) are a process rule that nothing checks. Source: `.claude/sdd/archive/ALIGN_CONFIRMATION_RULES/CHANGE_ALIGN_CONFIRMATION_RULES.md`
- ALIGN_CONFIRMATION_RULES I-02 (Low): the R1 rule names ruleset id 26640008; a recreated ruleset gets a new id and the exception stops applying until the rule is updated (fails safe: ask). Source: `.claude/sdd/archive/ALIGN_CONFIRMATION_RULES/CHANGE_ALIGN_CONFIRMATION_RULES.md`
- FOLLOW_UP_TEMPLATE I-01 (Low): follow-up files in `.claude/sdd/follow-ups/` are not checked by any gate (missing section, `Open` left after the work). Source: `.claude/sdd/archive/FOLLOW_UP_TEMPLATE/CHANGE_FOLLOW_UP_TEMPLATE.md`
- FOLLOW_UP_TEMPLATE I-02 (Low): a source row and its follow-up file can disagree (`Closed` vs `Open`); only the template asks for both updates in the same PR. Source: `.claude/sdd/archive/FOLLOW_UP_TEMPLATE/CHANGE_FOLLOW_UP_TEMPLATE.md`
- INGESTION_GUARD I-11 (Low): live helpers in `tests/integration/test_ingestion_guard_live.py` without unit tests: `_yaml_tasks`, `_seconds`, `_result`, `_one`, `_ms`, `_updates_between`, `_assert_peak_job_idle`, `_wait_pipeline_idle`, `_seconds_of`; add fake-SDK tests in `tests/test_ingestion_guard_live_helpers.py` at the next change of the live file. Source: `.claude/sdd/archive/INGESTION_GUARD/BUILD_REPORT_INGESTION_GUARD.md`
- INGESTION_GUARD I-12 (Low): bug: `_capture_found_run` keeps the oldest run listed from 30 s before `start_update`, so a run that ended before the update can be taken as the refused run; affects only the AC-97 evidence file on a failure path, not the verdict. Pinned by `test_capture_found_run_takes_a_run_that_ended_before_the_update_was_requested`; the strict xfail `test_capture_found_run_skips_a_run_that_ended_before_the_update_was_requested` states the fix. Source: `.claude/sdd/archive/INGESTION_GUARD/BUILD_REPORT_INGESTION_GUARD.md`
- TEMPLATE_PORT I-01 (Low): the template's `tests/test_check_specs.py` keeps this project's AC numbers (AC-107 to AC-131) in test names and comments. Source: `.claude/sdd/archive/TEMPLATE_PORT/CHANGE_TEMPLATE_PORT.md`
- TEMPLATE_PORT I-02 (Low): nothing keeps the project template in step with process changes made here; it drifts until someone ports them. Source: `.claude/sdd/archive/TEMPLATE_PORT/CHANGE_TEMPLATE_PORT.md`
- VENV_COMMANDS I-01 (Low): bare `python`/`pip` commands remain in `scripts/check_specs.py` (usage, `pip install pyyaml` hint), the BUILD_REPORT and CHANGE templates, the `producer.py` usage docstring and `tests/integration/conftest.py` (sample hint). Source: `.claude/sdd/archive/VENV_COMMANDS/CHANGE_VENV_COMMANDS.md`
