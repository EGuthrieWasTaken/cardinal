"""The `cardinal` command line."""

from __future__ import annotations

import argparse
import json
import sys

from .validation import validate_path


def _validate(args: argparse.Namespace) -> int:
    report = validate_path(args.path)
    if args.walkthrough:
        from .validation.walkthrough import WalkthroughUnavailable, walk_path

        try:
            report.findings.extend(walk_path(args.path))
        except WalkthroughUnavailable as exc:
            print(f"cardinal: {exc}", file=sys.stderr)
            return 2
    if args.format == "json":
        json.dump([f.to_dict() for f in report.findings], sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
    else:
        for f in report.findings:
            print(f.text())
        print(f"{len(report.errors)} error(s), {len(report.warnings)} warning(s)")
    return 1 if report.errors else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cardinal", description="Interactive card lessons.")
    sub = parser.add_subparsers(dest="command", required=True)
    v = sub.add_parser("validate", help="check lesson JSON (a file or a folder)")
    v.add_argument("path")
    v.add_argument("--format", choices=["text", "json"], default="text")
    v.add_argument("--walkthrough", action="store_true",
                   help="also render every card in headless Chromium and answer it (needs Playwright)")
    v.set_defaults(func=_validate)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
