"""Orquestracao da coleta de uma capacidade: busca -> persistencia -> resultado.

Nunca levanta excecao para falha de busca/rede — sempre retorna um resultado
com status explicito (FR-009), para o chamador nunca precisar tratar duas
formas diferentes de "essa capacidade nao rendeu nada" (Clarifications,
sessao 2026-07-28).
"""

from __future__ import annotations

import sqlite3

from radar.capabilities import get_capability
from radar.github import GitHubClient, search_repositories
from radar.store import RepoMetadata, finish_collection_run, link_repo_capability, upsert_repo
from radar.store import start_collection_run as _start_run


def collect_capability(
    client: GitHubClient, conn: sqlite3.Connection, capability_slug: str
) -> dict:
    """Roda a coleta de uma capacidade inteira. Retorna sempre um dict com
    'capability_slug', 'status' ('ok'|'falhou'), e 'candidates_found' ou
    'error_message' conforme o status (FR-011)."""
    capability = get_capability(capability_slug)
    run_id = _start_run(conn, capability_slug)

    try:
        found: dict[tuple[str, str], RepoMetadata] = {}
        for term in capability.search_terms:
            for repo in search_repositories(client, term):
                found[(repo.owner, repo.name)] = repo

        for repo in found.values():
            repo_id = upsert_repo(conn, repo)
            link_repo_capability(conn, repo_id, capability_slug)

        finish_collection_run(conn, run_id, status="ok", candidates_found=len(found))
        return {
            "capability_slug": capability_slug,
            "status": "ok",
            "candidates_found": len(found),
        }
    except Exception as exc:  # noqa: BLE001 — fronteira deliberada de resiliencia, FR-009
        finish_collection_run(conn, run_id, status="falhou", error_message=str(exc))
        return {
            "capability_slug": capability_slug,
            "status": "falhou",
            "error_message": str(exc),
        }
