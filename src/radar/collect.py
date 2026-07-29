"""CLI de coleta — contrato em specs/001-coleta-github/contracts/cli.md.

Uso: python -m radar.collect [--capability <slug>] [--db <caminho>]
"""

from __future__ import annotations

import argparse
import sys

from dotenv import load_dotenv

from radar.capabilities import CAPABILITIES_BY_SLUG
from radar.discovery import collect_capability
from radar.github import GitHubClient, MissingTokenError
from radar.store import connect

DEFAULT_DB_PATH = "data/radar.db"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="radar.collect")
    parser.add_argument(
        "--capability",
        choices=sorted(CAPABILITIES_BY_SLUG),
        default=None,
        help="roda só esta capacidade; sem esta opção, roda as 12 (FR-010)",
    )
    parser.add_argument(
        "--db",
        default=DEFAULT_DB_PATH,
        help=f"caminho do banco SQLite (default: {DEFAULT_DB_PATH})",
    )
    return parser


def _format_summary_line(result: dict) -> str:
    if result["status"] == "ok":
        return f"{result['capability_slug']}: {result['candidates_found']} candidatos"
    return f"{result['capability_slug']}: falhou — {result['error_message']}"


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    args = _build_parser().parse_args(argv)
    conn = connect(args.db)  # local, em disco — não é a requisição que FR-012 proíbe adiantar

    try:
        # Falha imediata se não autenticado, antes de qualquer chamada à rede (FR-012).
        try:
            client = GitHubClient(conn=conn)
        except MissingTokenError as exc:
            print(str(exc), file=sys.stderr)
            return 1

        slugs = [args.capability] if args.capability else sorted(CAPABILITIES_BY_SLUG)
        results = [collect_capability(client, conn, slug) for slug in slugs]

        for result in results:
            print(_format_summary_line(result))

        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
