"""Smoke tests for package metadata and CLI entrypoint."""

from httpchat import __version__
from httpchat.cli import main


def test_version_defined() -> None:
    assert __version__ == "0.1.0"


def test_cli_main_exits_cleanly() -> None:
    assert main([]) == 0
