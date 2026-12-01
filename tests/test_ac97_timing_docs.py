"""AC-104: the runbook and the failure hint explain the AC-97 timing evidence.

The AC-105 pins (production files equal to v0.4.0, shipped AC-97 asserts kept) expired when
AC97_TIMING_EVIDENCE shipped and were removed (ADR 0015).
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from support import ac97_timing

ROOT = Path(__file__).resolve().parents[1]
RUNBOOK = ROOT / "docs/runbooks/meter_ingestion.md"
LIVE_REL = "tests/integration/test_ingestion_guard_live.py"
AC97 = "test_ac97_check_refuses_while_an_update_is_active_and_the_rerun_succeeds"


def _function(source: str, name: str) -> ast.FunctionDef:
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"{name} not found")


def _calls(node: ast.AST) -> list[ast.Call]:
    return [n for n in ast.walk(node) if isinstance(n, ast.Call)]


# ----------------------------------------------------------------------------- AC-104
def _section(text: str, heading: str) -> str:
    rest = text[text.index(heading) + len(heading) :]
    nxt = re.search(r"^#{2,3} ", rest, flags=re.MULTILINE)
    return rest[: nxt.start()] if nxt else rest


def test_ac104_runbook_explains_the_timing_evidence() -> None:
    text = RUNBOOK.read_text(encoding="utf-8")
    section = _section(text, "### AC-97 timing evidence")
    for needle in (
        "out/evidence/ac97_timing.json",
        "read_after_creation_seconds",
        "update_outlived_read_seconds",
        "27 s",
        "full_refresh=True",
        "Partial",
        "check_pipeline",
        "BUILD_REPORT",
        "test_ac106_",
    ):
        assert needle in section, needle
    row_h = next(line for line in text.splitlines() if line.startswith("| H. Reverse check"))
    assert "ac97_timing.json" in row_h

    joined = re.sub(r"\\\n\s*", " ", text)  # same rule as AC-99, own parser
    lists = [found.split(",") for found in re.findall(r"--only[ =]+([A-Za-z_,]+)", joined)]
    with_refresh = [tasks for tasks in lists if "refresh_silver_gold" in tasks]
    assert with_refresh
    for tasks in with_refresh:
        assert "check_silver_gold_idle" in tasks, tasks
    new_lists = re.findall(r"--only[ =]+([A-Za-z_,]+)", section)
    assert new_lists
    for tasks in new_lists:
        assert "check_silver_gold_idle" in tasks.split(",")


def test_ac104_failure_hint_and_note_name_the_evidence_file() -> None:
    hint = ac97_timing.failure_hint("U")
    for sentence in (
        "The update U may have ended before the check read it (DA-31)",
        "the no-op update lasted about 125 s on dev",
        "Run the test again; then start the update with full_refresh=True",
        "record AC-97 as Partial with a direct pipeline_guard.check_pipeline read during the "
        "update",
        "out/evidence/ac97_timing.json",
    ):
        assert sentence in hint, sentence
    assert ac97_timing.EVIDENCE_PATH_TEXT in ac97_timing.EVIDENCE_NOTE
    assert ac97_timing.EVIDENCE_PATH_TEXT == f"out/evidence/{ac97_timing.EVIDENCE_NAME}.json"

    function = _function((ROOT / LIVE_REL).read_text(encoding="utf-8"), AC97)
    tries = [n for n in function.body if isinstance(n, ast.Try)]
    assert len(tries) == 1, "the outermost try of the AC-97 test"
    outer = tries[0]
    base = [h for h in outer.handlers if ast.unparse(h.type) == "BaseException"]
    assert base
    assert any(
        isinstance(c.func, ast.Attribute) and c.func.attr == "add_note"
        for h in base
        for c in _calls(h)
    )
    saves = [
        c
        for stmt in outer.finalbody
        for c in _calls(stmt)
        if ast.unparse(c.func) == "evidence.save"
    ]
    assert saves
    assert ast.unparse(saves[0].args[0]) == "ac97_timing.EVIDENCE_NAME"
    inner = [n for n in ast.walk(outer) if isinstance(n, ast.ExceptHandler)]
    handlers = [h for h in inner if h.type is not None and ast.unparse(h.type) == "AssertionError"]
    assert handlers
    for handler in handlers:
        assert any(ast.unparse(c.func) == "ac97_timing.failure_hint" for c in _calls(handler))
        assert any(isinstance(n, ast.Raise) for n in ast.walk(handler))
