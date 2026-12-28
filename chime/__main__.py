"""Run the CHIME server or safe database maintenance commands."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIServer, make_server

from chime.operations import backup_database, integrity_check


class ThreadedWSGIServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True
    allow_reuse_address = True


def _maintenance_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m chime", description="CHIME server and database maintenance tools.")
    commands = parser.add_subparsers(dest="command", required=True)
    default_database = os.environ.get("CHIME_DATABASE_PATH", "data/chime.sqlite3")

    backup = commands.add_parser("backup", help="create and verify an online SQLite backup")
    backup.add_argument("--database", default=default_database, help="source database path")
    backup.add_argument("--destination", required=True, help="new backup file path")
    backup.add_argument("--overwrite", action="store_true", help="replace an existing backup")

    check = commands.add_parser("integrity-check", help="run a read-only SQLite integrity check")
    check.add_argument("--database", default=default_database, help="database file path")
    return parser


def main(argv: list[str] | None = None) -> int | None:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments:
        args = _maintenance_parser().parse_args(arguments)
        try:
            if args.command == "backup":
                result = backup_database(args.database, args.destination, overwrite=args.overwrite)
            elif args.command == "integrity-check":
                result = integrity_check(args.database)
                if not result["ok"]:
                    print(json.dumps(result, indent=2), file=sys.stderr)
                    return 2
            else:
                raise RuntimeError("Unsupported maintenance command.")
        except (OSError, sqlite3.Error, ValueError) as exc:
            print(f"CHIME maintenance error: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(result, indent=2))
        return 0

    from chime.app import application

    host = os.environ.get("CHIME_HOST", "127.0.0.1")
    port = int(os.environ.get("CHIME_PORT", "8080"))
    print(f"CHIME is available at http://{host}:{port}")
    try:
        from waitress import serve
    except ImportError:
        print("Waitress is not installed; using the threaded development server.")
        print("Install requirements.txt to use Waitress.")
        with make_server(host, port, application, server_class=ThreadedWSGIServer) as server:
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print("\\nCHIME server stopped.")
    else:
        print("Serving with Waitress (8 worker threads).")
        serve(application, host=host, port=port, threads=8)
    return None


if __name__ == "__main__":
    main()
