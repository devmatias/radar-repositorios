"""Filtro heuristico barato (etapa 3, CLAUDE.md §4) — roda antes de qualquer
classificacao por LLM (FR-001: satisfeito por escopo, nenhum modulo desta
feature chama LLM).

Ordem deliberada, do mais barato ao mais caro: arquivado/defasado/licenca
(so metadados ja coletados, zero chamada de rede) -> fork (1-2 chamadas) ->
README ausente (1 chamada) — cada criterio so roda se o anterior nao descartou.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import requests

from radar.enrich import select_readme
from radar.github import GitHubClient, compare_commits, get_repo, get_root_contents
from radar.store import RepoMetadata

STALE_AFTER_DAYS = 365  # FR-003: "mais de 12 meses"

_BLOCKED_LICENSE_PREFIXES = ("AGPL",)
_BLOCKED_LICENSE_EXACT = frozenset({"BUSL-1.1", "SSPL-1.0"})
_BLOCKED_LICENSE_SEGMENT = "NC"  # ex.: CC-BY-NC-4.0 — "NC" aparece como segmento, nao como sufixo


def is_stale(pushed_at: str | None) -> bool:
    """FR-003 — sem push ha mais de 12 meses. pushed_at ausente nunca e
    considerado defasado (nao ha evidencia para afirmar isso)."""
    if not pushed_at:
        return False
    pushed = datetime.strptime(pushed_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    return (datetime.now(UTC) - pushed) > timedelta(days=STALE_AFTER_DAYS)


def is_license_blocked(license_spdx: str | None) -> bool:
    """FR-004 — lista fechada de codigos SPDX (research.md §3). Licenca
    desconhecida (None/NOASSERTION) NAO e bloqueada aqui — Assumptions do
    spec.md: fica para julgamento humano/LLM no scoring (feature 003)."""
    if not license_spdx or license_spdx == "NOASSERTION":
        return False
    return (
        any(license_spdx.startswith(prefix) for prefix in _BLOCKED_LICENSE_PREFIXES)
        or license_spdx in _BLOCKED_LICENSE_EXACT
        or _BLOCKED_LICENSE_SEGMENT in license_spdx.split("-")
    )


def _is_fork_without_own_commits(client: GitHubClient, repo: RepoMetadata, detail: dict) -> bool:
    """FR-006 — fork sem nenhum commit proprio alem do herdado do original.
    Sem evidencia (parent ausente, compare falha) NAO descarta — spec.md Edge
    Cases: 'nao descarta por suposicao'."""
    if not detail.get("fork"):
        return False

    parent = detail.get("parent") or {}
    parent_full_name = parent.get("full_name")
    parent_branch = parent.get("default_branch")
    default_branch = detail.get("default_branch")
    if not (parent_full_name and parent_branch and default_branch):
        return False

    parent_owner = parent_full_name.split("/")[0]
    basehead = f"{parent_owner}:{parent_branch}...{repo.owner}:{default_branch}"
    try:
        comparison = compare_commits(client, repo.owner, repo.name, basehead)
    except requests.HTTPError:
        return False

    return comparison.get("ahead_by") == 0


@dataclass(frozen=True)
class ScreeningOutcome:
    """Resultado de `screen_repository`. `contents` carrega a listagem de
    `get_root_contents` quando ela chegou a ser buscada (research.md §1) —
    `enrich.py` a reaproveita em vez de buscar de novo."""

    status: str
    reason: str | None
    contents: list[dict] | None


def screen_repository(client: GitHubClient, repo: RepoMetadata) -> ScreeningOutcome:
    """Aplica os cinco criterios de descarte (FR-002 a FR-006) e retorna o
    resultado com motivo (FR-007)."""
    if repo.archived:
        return ScreeningOutcome("descartado", "arquivado", None)
    if is_stale(repo.pushed_at):
        return ScreeningOutcome("descartado", "sem_atividade_recente", None)
    if is_license_blocked(repo.license_spdx):
        return ScreeningOutcome("descartado", "licenca_incompativel", None)

    detail = get_repo(client, repo.owner, repo.name)
    if _is_fork_without_own_commits(client, repo, detail):
        return ScreeningOutcome("descartado", "fork_sem_contribuicao_propria", None)

    contents = get_root_contents(client, repo.owner, repo.name)
    if select_readme(contents) is None:
        return ScreeningOutcome("descartado", "sem_readme", contents)

    return ScreeningOutcome("sobrevivente", None, contents)
