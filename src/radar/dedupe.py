"""Deduplicação pré-publicação (etapa 7, CLAUDE.md §4): consolida forks confirmados do mesmo
upstream, e sinaliza (sem mesclar) repositórios que parecem ser o mesmo software sem uma relação
de fork verificável.

Relação de fork é propriedade do repositório, não da capacidade — quem chama esta função MUST
passar o universo completo de repositórios avaliados, não um subconjunto filtrado por capacidade
(research.md §2, achado do /speckit-analyze).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from radar.github import GitHubClient, get_repo
from radar.store import PublicationRepo


@dataclass(frozen=True)
class ForkGroup:
    """Um grupo de repositórios consolidados: `winner_repo_id` é o único que segue para
    publicação; `superseded_repo_ids` não geram ficha própria (FR-002)."""

    winner_repo_id: int
    superseded_repo_ids: list[int]


def _pick_winner(repos: list[PublicationRepo]) -> PublicationRepo:
    """Maior sinal vence: estrelas desc, `pushed_at` desc, `repo_id` asc — coletado primeiro
    desempata por último (FR-002)."""
    return max(repos, key=lambda r: (r.stars or 0, r.pushed_at or "", -r.repo_id))


def group_confirmed_forks(
    client: GitHubClient, publication_repos: list[PublicationRepo]
) -> tuple[list[ForkGroup], set[int]]:
    """Chama `get_repo` uma vez por repositório (research.md §2); agrupa por `parent.full_name`,
    resolvendo cadeias transitivas (A é fork de B, que é fork de C) até o vencedor final. Falha
    isolada ao consultar um repositório específico não interrompe o agrupamento dos demais —
    tratado como sem relação confirmável (spec.md Edge Cases: nunca deduplica por suposição).

    Retorna (grupos confirmados, ids que não entraram em nenhum grupo — usado por
    `flag_suspected_duplicates`)."""
    by_full_name = {f"{repo.owner}/{repo.name}": repo for repo in publication_repos}
    parent_of: dict[int, str | None] = {}

    for repo in publication_repos:
        try:
            detail = get_repo(client, repo.owner, repo.name)
        except Exception:  # noqa: BLE001 — fronteira deliberada de resiliencia, quickstart Cenário 6
            parent_of[repo.repo_id] = None
            continue
        if detail.get("fork"):
            parent = detail.get("parent") or {}
            parent_of[repo.repo_id] = parent.get("full_name")
        else:
            parent_of[repo.repo_id] = None

    superseded_by: dict[int, int] = {}
    for repo in publication_repos:
        parent_full_name = parent_of.get(repo.repo_id)
        if not parent_full_name:
            continue
        parent_repo = by_full_name.get(parent_full_name)
        if parent_repo is None:
            continue  # pai nao esta no conjunto avaliado -- nada para deduplicar
        winner = _pick_winner([repo, parent_repo])
        loser = parent_repo if winner.repo_id == repo.repo_id else repo
        superseded_by[loser.repo_id] = winner.repo_id

    def _final_winner(repo_id: int, seen: frozenset[int]) -> int:
        if repo_id in seen:
            return repo_id  # guarda contra ciclo (nao deveria acontecer com dados reais)
        next_id = superseded_by.get(repo_id)
        if next_id is None:
            return repo_id
        return _final_winner(next_id, seen | {repo_id})

    groups_by_winner: dict[int, set[int]] = {}
    grouped_ids: set[int] = set()
    for loser_id in superseded_by:
        final_id = _final_winner(loser_id, frozenset())
        if final_id == loser_id:
            continue
        groups_by_winner.setdefault(final_id, set()).add(loser_id)
        grouped_ids.add(loser_id)
        grouped_ids.add(final_id)

    groups = [
        ForkGroup(winner_repo_id=winner_id, superseded_repo_ids=sorted(superseded_ids))
        for winner_id, superseded_ids in groups_by_winner.items()
    ]
    ungrouped_ids = {repo.repo_id for repo in publication_repos} - grouped_ids
    return groups, ungrouped_ids


def _normalize_name(name: str) -> str:
    return re.sub(r"[-_.]+", "", name.lower())


def flag_suspected_duplicates(
    publication_repos: list[PublicationRepo], ungrouped_repo_ids: set[int]
) -> dict[int, list[int]]:
    """Entre os repositórios **fora** de qualquer `ForkGroup` confirmado, sinaliza pares com nome
    normalizado idêntico (research.md §3) — nunca consome API nova, nunca mescla (FR-003).
    Retorna repo_id -> lista de repo_ids suspeitos de serem o mesmo software."""
    candidates = [repo for repo in publication_repos if repo.repo_id in ungrouped_repo_ids]
    by_normalized_name: dict[str, list[PublicationRepo]] = {}
    for repo in candidates:
        by_normalized_name.setdefault(_normalize_name(repo.name), []).append(repo)

    flagged: dict[int, list[int]] = {}
    for group in by_normalized_name.values():
        if len(group) < 2:
            continue
        for repo in group:
            others = [other.repo_id for other in group if other.repo_id != repo.repo_id]
            flagged[repo.repo_id] = others
    return flagged
