"""AC-159, AC-160, AC-170 and AC-172: names and shape of the AC-66 live tests and their text.

AC-159 and AC-160 come from AC66_BOTH_LEGS; AC-170 (the two live legs pass a reader bound to the
peak job) and AC-172 (the runbook and the live docstring name the run list reads) from
AC66_ZERO_NEW_RUNS. The AC-161 and AC-171 pins (files equal to v0.6.0 and v0.7.0, shipped tests
kept with their asserts, spec gate clean) expired when their features shipped and were removed
(ADR 0015).
"""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

from support import ac66_rules as rules

ROOT = Path(__file__).resolve().parents[1]
RUNBOOK = ROOT / "docs/runbooks/peak_model.md"
LIVE_REL = "tests/integration/test_peak_data.py"
LIVE = ROOT / LIVE_REL
RULES_FILE = ROOT / "tests/support/ac66_rules.py"
RESET_REL = "scripts/reset_peak_model_outputs.py"
FOUR_NAMES = {rules.SNAPSHOT_TEST, rules.RERUN_TEST, rules.REBUILD_TEST, rules.VERDICT_TEST}
AC_NAME = re.compile(r"^test_ac(\d{2,3})_")

CONFTEST_REL = "tests/integration/conftest.py"


# ----------------------------------------------------------------------------- AST helpers
def _top(source: str, name: str) -> ast.AST:
    """A top-level function, class or simple assignment by name."""
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef | ast.ClassDef) and node.name == name:
            return node
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == name for t in node.targets
        ):
            return node
    raise AssertionError(f"{name} not found")


def _function(source: str, name: str) -> ast.FunctionDef:
    node = _top(source, name)
    assert isinstance(node, ast.FunctionDef)
    return node


def _calls(node: ast.AST) -> list[ast.Call]:
    return [n for n in ast.walk(node) if isinstance(n, ast.Call)]


def _section(text: str, heading: str) -> str:
    rest = text[text.index(heading) + len(heading) :]
    nxt = re.search(r"^## ", rest, flags=re.MULTILINE)
    return rest[: nxt.start()] if nxt else rest


def _collect(*args: str, allowed: tuple[int, ...] = (0,)) -> list[str]:
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode in allowed, result.stdout + result.stderr
    return [line.strip() for line in result.stdout.splitlines() if "::test_" in line]


