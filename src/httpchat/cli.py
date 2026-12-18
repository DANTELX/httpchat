"""Command-line entry point for httpchat."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from httpchat import __version__


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="httpchat",
        description="Conversational CLI HTTP client with live raw-HTTP preview and session state.",
    )
    parser.add_argument("base_url", nargs="?", default="", help="Optional target base URL.")
    parser.add_argument("--session", default=None, help="Session name or ID to create/resume.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the httpchat CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)

    from httpchat.ui.app import HttpChatApp

    app = HttpChatApp(base_url=args.base_url, session_id=args.session)
    app.run()
    return 0
