"""Pytest fixtures isolating httpchat session/snapshot storage into temporary directories."""

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _isolate_httpchat_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Redirect HTTPCHAT_CONFIG_DIR to tmp_path for every test."""
    monkeypatch.setenv("HTTPCHAT_CONFIG_DIR", str(tmp_path / "httpchat-config"))
