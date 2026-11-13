"""TEST_SPEEDUP AC-210 and AC-211: offline SDK config and the ``spark`` marker.

``tests/conftest.py`` marks every test whose fixture closure holds ``spark``, so
``-m "not spark and not integration and not local_data"`` runs the tests that need no Spark.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from support import spark_marker

ROOT = Path(__file__).resolve().parents[1]


class FakeItem:
    def __init__(self, fixturenames: tuple[str, ...]) -> None:
        self.fixturenames = fixturenames
        self.markers: list[pytest.MarkDecorator] = []

    def add_marker(self, marker: pytest.MarkDecorator) -> None:
        self.markers.append(marker)


def test_ac211_hook_marks_tests_that_use_the_spark_fixture() -> None:
    uses_spark = FakeItem(("tmp_path", "spark"))
    no_spark = FakeItem(("tmp_path", "monkeypatch"))
    spark_marker.mark_spark_tests([uses_spark, no_spark])
    assert [m.name for m in uses_spark.markers] == ["spark"]
    assert no_spark.markers == []
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    ini = config["tool"]["pytest"]["ini_options"]
    assert any(m.startswith("spark: ") for m in ini["markers"])
    assert ini["addopts"] == "-m 'not integration and not local_data'"


def test_ac210_unit_tests_do_not_reach_the_sdk_host_probe() -> None:
    config_module = pytest.importorskip("databricks.sdk.config")
    probe = getattr(config_module.Config, spark_marker.SDK_PROBE)
    assert probe(None) is None  # the autouse fixture of tests/conftest.py replaced it
    config = config_module.Config(host="https://example.invalid", token="x")  # noqa: S106
    assert config.host == "https://example.invalid"
