"""Shared fixtures. The ``spark`` fixture is a local, UTC, small Spark session (no cluster)."""

from __future__ import annotations

import os
import shutil
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from support import spark_marker

# Use the project's JDK when the shell has none (local development convenience).
_LOCAL_JDK = Path.home() / ".local" / "jdk17"
if "JAVA_HOME" not in os.environ and shutil.which("java") is None and _LOCAL_JDK.is_dir():
    os.environ["JAVA_HOME"] = str(_LOCAL_JDK)
    os.environ["PATH"] = f"{_LOCAL_JDK / 'bin'}{os.pathsep}{os.environ['PATH']}"


# Spark returns naive datetimes in the process time zone; pin it so tests see UTC (golden rule 5).
os.environ["TZ"] = "UTC"
time.tzset()


@pytest.fixture(scope="session")
def spark(tmp_path_factory: pytest.TempPathFactory) -> Iterator:
    from pyspark.sql import SparkSession

    warehouse = tmp_path_factory.mktemp("spark-warehouse")
    session = (
        SparkSession.builder.master("local[2]")
        .appName("smart-meter-unit-tests")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.default.parallelism", "2")
        .config("spark.sql.warehouse.dir", str(warehouse))
        .config("spark.driver.memory", "2g")
        .config("spark.sql.ansi.enabled", "true")  # as on Databricks serverless
        .config("spark.ui.enabled", "false")
        .config("spark.sql.adaptive.enabled", "false")
        .config("spark.sql.codegen.wholeStage", "false")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .getOrCreate()
    )
    session.sparkContext.setLogLevel("ERROR")
    yield session
    session.stop()


@pytest.hookimpl(tryfirst=True)  # before the built-in -m deselection reads the markers
def pytest_collection_modifyitems(config: pytest.Config, items: list) -> None:
    spark_marker.mark_spark_tests(items)


@pytest.fixture(autouse=True)
def _no_sdk_host_probe(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """TEST_SPEEDUP AC-210: unit tests never wait on the SDK's host-metadata probe.

    Integration tests talk to a real workspace and keep the SDK's own behaviour.
    """
    if request.node.get_closest_marker("integration") is None:
        spark_marker.disable_sdk_host_probe(monkeypatch)
