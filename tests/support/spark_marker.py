"""TEST_SPEEDUP: helpers for ``tests/conftest.py``, kept here so tests can import them."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import pytest

SDK_PROBE = "_resolve_host_metadata"


def mark_spark_tests(items: Iterable[Any]) -> None:
    """AC-211: mark every test whose fixture closure holds ``spark``."""
    for item in items:
        if "spark" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.spark)


def disable_sdk_host_probe(monkeypatch: pytest.MonkeyPatch) -> bool:
    """AC-210: stop ``databricks.sdk`` ``Config()`` from probing the host's metadata endpoint.

    ``Config(host=...)`` fetches ``/.well-known/databricks-config`` and retries for
    ``retry_timeout_seconds`` when the host is unreachable (60 s for the AC-73 unit test on
    ``example.invalid``). The probe is best effort and never under test. ``raising=True`` fails
    loudly if an SDK upgrade renames it. Returns False when the SDK is not installed.
    """
    try:
        from databricks.sdk.config import Config
    except ImportError:
        return False
    monkeypatch.setattr(Config, SDK_PROBE, lambda self: None, raising=True)
    return True
