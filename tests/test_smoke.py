"""Smoke tests for package metadata and CLI argument parsing."""

from httpchat import __version__
from httpchat.cli import build_parser


def test_version_defined() -> None:
    assert __version__ == "0.1.0"


def test_cli_parser_defaults() -> None:
    parser = build_parser()
    args = parser.parse_args(["https://api.example.com", "--session", "auth-debug"])
    assert args.base_url == "https://api.example.com"
    assert args.session == "auth-debug"
