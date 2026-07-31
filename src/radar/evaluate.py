"""CLI de avaliação — contrato em specs/003-avaliacao/contracts/cli.md.

Uso: python -m radar.evaluate [--capability <slug>] [--db <caminho>]
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime

from dotenv import load_dotenv

from radar.capabilities import CAPABILITIES_BY_SLUG
from radar.classify import RepoCandidate, RepoClassification, candidate_content_size, classify_batch
from radar.llm import (
    MAX_BATCH_CHARS,
    FallbackExhaustedError,
    LLMClient,
    MissingLLMKeyError,
    chunk_by_size,
)
from radar.score import score_batch
from radar.store import (
    connect,
    get_calibration_context,
    get_latest_evaluation,
    get_survivors,
    save_evaluation,
)

DEFAULT_DB_PATH = "data/radar.db"

_DECISION_ORDER = ("adotar", "observar", "rejeitar")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="radar.evaluate")
    parser.add_argument(
        "--capability",
        choices=sorted(CAPABILITIES_BY_SLUG),
        default=None,
        help="avalia só os sobreviventes desta capacidade; sem esta opção, avalia todos",
    )
    parser.add_argument(
        "--db",
        default=DEFAULT_DB_PATH,
        help=f"caminho do banco SQLite (default: {DEFAULT_DB_PATH})",
    )
    return parser


def _to_candidate(repo_id: int, repo, enriched) -> RepoCandidate:
    return RepoCandidate(
        repo_id=repo_id,
        owner=repo.owner,
        name=repo.name,
        description=repo.description,
        license_spdx=repo.license_spdx,
        stars=repo.stars,
        forks=repo.forks,
        pushed_at=repo.pushed_at,
        readme_text=enriched.readme_text if enriched else None,
        license_text=enriched.license_text if enriched else None,
        manifest_text=enriched.manifest_text if enriched else None,
    )


def _is_evaluation_current(repo, previous) -> bool:
    """FR-010: 'adotar' vigente enquanto não expirar; 'observar'/'rejeitar' vigente enquanto os
    sinais relevantes (pushed_at/archived/license) não mudarem desde a última avaliação."""
    if previous is None:
        return False
    if previous.decision == "adotar":
        if not previous.expires_at:
            return False
        expires = datetime.strptime(previous.expires_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        return datetime.now(UTC) < expires
    return (
        previous.pushed_at_snapshot == repo.pushed_at
        and previous.archived_snapshot == repo.archived
        and previous.license_snapshot == repo.license_spdx
    )


def _run_capability_or_all(
    conn, client: LLMClient, capability_slug: str | None
) -> dict[str, list[str]]:
    """Roda a avaliação para o escopo pedido. Retorna capacidade -> lista de resultados
    ('adotar'|'observar'|'rejeitar'|'ja_avaliado'|'pendente'), usada para montar o resumo."""
    survivors = get_survivors(conn, capability_slug)
    candidates = {
        repo_id: (_to_candidate(repo_id, repo, enriched), repo)
        for repo_id, repo, enriched in survivors
    }

    outcomes: dict[str, list[str]] = {}
    if not candidates:
        return outcomes

    # Classificação sempre roda para os sobreviventes em escopo — FR-010 ("não reavaliar") se
    # aplica à decisão/score, não à classificação em si (mais barata, categorização).
    # Dividido em lotes menores (MAX_BATCH_CHARS): um lote com todos os sobreviventes de uma vez
    # pode ultrapassar tanto a cota de entrada do Gemini quanto o contexto do fallback — achado ao
    # rodar contra dados reais (llm.py, 2026-07-30). Falha isolada de um lote não derruba os
    # demais — cada lote falho vira "pendente" só para seus próprios repositórios.
    classifications: dict[int, RepoClassification] = {}
    all_candidates = [c for c, _ in candidates.values()]
    for chunk in chunk_by_size(all_candidates, candidate_content_size, MAX_BATCH_CHARS):
        try:
            classifications.update(classify_batch(client, chunk))
        except FallbackExhaustedError:
            slug = capability_slug or "total"
            outcomes.setdefault(slug, []).extend(["pendente"] * len(chunk))

    to_score: list[tuple[RepoCandidate, str, RepoClassification]] = []
    calibration_cache: dict[str, list[tuple[str, str]]] = {}
    for repo_id, (candidate, repo) in candidates.items():
        classification = classifications.get(repo_id)
        if classification is None:
            continue
        for assigned_capability in classification.capabilities:
            previous = get_latest_evaluation(conn, repo_id, assigned_capability)
            if _is_evaluation_current(repo, previous):
                outcomes.setdefault(assigned_capability, []).append("ja_avaliado")
                continue
            if assigned_capability not in calibration_cache:
                calibration_cache[assigned_capability] = get_calibration_context(
                    conn, assigned_capability
                )
            to_score.append((candidate, assigned_capability, classification))

    if not to_score:
        return outcomes

    # Mesmo raciocínio da classificação: divide em lotes para não ultrapassar o limite de
    # contexto de nenhum dos dois provedores (llm.MAX_BATCH_CHARS). Um lote que falha
    # simplesmente não contribui entradas a `scores` — o reconciliamento abaixo já trata
    # qualquer par ausente como "pendente" (evita contar a mesma falha duas vezes).
    def _score_item_size(item: tuple[RepoCandidate, str, RepoClassification]) -> int:
        candidate, _cap, classification = item
        return len(candidate.license_text or "") + len(classification.summary or "")

    scores: dict[tuple[int, str], object] = {}
    for chunk in chunk_by_size(to_score, _score_item_size, MAX_BATCH_CHARS):
        try:
            scores.update(score_batch(client, chunk, calibration_cache))
        except FallbackExhaustedError:
            pass

    for candidate, cap, _classification in to_score:
        result = scores.get((candidate.repo_id, cap))
        if result is None:
            outcomes.setdefault(cap, []).append("pendente")
            continue
        save_evaluation(
            conn,
            candidate.repo_id,
            cap,
            decision=result.decision,
            reason=result.reason,
            tech_notes=result.tech_notes,
            business_notes=result.business_notes,
            blockers=result.blockers,
            pushed_at_snapshot=candidate.pushed_at,
            # sempre False: get_survivors só retorna screening_results.status = 'sobrevivente',
            # e um repositório arquivado já foi descartado antes de chegar aqui (002-triagem)
            archived_snapshot=False,
            license_snapshot=candidate.license_spdx,
        )
        outcomes.setdefault(cap, []).append(result.decision)

    return outcomes


def _format_summary_line(slug: str, results: list[str]) -> str:
    counts = {decision: results.count(decision) for decision in _DECISION_ORDER}
    ja_avaliados = results.count("ja_avaliado")
    pendentes = results.count("pendente")
    return (
        f"{slug}: {counts['adotar']} adotar, {counts['observar']} observar, "
        f"{counts['rejeitar']} rejeitar, {ja_avaliados} ja_avaliados, {pendentes} pendentes"
    )


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    args = _build_parser().parse_args(argv)
    conn = connect(args.db)

    try:
        try:
            client = LLMClient()
        except MissingLLMKeyError as exc:
            print(str(exc), file=sys.stderr)
            return 1

        outcomes = _run_capability_or_all(conn, client, args.capability)
        for slug in sorted(outcomes):
            print(_format_summary_line(slug, outcomes[slug]))

        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
