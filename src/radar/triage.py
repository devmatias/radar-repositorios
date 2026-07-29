"""CLI de triagem — contrato em specs/002-triagem/contracts/cli.md.

Uso: python -m radar.triage [--capability <slug>] [--db <caminho>]
"""

from __future__ import annotations

import argparse
import sys

from dotenv import load_dotenv

from radar.capabilities import CAPABILITIES_BY_SLUG
from radar.enrich import enrich_repository
from radar.filters import screen_repository
from radar.github import GitHubClient, MissingTokenError
from radar.store import (
    connect,
    get_repos_for_triage,
    get_screening_result,
    save_enriched_content,
    save_screening_result,
)

DEFAULT_DB_PATH = "data/radar.db"

_REASON_ORDER = (
    "arquivado",
    "sem_atividade_recente",
    "licenca_incompativel",
    "sem_readme",
    "fork_sem_contribuicao_propria",
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="radar.triage")
    parser.add_argument(
        "--capability",
        choices=sorted(CAPABILITIES_BY_SLUG),
        default=None,
        help="triagem só desta capacidade; sem esta opção, roda sobre tudo que já foi coletado",
    )
    parser.add_argument(
        "--db",
        default=DEFAULT_DB_PATH,
        help=f"caminho do banco SQLite (default: {DEFAULT_DB_PATH})",
    )
    return parser


def _snapshot_unchanged(repo, previous) -> bool:
    """FR-012 — reaproveita o resultado existente quando os três sinais que
    alimentam os critérios de descarte não mudaram desde a última execução."""
    return (
        previous is not None
        and previous.pushed_at_snapshot == repo.pushed_at
        and previous.archived_snapshot == repo.archived
        and previous.license_snapshot == repo.license_spdx
    )


def _process_repo(client: GitHubClient, conn, repo_id: int, repo) -> str:
    """Roda a triagem (e, se sobrevivente, o enriquecimento) de um repositório
    e persiste o resultado. Retorna 'sobrevivente', o motivo do descarte, ou
    'pendente_erro_rede' — usado para agregar o resumo.

    Antes de qualquer chamada de rede, compara os metadados atuais contra o
    snapshot da última triagem (FR-012); só reavalia do zero contra todos os
    critérios (FR-013) quando algo relevante mudou desde então."""
    previous = get_screening_result(conn, repo_id)
    if _snapshot_unchanged(repo, previous):
        return previous.status if previous.status == "sobrevivente" else previous.reason

    try:
        outcome = screen_repository(client, repo)
    except Exception:  # noqa: BLE001 — fronteira deliberada de resiliencia, FR-014
        return "pendente_erro_rede"

    save_screening_result(
        conn,
        repo_id,
        status=outcome.status,
        reason=outcome.reason,
        pushed_at_snapshot=repo.pushed_at,
        archived_snapshot=repo.archived,
        license_snapshot=repo.license_spdx,
    )

    if outcome.status != "sobrevivente":
        return outcome.reason

    try:
        enriched = enrich_repository(client, outcome.contents)
    except Exception:  # noqa: BLE001 — fronteira deliberada de resiliencia, FR-014
        return "pendente_erro_rede"

    save_enriched_content(
        conn,
        repo_id,
        readme_present=enriched.readme_present,
        readme_text=enriched.readme_text,
        license_present=enriched.license_present,
        license_text=enriched.license_text,
        manifest_filename=enriched.manifest_filename,
        manifest_present=enriched.manifest_present,
        manifest_text=enriched.manifest_text,
    )
    return "sobrevivente"


def _format_summary_line(slug: str, outcomes: list[str]) -> str:
    survivors = sum(1 for o in outcomes if o == "sobrevivente")
    pending = sum(1 for o in outcomes if o == "pendente_erro_rede")
    by_reason = {reason: sum(1 for o in outcomes if o == reason) for reason in _REASON_ORDER}
    total_discarded = sum(by_reason.values())

    reasons_str = ", ".join(f"{reason}: {by_reason[reason]}" for reason in _REASON_ORDER)
    line = f"{slug}: {survivors} sobreviventes, {total_discarded} descartados ({reasons_str})"
    if pending:
        line += f" — {pending} pendentes por erro de rede"
    return line


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    args = _build_parser().parse_args(argv)
    conn = connect(args.db)

    try:
        try:
            client = GitHubClient(conn=conn)
        except MissingTokenError as exc:
            print(str(exc), file=sys.stderr)
            return 1

        if args.capability:
            repos = get_repos_for_triage(conn, args.capability)
            outcomes = [_process_repo(client, conn, repo_id, repo) for repo_id, repo in repos]
            print(_format_summary_line(args.capability, outcomes))
        else:
            repos = get_repos_for_triage(conn)
            outcomes = [_process_repo(client, conn, repo_id, repo) for repo_id, repo in repos]
            print(_format_summary_line("total", outcomes))

        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