# ----------------------------------------------------------------------------- AC-159
def test_ac159_four_ac66_tests_are_collected_and_none_chooses_by_state() -> None:
    source = LIVE.read_text(encoding="utf-8")
    tree = ast.parse(source)
    names = [
        n.name
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name.startswith("test_ac66_")
    ]
    assert sorted(names) == sorted(FOUR_NAMES)
    assert all(AC_NAME.match(name) for name in names)
    assert "test_ac66_after_rerun_and_rebuild_checksums_equal" not in source

    present = _function(source, "_tables_present")
    body = [
        n
        for n in present.body
        if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))
    ]
    assert len(body) == 1
    assert isinstance(body[0], ast.Return)
    assert isinstance(body[0].value, ast.DictComp)
    for func in (n for n in tree.body if isinstance(n, ast.FunctionDef)):
        if func.name == "_tables_present":
            continue
        for call in _calls(func):
            assert not (isinstance(call.func, ast.Name) and call.func.id == "_table_exists")

    run_legs = [c for c in _calls(tree) if ast.unparse(c.func) == "ac66_rules.run_leg"]
    assert len(run_legs) == 2
    exists_ids: set[int] = set()
    legs = {}
    for func in (n for n in tree.body if isinstance(n, ast.FunctionDef)):
        for call in _calls(func):
            if ast.unparse(call.func) != "ac66_rules.run_leg":
                continue
            keywords = {k.arg: k.value for k in call.keywords}
            leg = keywords["leg"]
            assert isinstance(leg, ast.Constant)
            legs[func.name] = leg.value
            lam = keywords["exists"]
            assert isinstance(lam, ast.Lambda)
            exists_ids |= {id(n) for n in ast.walk(lam)}
    assert legs == {rules.RERUN_TEST: "rerun", rules.REBUILD_TEST: "rebuild"}
    uses = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Name) and n.id == "_tables_present" and isinstance(n.ctx, ast.Load)
    ]
    assert uses
    assert all(id(n) in exists_ids for n in uses)

    verdict = _function(source, rules.VERDICT_TEST)
    assert [a.arg for a in verdict.args.args] == ["evidence"]
    called = {ast.unparse(c.func) for c in _calls(verdict)}
    assert not any("run_leg" in name or "peak_runner" in name for name in called)

    rule_tree = ast.parse(RULES_FILE.read_text(encoding="utf-8"))
    for name in ("check_leg", "expected_merges"):
        func = next(n for n in rule_tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
        used = {a.arg for a in func.args.args + func.args.kwonlyargs}
        used |= {n.id for n in ast.walk(func) if isinstance(n, ast.Name)}
        assert not used & {"present", "exists"}, name

    listed = _collect("-m", "integration", "-o", "addopts=", LIVE_REL, "-k", "ac66")
    assert {line.split("::")[-1] for line in listed} == FOUR_NAMES


# ----------------------------------------------------------------------------- AC-160
def _first_positions(text: str, needles: list[str]) -> list[int]:
    positions = []
    for needle in needles:
        assert needle in text, needle
        positions.append(text.index(needle))
    return positions


ORDER = [
    "ac66_before",
    "ac66_rerun_leg",
    "reset_peak_model_outputs.py --confirm",
    "ac66_rebuild_leg",
    "ac66_verdict",
]


def _main_strings() -> list[str]:
    main = _function((ROOT / RESET_REL).read_text(encoding="utf-8"), "main")
    return [
        n.value for n in ast.walk(main) if isinstance(n, ast.Constant) and isinstance(n.value, str)
    ]


def test_ac160_runbook_docstring_and_script_state_the_order() -> None:
    text = RUNBOOK.read_text(encoding="utf-8")
    eight = _section(text, "## 8. Evidence order (integration tests)")
    nine = _section(text, "## 9. Reset (user-run, AC-66)")
    docstring = ast.get_docstring(ast.parse(LIVE.read_text(encoding="utf-8"))) or ""
    for where in (eight, docstring):
        positions = _first_positions(where, ORDER)
        assert positions == sorted(positions), positions
    for where in (eight, nine):
        assert "then the daily job" not in where.casefold()
        assert "run the daily job" not in where.casefold()
    assert "optional" not in nine.casefold()
    for line in eight.splitlines():
        if "ac66" in line or "reset" in line:
            assert "optional" not in line.casefold(), line
    for needle in (
        "ac66_rebuild_leg",
        "ac66_verdict",
        *(f"`{t}`" for t in rules.MERGE_TASKS.values()),
    ):
        assert needle in nine, needle
    for task in ("ingest_weather", "build_weather_silver", "build_features", "build_labels"):
        assert task in nine, task

    script = (ROOT / RESET_REL).read_text(encoding="utf-8")
    usage = ast.get_docstring(ast.parse(script)) or ""
    confirm_lines = [
        ln for ln in usage.splitlines() if "scripts/reset_peak_model_outputs.py --confirm" in ln
    ]
    assert len(confirm_lines) == 1
    assert "daily job" not in confirm_lines[0]
    selectors = [m for s in _main_strings() for m in re.findall(r"-k\s+(\S+)", s)]
    assert selectors == ["ac66_rebuild_leg"]


def _selectors() -> set[str]:
    text = RUNBOOK.read_text(encoding="utf-8")
    found: set[str] = set()
    for section in (
        _section(text, "## 8. Evidence order (integration tests)"),
        _section(text, "## 9. Reset (user-run, AC-66)"),
        ast.get_docstring(ast.parse(LIVE.read_text(encoding="utf-8"))) or "",
    ):
        found |= {m for m in re.findall(r'-k "([^"]+)"', section) if "ac66" in m}
    found |= {m for s in _main_strings() for m in re.findall(r"-k\s+(\S+)", s) if "ac66" in m}
    return found


def test_ac160_every_ac66_selector_selects_exactly_one_test() -> None:
    selectors = _selectors()
    assert selectors == {"ac66_before", "ac66_rerun_leg", "ac66_rebuild_leg", "ac66_verdict"}
    union: set[str] = set()
    for selector in sorted(selectors):
        found = _collect("-m", "integration", "-o", "addopts=", LIVE_REL, "-k", selector)
        assert len(found) == 1, (selector, found)
        union.add(found[0].split("::")[-1])
    assert union == FOUR_NAMES
    stale = _collect(
        "-m", "integration", "-o", "addopts=", LIVE_REL, "-k", "ac66_after", allowed=(0, 5)
    )
    assert stale == []


# ----------------------------------------------------------------------------- AC66_ZERO_NEW_RUNS
def _method(source: str, cls: str, name: str) -> ast.FunctionDef:
    klass = _top(source, cls)
    assert isinstance(klass, ast.ClassDef)
    for node in klass.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"{cls}.{name} not found")


