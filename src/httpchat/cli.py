"""Command-line entry point for httpchat."""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Sequence
from pathlib import Path

from httpchat import __version__
from httpchat.http_engine.client import HttpClient
from httpchat.session.exporter import (
    export_http_file,
    export_jsonl,
    export_markdown,
    replay_transcript,
)
from httpchat.session.storage import SessionStorage


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="httpchat",
        description="Conversational CLI HTTP client with live raw-HTTP preview and session state.",
    )
    parser.add_argument("base_url", nargs="?", default="", help="Optional target base URL.")
    parser.add_argument("--session", default=None, help="Session name or ID to create/resume.")
    parser.add_argument(
        "--export",
        metavar="TRANSCRIPT_JSONL",
        default=None,
        help="Export a recorded JSONL session file non-interactively.",
    )
    parser.add_argument(
        "--format",
        choices=["md", "http", "jsonl"],
        default="md",
        help="Export format used with --export (default: md).",
    )
    parser.add_argument(
        "--out",
        default=None,
        help="Output file path for --export (defaults to stdout).",
    )
    parser.add_argument(
        "--unmask",
        action="store_true",
        help="Include unmasked Authorization/Cookie secrets in --export output.",
    )
    parser.add_argument(
        "--replay",
        metavar="TRANSCRIPT_JSONL",
        default=None,
        help="Replay all requests in a recorded JSONL session file.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Start a built-in local demo HTTP server and open httpchat against it.",
    )
    parser.add_argument(
        "--demo-port",
        type=int,
        default=8765,
        help="Preferred port for --demo server (default: 8765).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def _run_export(args: argparse.Namespace) -> int:
    transcript = SessionStorage.load_session_file(Path(args.export).expanduser())
    mask = not args.unmask
    if args.format == "http":
        output = export_http_file(transcript, mask_secrets=mask)
    elif args.format == "jsonl":
        output = export_jsonl(transcript, mask_secrets=mask)
    else:
        output = export_markdown(transcript, mask_secrets=mask)

    if args.out:
        out_path = Path(args.out).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output, encoding="utf-8")
    else:
        print(output, end="")
    return 0


async def _run_replay_async(transcript_path: Path, base_url_override: str) -> int:
    transcript = SessionStorage.load_session_file(transcript_path)
    async with HttpClient() as client:
        steps = await replay_transcript(
            transcript,
            client,
            base_url_override=base_url_override or None,
        )
    for req, resp in steps:
        print(f"{req.method} {req.url} -> {resp.status_code} {resp.reason} ({resp.latency_ms}ms)")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the httpchat CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.export:
        return _run_export(args)

    if args.replay:
        return asyncio.run(_run_replay_async(Path(args.replay).expanduser(), args.base_url))

    from httpchat.ui.app import HttpChatApp

    if args.demo:
        from httpchat.demo.server import DemoServer

        with DemoServer(port=args.demo_port) as server:
            app = HttpChatApp(
                base_url=server.base_url,
                session_id=args.session or "demo",
            )
            app.run()
        return 0

    app = HttpChatApp(base_url=args.base_url, session_id=args.session)
    app.run()
    return 0
