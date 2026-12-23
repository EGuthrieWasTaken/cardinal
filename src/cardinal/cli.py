"""The `cardinal` command line."""

from __future__ import annotations

import argparse
import json
import sys

from pathlib import Path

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


def _settings(args: argparse.Namespace):
    from .server.settings import Settings

    return Settings.from_env().with_overrides(
        host=getattr(args, "host", None), port=getattr(args, "port", None),
        data_dir=Path(args.data_dir) if getattr(args, "data_dir", None) else None,
        export_dir=Path(args.export_dir) if getattr(args, "export_dir", None) else None,
        export_at=getattr(args, "export_at", None),
    )


def _serve(args: argparse.Namespace) -> int:
    from .server.runner import run
    from .server.settings import SettingsError

    try:
        return run(_settings(args))
    except SettingsError as exc:
        print(f"cardinal: {exc}", file=sys.stderr)
        return 2


def _import(args: argparse.Namespace) -> int:
    from .paths import bundled_lessons_dir
    from .server import catalog
    from .server.db import Database, MigrationError

    if bool(args.path) == bool(args.bundled):
        print("cardinal: give a file or folder to import, or --bundled", file=sys.stderr)
        return 2
    path = bundled_lessons_dir() if args.bundled else Path(args.path)
    try:
        files = catalog.lesson_files(path)
    except catalog.CatalogError as exc:
        print(f"cardinal: {exc}", file=sys.stderr)
        return 2
    if not files:
        print(f"cardinal: no lesson files under {path}", file=sys.stderr)
        return 2
    report = validate_path(path, drafts_may_fail=True)
    if report.errors:
        for f in report.findings:
            print(f.text())
        print(f"cardinal: {len(report.errors)} error(s); nothing was imported", file=sys.stderr)
        return 1
    for f in report.warnings:
        if f.draft:
            print(f.text())
    settings = _settings(args)
    db = Database(settings.data_dir)
    try:
        db.prepare()
        results = catalog.import_files(db, files)
    except (MigrationError, catalog.CatalogError) as exc:
        print(f"cardinal: {exc}; nothing was imported", file=sys.stderr)
        return 1
    for r in results:
        verb = "added" if r.created else "updated"
        print(f"{verb} {r.course}/{r.lesson}: {r.chapters} chapters, {r.cards} cards")
    print(f"{len(results)} lesson(s) imported into {settings.data_dir}")
    return 0


def _export(args: argparse.Namespace) -> int:
    from .server import catalog
    from .server.db import Database

    settings = _settings(args)
    db = Database(settings.data_dir)
    if not db.path.is_file():
        print(f"cardinal: no database in {settings.data_dir}", file=sys.stderr)
        return 1
    db.prepare()
    out = Path(args.out)
    with db.connect() as con:
        lessons = catalog.list_lessons(con)
        if args.lesson:
            lessons = [x for x in lessons if f"{x['course']}/{x['lesson']}" == args.lesson]
            if not lessons:
                print(f"cardinal: no lesson {args.lesson}", file=sys.stderr)
                return 1
        for x in lessons:
            target = out / x["course"] / f"{x['lesson']}.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(catalog.export_text(con, x["course"], x["lesson"]), encoding="utf-8", newline="\n")
            print(f"wrote {target}")
    return 0


def _mcp(args: argparse.Namespace) -> int:
    """Serve the MCP tools over stdio, on the local database or relayed to a remote cardinal."""
    if args.remote:
        from .mcp_server import relay

        return relay.run(args.remote)
    from .mcp_server import run_stdio
    from .server.db import Database, MigrationError
    from .validation.walkthrough import verify_custom_widget

    try:
        settings = _settings(args)
        run_stdio(Database(settings.data_dir), export_dir=settings.export_dir, widget_verifier=verify_custom_widget)
    except MigrationError as exc:
        print(f"cardinal: {exc}", file=sys.stderr)
        return 1
    return 0


def _add_export_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--export-dir", metavar="DIR",
                   help="write lesson JSON here each night and on demand (default: CARDINAL_EXPORT_DIR; unset means no export)")
    p.add_argument("--export-at", metavar="HH:MM",
                   help="time of day for the nightly export, server local time (default: CARDINAL_EXPORT_AT, else 03:00)")


def _add_server_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--data-dir", help="where the database lives (default: CARDINAL_DATA_DIR, else ~/.local/share/cardinal)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cardinal", description="Interactive card lessons.")
    sub = parser.add_subparsers(dest="command", required=True)
    v = sub.add_parser("validate", help="check lesson JSON (a file or a folder)")
    v.add_argument("path")
    v.add_argument("--format", choices=["text", "json"], default="text")
    v.add_argument("--walkthrough", action="store_true",
                   help="also render every card in headless Chromium and answer it (needs Playwright)")
    v.set_defaults(func=_validate)

    sv = sub.add_parser("serve", help="run the study server (player, API and health check on one port)")
    sv.add_argument("--host", help="address to listen on (default: CARDINAL_HOST, else 127.0.0.1)")
    sv.add_argument("--port", type=int, help="port (default: CARDINAL_PORT, else 8765; 0 picks a free one)")
    _add_server_options(sv)
    _add_export_options(sv)
    sv.set_defaults(func=_serve)

    im = sub.add_parser("import", help="load lesson JSON (a file or folder) into the database")
    im.add_argument("path", nargs="?", help="a lesson file, or a folder of them")
    im.add_argument("--bundled", action="store_true", help="import the lessons that ship with cardinal")
    _add_server_options(im)
    im.set_defaults(func=_import)

    ex = sub.add_parser("export", help="write lessons from the database back out as lesson JSON")
    ex.add_argument("out", help="folder to write <course>/<lesson>.json into")
    ex.add_argument("--lesson", help="only this lesson, as <course>/<lesson>")
    _add_server_options(ex)
    ex.set_defaults(func=_export)

    mc = sub.add_parser("mcp", help="serve the MCP tools over stdio, for an agent that starts cardinal itself")
    mc.add_argument("--remote", metavar="URL",
                    help="relay to the cardinal server at URL instead of opening a local database; "
                         "credentials come from CARDINAL_TOKEN, or CARDINAL_ACCESS_CLIENT_ID and CARDINAL_ACCESS_CLIENT_SECRET")
    _add_server_options(mc)
    mc.add_argument("--export-dir", metavar="DIR",
                    help="where the export_now tool writes lesson JSON (default: CARDINAL_EXPORT_DIR); not used with --remote")
    mc.set_defaults(func=_mcp)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
