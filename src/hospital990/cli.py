"""Command-line entry point. Subcommands (extract, eval, report) arrive in later phases."""

import argparse
from collections.abc import Sequence

from hospital990 import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hospital990",
        description="Extract and evaluate fields from hospital Form 990 filings.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0
