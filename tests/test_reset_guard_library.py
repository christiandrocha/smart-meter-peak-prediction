"""Job-only mode of ``pipeline_guard`` and its golden outputs (RESET_GUARD AC-189/190/197/200).

The job-only mode is tested on the recording fake of ``support.reset_fakes``. AC-197 keeps the
golden outputs of the shipped modes (``modes_outputs``, computed from tag ``v0.7.3``, DA-69) and
the read-call and import checks. Its pins (bundle files equal to v0.7.3, shipped tests kept with
their asserts) and the DA-61 reader equivalence test were removed by ADR 0015, which also made
the peak mode call ``_read_named_job``.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
from support import reset_fakes as fakes

from smart_meter_peak_prediction import pipeline_guard as pg

ROOT = Path(__file__).resolve().parents[1]
GUARD_REL = "src/smart_meter_peak_prediction/pipeline_guard.py"
RESET_REL = "scripts/reset_peak_model_outputs.py"
TAG = "v0.7.3"
NOW = datetime(2026, 10, 23, 8, 0, 41, tzinfo=UTC)

V073_MODES_SHA256 = "c158948a5569907bdd3fd742d01e43b04a97cb0063490cfe5e5fa7006529e9a1"

IDS = (PEAK_ID, TRAINING_ID) = (fakes.PEAK_ID, fakes.TRAINING_ID)
NAMES = (fakes.PEAK, fakes.TRAINING)


# ----------------------------------------------------------------------------- git helpers
def _git(*args: str) -> bytes:
    return subprocess.run(  # noqa: S603
        ["git", *args],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout


def tag_exists(tag: str = TAG) -> bool:
    done = subprocess.run(  # noqa: S603
        ["git", "rev-parse", "--verify", "--quiet", f"{tag}^{{commit}}"],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    return done.returncode == 0


def tagged(path: str, tag: str = TAG) -> str:
    return _git("show", f"{tag}:{path}").decode()


def load_tagged_guard() -> ModuleType:
    name = "pipeline_guard_v073"
    spec = importlib.util.spec_from_loader(name, loader=None)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # the dataclass decorator looks the module up here
    try:
        exec(compile(tagged(GUARD_REL), f"{name}.py", "exec"), module.__dict__)  # noqa: S102
    finally:
        sys.modules.pop(name, None)
    return module


# ----------------------------------------------------------------------------- fixed inputs
def _api_error(message: str, code: str) -> Exception:
    error = RuntimeError(message)
    error.error_code = code  # type: ignore[attr-defined]
    return error


def _shipped_client(
    *,
    runs: list[Any] | None = None,
    updates: list[Any] | None = None,
    job_error: Exception | None = None,
    pipeline_error: Exception | None = None,
    pipeline_state: str = "IDLE",
) -> SimpleNamespace:
    def get_job(**_: Any) -> Any:
        if job_error is not None:
            raise job_error
        return SimpleNamespace(settings=SimpleNamespace(name="[dev someone] smart_meter_ingestion"))

    def get_pipeline(**_: Any) -> Any:
        if pipeline_error is not None:
            raise pipeline_error
        return SimpleNamespace(
            name="[dev someone] smart_meter_silver_gold",
            state=SimpleNamespace(value=pipeline_state),
            latest_updates=updates,
        )

    jobs = SimpleNamespace(
        get=get_job,
        list=lambda **_: [SimpleNamespace(job_id=123456789)],
        list_runs=lambda **_: runs or [],
    )
    return SimpleNamespace(jobs=jobs, pipelines=SimpleNamespace(get=get_pipeline))


def _update(state: str) -> SimpleNamespace:
    return SimpleNamespace(update_id="3c4d5e6f", state=state, creation_time="2026-10-23T07:59:10Z")


def _text(call: Any) -> Any:
    try:
        report = call()
    except Exception as exc:  # noqa: BLE001 - the raised message is part of the output
        return {"raised": type(exc).__name__, "message": str(exc)}
    return {"message": report.message(), "exit": report.exit_value(), "ok": report.ok}


def _enforced(module: ModuleType, report: Any, enforce: Any) -> Any:
    try:
        return {"value": enforce(report)}
    except module.PipelineGuardError as exc:
        return {"raised": str(exc)}


def modes_outputs(module: ModuleType) -> dict[str, Any]:
    """Messages, exit values and enforce results of both shipped modes on fixed inputs."""
    denied = _api_error("no access", "PERMISSION_DENIED")
    peak_args = (123456789, "0a1b2c3d-pipeline")
    caller = module.INGESTION_CALLER
    busy_run = SimpleNamespace(
        run_id=1002990004411119,
        state=SimpleNamespace(life_cycle_state="RUNNING"),
        start_time=1792742282000,
    )
    peak = {
        "idle": module.check(_shipped_client(), *peak_args, now=NOW),
        "busy": module.check(_shipped_client(runs=[busy_run]), *peak_args, now=NOW),
        "unreadable": module.check(_shipped_client(job_error=denied), *peak_args, now=NOW),
        "factory": module.run(_raising, *peak_args, now=NOW),
    }
    pipeline = {
        "idle": module.check_pipeline(_shipped_client(), "p-1", caller=caller, now=NOW),
        "busy": module.check_pipeline(
            _shipped_client(updates=[_update("RUNNING")], pipeline_state="RUNNING"),
            "p-1",
            caller=caller,
            now=NOW,
        ),
        "unreadable": module.check_pipeline(
            _shipped_client(pipeline_error=denied), "p-1", caller=caller, now=NOW
        ),
        "factory": module.run_pipeline_check(_raising, "p-1", caller=caller, now=NOW),
    }
    return {
        "peak": {k: _text(lambda r=r: r) for k, r in peak.items()}
        | {f"enforce_{k}": _enforced(module, r, module.enforce) for k, r in peak.items()},
        "pipeline": {k: _text(lambda r=r: r) for k, r in pipeline.items()}
        | {
            f"enforce_{k}": _enforced(module, r, module.enforce_pipeline)
            for k, r in pipeline.items()
        },
    }


def _raising() -> Any:
    raise RuntimeError("no workspace")


def digest(outputs: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(outputs, sort_keys=True).encode()).hexdigest()


# ----------------------------------------------------------------------------- AC-189
def test_ac189_check_jobs_reports_every_active_run() -> None:
    runs = {
        PEAK_ID: [
            fakes.run("RUNNING"),
            fakes.run("TERMINATED", run_id=8),
            fakes.run("SKIPPED", run_id=9),
            fakes.run("INTERNAL_ERROR", run_id=10),
        ],
        TRAINING_ID: [],
    }
    client = fakes.FakeClient(runs=runs)
    report = pg.check_jobs(client, NAMES)
    assert not report.ok
    assert report.blocked
    assert not report.has_unreadable
    assert [job.name for job in report.jobs] == list(NAMES)
    assert [job.job_id for job in report.jobs] == ["101", "102"]
    assert report.problems() == [
        f"job {fakes.PEAK} (job id 101): active run 7, state RUNNING, started {fakes.START_TEXT}"
    ]
    assert report.jobs[1].ok
    assert (
        report.jobs[1].idle_line()
        == f"idle check: job {fakes.TRAINING} (job id 102): 0 active runs"
    )

    idle = pg.check_jobs(fakes.FakeClient(), NAMES)
    assert idle.ok
    assert idle.idle_lines() == [
        f"idle check: job {fakes.PEAK} (job id 101): 0 active runs",
        f"idle check: job {fakes.TRAINING} (job id 102): 0 active runs",
    ]


# ----------------------------------------------------------------------------- AC-190
def _page(count: int) -> list[tuple[Any, str]]:
    others = [(1000 + i, f"{fakes.DEV}other_{i}") for i in range(count - 1)]
    return [*others, (PEAK_ID, fakes.DEV + fakes.PEAK)]


LOOKUP_CASES = {
    "none": ({"jobs": [(103, fakes.DEV + fakes.INGESTION)]}, "no deployed job named"),
    "two": (
        {"jobs": [(PEAK_ID, fakes.DEV + fakes.PEAK), (104, "[dev other] " + fakes.PEAK)]},
        "is not unique (job ids: 101, 104)",
    ),
    "page full": ({"jobs": _page(100)}, "100 jobs listed, the page is full"),
    "page over full": ({"jobs": _page(150)}, "100 jobs listed, the page is full"),
    "id not a number": ({"jobs": [("abc", fakes.DEV + fakes.PEAK)]}, "not a positive integer"),
    "id zero": ({"jobs": [(0, fakes.DEV + fakes.PEAK)]}, "not a positive integer"),
    "listing raises": ({"overrides": {"jobs.list": RuntimeError("boom")}}, "RuntimeError: boom"),
    "item without settings": (
        {"overrides": {"jobs.list": lambda **_: [SimpleNamespace(job_id=5)]}},
        "no deployed job named",
    ),
}


@pytest.mark.parametrize("case", LOOKUP_CASES)
def test_ac190_lookup_fails_closed_on_every_ambiguity(case: str) -> None:
    options, cause = LOOKUP_CASES[case]
    client = fakes.FakeClient(**options)
    report = pg.check_jobs(client, (fakes.PEAK,))
    job = report.jobs[0]
    assert job.job_id == ""
    assert len(job.unreadable) == 1
    assert job.unreadable[0].read == "job list"
    assert cause in job.unreadable[0].error
    assert not report.ok
    assert report.has_unreadable
    assert not [e for e in client.log if e.startswith(("jobs.get", "jobs.list_runs"))]
    assert job.problems()[0].startswith(f"job {fakes.PEAK} (job id not resolved): job list: ")


def test_ac197_shipped_modes_equal_v073_byte_for_byte() -> None:
    outputs = modes_outputs(pg)
    assert digest(outputs) == V073_MODES_SHA256
    kinds = {key.removeprefix("enforce_") for part in outputs.values() for key in part}
    assert kinds == {"idle", "busy", "unreadable", "factory"}
    assert outputs["peak"]["enforce_busy"]["raised"].startswith("check_pipeline_idle stopped")
    assert outputs["peak"]["enforce_idle"]["value"]["outcome"] == "idle"
    if tag_exists():
        assert modes_outputs(load_tagged_guard()) == outputs


def test_ac197_read_call_sets_and_no_sdk_import() -> None:
    assert pg.READ_CALLS == ("jobs.get", "jobs.list", "jobs.list_runs", "pipelines.get")
    assert pg.PIPELINE_READ_CALLS == ("pipelines.get",)
    assert set(pg.JOB_READ_CALLS) <= set(pg.READ_CALLS)
    if tag_exists():
        old = load_tagged_guard()
        assert pg.READ_CALLS == old.READ_CALLS
        assert pg.PIPELINE_READ_CALLS == old.PIPELINE_READ_CALLS
    tree = ast.parse((ROOT / GUARD_REL).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert not [a for a in node.names if a.name.split(".")[0] == "databricks"]
        if isinstance(node, ast.ImportFrom):
            assert (node.module or "").split(".")[0] != "databricks"
        if isinstance(node, ast.Call):
            assert ast.unparse(node.func).split(".")[-1] != "sleep"


def test_ac197_reset_imports_the_guard_and_defines_no_run_state_set() -> None:
    tree = ast.parse((ROOT / RESET_REL).read_text(encoding="utf-8"))
    imports = [
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "smart_meter_peak_prediction"
        for alias in node.names
    ]
    assert "pipeline_guard" in imports
    states = {
        "TERMINATED",
        "SKIPPED",
        "INTERNAL_ERROR",
        "QUEUED",
        "TERMINATING",
        "BLOCKED",
        "WAITING_FOR_RETRY",
    }
    for node in ast.walk(tree):
        elements: list[ast.expr] = []
        if isinstance(node, ast.Set | ast.Tuple | ast.List):
            elements = list(node.elts)
        elif isinstance(node, ast.Call) and ast.unparse(node.func) in ("set", "frozenset"):
            elements = [e for arg in node.args for e in ast.walk(arg)]
        strings = {e.value for e in elements if isinstance(e, ast.Constant)}
        assert not strings & states, ast.unparse(node)
    for node in tree.body:
        if isinstance(node, ast.Import):
            assert not [a for a in node.names if a.name.split(".")[0] == "databricks"]
        if isinstance(node, ast.ImportFrom):
            assert (node.module or "").split(".")[0] != "databricks"


# ----------------------------------------------------------------------------- AC-200
def test_ac200_job_only_mode_reads_one_page_and_25_runs() -> None:
    client = fakes.FakeClient(jobs=_page(150))
    job = pg.check_jobs(client, (fakes.PEAK,)).jobs[0]
    assert client.pulled["jobs.list"] == pg.MAX_JOBS_LISTED == 100
    assert "page is full" in job.unreadable[0].error

    many = {PEAK_ID: [fakes.run("RUNNING", run_id=i) for i in range(1, 31)]}
    client = fakes.FakeClient(runs=many)
    job = pg.check_jobs(client, (fakes.PEAK,)).jobs[0]
    assert client.pulled["runs:101"] == pg.MAX_RUNS_READ == 25
    assert len(job.runs) == 25
    assert set(client.called) <= set(pg.JOB_READ_CALLS)
    assert client.forbidden == []