def test_ac170_both_live_legs_pass_a_reader_bound_to_the_peak_job() -> None:
    tree = ast.parse(LIVE.read_text(encoding="utf-8"))
    seen = 0
    for func in (n for n in tree.body if isinstance(n, ast.FunctionDef)):
        for call in _calls(func):
            if ast.unparse(call.func) != "ac66_rules.run_leg":
                continue
            seen += 1
            keywords = {k.arg: k.value for k in call.keywords}
            lam = keywords["runs"]
            assert isinstance(lam, ast.Lambda)
            assert not lam.args.args
            assert not lam.args.kwonlyargs
            assert lam.args.vararg is None
            body = lam.body
            assert isinstance(body, ast.Call)
            assert ast.unparse(body.func) == "peak_runner.run_ids"
            assert [ast.unparse(a) for a in body.args] == ["peak_job"]
            assert body.keywords == []
            params = {a.arg for a in func.args.args + func.args.kwonlyargs}
            assert not params & {"job", "training_job"}, func.name
    assert seen == 2

    reader = _method((ROOT / CONFTEST_REL).read_text(encoding="utf-8"), "PeakRunner", "run_ids")
    listed = [c for c in _calls(reader) if getattr(c.func, "attr", "") == "list_runs"]
    assert len(listed) == 1
    keywords = {k.arg: ast.unparse(k.value) for k in listed[0].keywords}
    assert set(keywords) == {"job_id", "limit"}
    assert keywords["job_id"] == "job.job_id"
    for banned in (
        "active_only",
        "completed_only",
        "start_time_from",
        "start_time_to",
        "run_type",
        "page_token",
    ):
        assert banned not in keywords


def _flat(text: str) -> str:
    return " ".join(text.replace("`", "").split()).casefold()


def test_ac172_runbook_and_docstring_name_the_run_list_reads() -> None:
    text = RUNBOOK.read_text(encoding="utf-8")
    eight = _section(text, "## 8. Evidence order (integration tests)")
    nine = _section(text, "## 9. Reset (user-run, AC-66)")
    leg_note = nine[nine.index("**If a leg refuses or fails.**") :]
    docstring = ast.get_docstring(ast.parse(LIVE.read_text(encoding="utf-8"))) or ""
    for where in (leg_note, docstring):
        flat = _flat(where)
        for needle in (
            "run list of smart_meter_peak_model",
            "again after its refusal or its job run",
            "0 new runs of smart_meter_peak_model",
            "names the new run ids",
            "1 new run of smart_meter_peak_model",
        ):
            assert needle in flat, needle
    for section in (eight, nine):
        for paragraph in re.split(r"\n\s*\n", section):
            if re.search(r"ac66|AC-66|\bleg\b", paragraph, flags=re.IGNORECASE):
                assert "list-runs" not in paragraph, paragraph


def test_ac172_leg_command_lines_carry_rp() -> None:
    text = RUNBOOK.read_text(encoding="utf-8")
    seen = 0
    for heading in ("## 8. Evidence order (integration tests)", "## 9. Reset (user-run, AC-66)"):
        for line in _section(text, heading).splitlines():
            is_pytest = line.startswith(".venv/bin/pytest ")
            if is_pytest and re.search(r"ac66_(rerun|rebuild)_leg", line):
                seen += 1
                assert "-rP" in line, line
    assert seen == 3
