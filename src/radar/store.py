"""Persistencia SQLite: repos, repo_capabilities, collection_runs.

Schema replicado de specs/001-coleta-github/data-model.md — nao alterar aqui
sem atualizar o data model primeiro (constituicao, Principio I).
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS repos (
    id INTEGER PRIMARY KEY,
    owner TEXT NOT NULL,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    description TEXT,
    language TEXT,
    license_spdx TEXT,
    stars INTEGER,
    forks INTEGER,
    contributors INTEGER,
    open_issues INTEGER,
    archived BOOLEAN NOT NULL DEFAULT 0,
    pushed_at TEXT,
    collected_at TEXT NOT NULL,
    UNIQUE (owner, name)
);

CREATE TABLE IF NOT EXISTS repo_capabilities (
    repo_id INTEGER NOT NULL REFERENCES repos(id),
    capability_slug TEXT NOT NULL,
    found_at TEXT NOT NULL,
    PRIMARY KEY (repo_id, capability_slug)
);

CREATE TABLE IF NOT EXISTS collection_runs (
    id INTEGER PRIMARY KEY,
    capability_slug TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL CHECK(status IN ('ok', 'falhou')),
    candidates_found INTEGER,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS http_cache (
    cache_key TEXT PRIMARY KEY,
    etag TEXT NOT NULL,
    response_json TEXT NOT NULL,
    cached_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS screening_results (
    repo_id INTEGER PRIMARY KEY REFERENCES repos(id),
    status TEXT NOT NULL CHECK(status IN ('sobrevivente', 'descartado')),
    reason TEXT,
    screened_at TEXT NOT NULL,
    pushed_at_snapshot TEXT,
    archived_snapshot BOOLEAN,
    license_snapshot TEXT
);

CREATE TABLE IF NOT EXISTS enriched_content (
    repo_id INTEGER PRIMARY KEY REFERENCES repos(id),
    readme_present BOOLEAN NOT NULL,
    readme_text TEXT,
    license_present BOOLEAN NOT NULL,
    license_text TEXT,
    manifest_filename TEXT,
    manifest_present BOOLEAN NOT NULL,
    manifest_text TEXT,
    enriched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evaluations (
    id INTEGER PRIMARY KEY,
    repo_id INTEGER NOT NULL REFERENCES repos(id),
    capability_slug TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('adotar', 'observar', 'rejeitar')),
    reason TEXT NOT NULL,
    tech_notes TEXT,
    business_notes TEXT,
    blockers TEXT,
    evaluated_at TEXT NOT NULL,
    expires_at TEXT,
    pushed_at_snapshot TEXT,
    archived_snapshot BOOLEAN,
    license_snapshot TEXT
);
"""
# evaluations e append-only (003-avaliacao): id autoincremento, sem UNIQUE(repo_id,
# capability_slug) de proposito -- cada reavaliacao insere uma linha nova, nunca sobrescreve, para
# preservar historico (calibracao, Principio V). Ver data-model.md daquela feature.
# Nota: http_cache nao esta em data-model.md de 001 — adicionada durante a
# implementacao de US3 daquela feature para viabilizar cache condicional
# persistente entre execucoes (FR-008, research.md §3 de 001). screening_results
# e enriched_content sao de 002-triagem (data-model.md).


@dataclass(frozen=True)
class RepoMetadata:
    """Metadados de um repositorio ja mapeados para o schema de `repos` (FR-002)."""

    owner: str
    name: str
    url: str
    description: str | None
    language: str | None
    license_spdx: str | None
    stars: int | None
    forks: int | None
    contributors: int | None
    open_issues: int | None
    archived: bool
    pushed_at: str | None


def connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def upsert_repo(conn: sqlite3.Connection, repo: RepoMetadata) -> int:
    """Insere ou atualiza um repositorio por (owner, name); sempre redefine
    collected_at (FR-003) — dado desatualizado nunca fica com data antiga."""
    collected_at = _now_iso()
    conn.execute(
        """
        INSERT INTO repos (
            owner, name, url, description, language, license_spdx,
            stars, forks, contributors, open_issues, archived, pushed_at, collected_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (owner, name) DO UPDATE SET
            url = excluded.url,
            description = excluded.description,
            language = excluded.language,
            license_spdx = excluded.license_spdx,
            stars = excluded.stars,
            forks = excluded.forks,
            contributors = excluded.contributors,
            open_issues = excluded.open_issues,
            archived = excluded.archived,
            pushed_at = excluded.pushed_at,
            collected_at = excluded.collected_at
        """,
        (
            repo.owner,
            repo.name,
            repo.url,
            repo.description,
            repo.language,
            repo.license_spdx,
            repo.stars,
            repo.forks,
            repo.contributors,
            repo.open_issues,
            repo.archived,
            repo.pushed_at,
            collected_at,
        ),
    )
    conn.commit()
    row = conn.execute(
        "SELECT id FROM repos WHERE owner = ? AND name = ?", (repo.owner, repo.name)
    ).fetchone()
    return row[0]


def link_repo_capability(conn: sqlite3.Connection, repo_id: int, capability_slug: str) -> None:
    """Associa um repositorio a uma capacidade (FR-004). Idempotente: repetir
    a mesma associacao nao cria linha duplicada (chave primaria composta)."""
    conn.execute(
        """
        INSERT INTO repo_capabilities (repo_id, capability_slug, found_at)
        VALUES (?, ?, ?)
        ON CONFLICT (repo_id, capability_slug) DO NOTHING
        """,
        (repo_id, capability_slug, _now_iso()),
    )
    conn.commit()


def start_collection_run(conn: sqlite3.Connection, capability_slug: str) -> int:
    cur = conn.execute(
        "INSERT INTO collection_runs (capability_slug, started_at, status) VALUES (?, ?, ?)",
        (capability_slug, _now_iso(), "ok"),
    )
    conn.commit()
    return cur.lastrowid


def finish_collection_run(
    conn: sqlite3.Connection,
    run_id: int,
    *,
    status: str,
    candidates_found: int | None = None,
    error_message: str | None = None,
) -> None:
    if status not in ("ok", "falhou"):
        raise ValueError(f"status invalido: {status!r} (esperado 'ok' ou 'falhou')")
    conn.execute(
        """
        UPDATE collection_runs
        SET finished_at = ?, status = ?, candidates_found = ?, error_message = ?
        WHERE id = ?
        """,
        (_now_iso(), status, candidates_found, error_message, run_id),
    )
    conn.commit()


def get_cached_response(conn: sqlite3.Connection, cache_key: str) -> tuple[str, dict | list] | None:
    """Retorna (etag, corpo) do cache persistente, se existir (FR-008)."""
    row = conn.execute(
        "SELECT etag, response_json FROM http_cache WHERE cache_key = ?", (cache_key,)
    ).fetchone()
    if row is None:
        return None
    etag, response_json = row
    return etag, json.loads(response_json)


def save_cached_response(
    conn: sqlite3.Connection, cache_key: str, etag: str, response_body: dict | list
) -> None:
    conn.execute(
        """
        INSERT INTO http_cache (cache_key, etag, response_json, cached_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT (cache_key) DO UPDATE SET
            etag = excluded.etag,
            response_json = excluded.response_json,
            cached_at = excluded.cached_at
        """,
        (cache_key, etag, json.dumps(response_body), _now_iso()),
    )
    conn.commit()


@dataclass(frozen=True)
class ScreeningResult:
    """Resultado da triagem de um repositorio (data-model.md, 002-triagem)."""

    status: str
    reason: str | None
    screened_at: str
    pushed_at_snapshot: str | None
    archived_snapshot: bool | None
    license_snapshot: str | None


@dataclass(frozen=True)
class EnrichedContent:
    """Conteudo obtido para um repositorio sobrevivente (data-model.md, 002-triagem)."""

    readme_present: bool
    readme_text: str | None
    license_present: bool
    license_text: str | None
    manifest_filename: str | None
    manifest_present: bool
    manifest_text: str | None
    enriched_at: str


def save_screening_result(
    conn: sqlite3.Connection,
    repo_id: int,
    *,
    status: str,
    reason: str | None,
    pushed_at_snapshot: str | None,
    archived_snapshot: bool | None,
    license_snapshot: str | None,
) -> None:
    """Grava o resultado da triagem, sobrescrevendo por repo_id (FR-007, FR-012, FR-013)."""
    if status not in ("sobrevivente", "descartado"):
        raise ValueError(f"status invalido: {status!r} (esperado 'sobrevivente' ou 'descartado')")
    conn.execute(
        """
        INSERT INTO screening_results (
            repo_id, status, reason, screened_at,
            pushed_at_snapshot, archived_snapshot, license_snapshot
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (repo_id) DO UPDATE SET
            status = excluded.status,
            reason = excluded.reason,
            screened_at = excluded.screened_at,
            pushed_at_snapshot = excluded.pushed_at_snapshot,
            archived_snapshot = excluded.archived_snapshot,
            license_snapshot = excluded.license_snapshot
        """,
        (
            repo_id,
            status,
            reason,
            _now_iso(),
            pushed_at_snapshot,
            archived_snapshot,
            license_snapshot,
        ),
    )
    conn.commit()


def get_screening_result(conn: sqlite3.Connection, repo_id: int) -> ScreeningResult | None:
    row = conn.execute(
        """
        SELECT status, reason, screened_at, pushed_at_snapshot, archived_snapshot, license_snapshot
        FROM screening_results WHERE repo_id = ?
        """,
        (repo_id,),
    ).fetchone()
    if row is None:
        return None
    return ScreeningResult(*row)


def save_enriched_content(
    conn: sqlite3.Connection,
    repo_id: int,
    *,
    readme_present: bool,
    readme_text: str | None,
    license_present: bool,
    license_text: str | None,
    manifest_filename: str | None,
    manifest_present: bool,
    manifest_text: str | None,
) -> None:
    """Grava o conteudo enriquecido, sobrescrevendo por repo_id (FR-008, FR-009)."""
    conn.execute(
        """
        INSERT INTO enriched_content (
            repo_id, readme_present, readme_text, license_present, license_text,
            manifest_filename, manifest_present, manifest_text, enriched_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (repo_id) DO UPDATE SET
            readme_present = excluded.readme_present,
            readme_text = excluded.readme_text,
            license_present = excluded.license_present,
            license_text = excluded.license_text,
            manifest_filename = excluded.manifest_filename,
            manifest_present = excluded.manifest_present,
            manifest_text = excluded.manifest_text,
            enriched_at = excluded.enriched_at
        """,
        (
            repo_id,
            readme_present,
            readme_text,
            license_present,
            license_text,
            manifest_filename,
            manifest_present,
            manifest_text,
            _now_iso(),
        ),
    )
    conn.commit()


_REPO_COLUMNS = (
    "id, owner, name, url, description, language, license_spdx, "
    "stars, forks, contributors, open_issues, archived, pushed_at"
)


def get_repos_for_triage(
    conn: sqlite3.Connection, capability_slug: str | None = None
) -> list[tuple[int, RepoMetadata]]:
    """Repositorios ja coletados (001-coleta-github), opcionalmente filtrados por
    capacidade. Um repositorio associado a mais de uma capacidade aparece uma vez
    por capacidade quando `capability_slug` filtra, ou uma unica vez quando `None`
    (contrato de CLI, 002-triagem: contagem por capacidade quando pedida)."""
    if capability_slug is not None:
        rows = conn.execute(
            f"""
            SELECT {_REPO_COLUMNS} FROM repos r
            JOIN repo_capabilities rc ON rc.repo_id = r.id
            WHERE rc.capability_slug = ?
            ORDER BY r.id
            """,
            (capability_slug,),
        ).fetchall()
    else:
        rows = conn.execute(f"SELECT {_REPO_COLUMNS} FROM repos ORDER BY id").fetchall()

    return [(row[0], RepoMetadata(*row[1:])) for row in rows]


def get_survivors(
    conn: sqlite3.Connection, capability_slug: str | None = None
) -> list[tuple[int, RepoMetadata, EnrichedContent | None]]:
    """Repositórios sobreviventes da triagem (002-triagem), com o conteúdo enriquecido
    correspondente, para a capacidade indicada ou para todos quando `None`. `screening_results`
    é uma linha por repositório (não por par repo+capacidade) — o filtro de capacidade vem só de
    `repo_capabilities`."""
    if capability_slug is not None:
        rows = conn.execute(
            f"""
            SELECT {_REPO_COLUMNS} FROM repos r
            JOIN repo_capabilities rc ON rc.repo_id = r.id
            JOIN screening_results s ON s.repo_id = r.id
            WHERE rc.capability_slug = ? AND s.status = 'sobrevivente'
            ORDER BY r.id
            """,
            (capability_slug,),
        ).fetchall()
    else:
        rows = conn.execute(
            f"""
            SELECT {_REPO_COLUMNS} FROM repos r
            JOIN screening_results s ON s.repo_id = r.id
            WHERE s.status = 'sobrevivente'
            ORDER BY r.id
            """
        ).fetchall()

    result = []
    for row in rows:
        repo_id = row[0]
        repo = RepoMetadata(*row[1:])
        result.append((repo_id, repo, get_enriched_content(conn, repo_id)))
    return result


def get_enriched_content(conn: sqlite3.Connection, repo_id: int) -> EnrichedContent | None:
    row = conn.execute(
        """
        SELECT readme_present, readme_text, license_present, license_text,
               manifest_filename, manifest_present, manifest_text, enriched_at
        FROM enriched_content WHERE repo_id = ?
        """,
        (repo_id,),
    ).fetchone()
    if row is None:
        return None
    return EnrichedContent(*row)


@dataclass(frozen=True)
class Evaluation:
    """Uma avaliação registrada (003-avaliacao, data-model.md). `evaluations` é append-only —
    esta dataclass representa uma linha específica, não "o estado atual" de um par."""

    decision: str
    reason: str
    tech_notes: str | None
    business_notes: str | None
    blockers: str | None
    evaluated_at: str
    expires_at: str | None
    pushed_at_snapshot: str | None
    archived_snapshot: bool | None
    license_snapshot: str | None


_EVALUATION_EXPIRY_DAYS = 90


def save_evaluation(
    conn: sqlite3.Connection,
    repo_id: int,
    capability_slug: str,
    *,
    decision: str,
    reason: str,
    tech_notes: str | None = None,
    business_notes: str | None = None,
    blockers: str | None = None,
    pushed_at_snapshot: str | None = None,
    archived_snapshot: bool | None = None,
    license_snapshot: str | None = None,
) -> None:
    """Insere uma nova avaliação (nunca sobrescreve — histórico é o ponto, FR-009/Princípio V).
    `expires_at` só é definido quando `decision == 'adotar'` (FR-008, CLAUDE.md §6: 90 dias)."""
    if decision not in ("adotar", "observar", "rejeitar"):
        raise ValueError(f"decision invalida: {decision!r}")
    evaluated_at = _now_iso()
    expires_at = None
    if decision == "adotar":
        expiry = datetime.now(UTC) + timedelta(days=_EVALUATION_EXPIRY_DAYS)
        expires_at = expiry.strftime("%Y-%m-%dT%H:%M:%SZ")
    conn.execute(
        """
        INSERT INTO evaluations (
            repo_id, capability_slug, decision, reason, tech_notes, business_notes, blockers,
            evaluated_at, expires_at, pushed_at_snapshot, archived_snapshot, license_snapshot
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            repo_id,
            capability_slug,
            decision,
            reason,
            tech_notes,
            business_notes,
            blockers,
            evaluated_at,
            expires_at,
            pushed_at_snapshot,
            archived_snapshot,
            license_snapshot,
        ),
    )
    conn.commit()


def get_latest_evaluation(
    conn: sqlite3.Connection, repo_id: int, capability_slug: str
) -> Evaluation | None:
    """Última avaliação (por `evaluated_at`) para este par — usada para decidir se FR-010 (pular
    reavaliação) se aplica. `None` se o par nunca foi avaliado."""
    row = conn.execute(
        """
        SELECT decision, reason, tech_notes, business_notes, blockers, evaluated_at, expires_at,
               pushed_at_snapshot, archived_snapshot, license_snapshot
        FROM evaluations
        WHERE repo_id = ? AND capability_slug = ?
        ORDER BY evaluated_at DESC, id DESC
        LIMIT 1
        """,
        (repo_id, capability_slug),
    ).fetchone()
    if row is None:
        return None
    return Evaluation(*row)


def get_calibration_context(
    conn: sqlite3.Connection, capability_slug: str, limit: int = 10
) -> list[tuple[str, str]]:
    """Decisões e motivos das avaliações mais recentes já registradas **para a capacidade**,
    entre repositórios diferentes (Princípio V) — distinto de `get_latest_evaluation`, que é por
    repositório. Usado como contexto de calibração ao pontuar um novo candidato (FR-009)."""
    rows = conn.execute(
        """
        SELECT decision, reason FROM evaluations
        WHERE capability_slug = ?
        ORDER BY evaluated_at DESC, id DESC
        LIMIT ?
        """,
        (capability_slug, limit),
    ).fetchall()
    return [(row[0], row[1]) for row in rows]


def get_current_evaluations(conn: sqlite3.Connection) -> list[tuple[int, str, Evaluation]]:
    """Avaliação vigente (maior `evaluated_at`) para **todos** os pares (repo_id,
    capability_slug) que já têm ao menos uma avaliação — distinto de `get_latest_evaluation`,
    que resolve um par específico. Usado por 004-curadoria para saber o que publicar."""
    # ROW_NUMBER(), nao MAX(evaluated_at)+JOIN: evaluated_at so tem precisao de segundo
    # (_now_iso()), entao duas avaliacoes no mesmo segundo empatariam e o JOIN devolveria as
    # duas -- ORDER BY evaluated_at DESC, id DESC desempata de forma deterministica (mesmo
    # padrao ja usado em get_latest_evaluation).
    rows = conn.execute(
        """
        SELECT repo_id, capability_slug, decision, reason, tech_notes, business_notes,
               blockers, evaluated_at, expires_at, pushed_at_snapshot, archived_snapshot,
               license_snapshot
        FROM (
            SELECT *,
                   ROW_NUMBER() OVER (
                       PARTITION BY repo_id, capability_slug
                       ORDER BY evaluated_at DESC, id DESC
                   ) AS rn
            FROM evaluations
        )
        WHERE rn = 1
        ORDER BY repo_id, capability_slug
        """
    ).fetchall()
    return [(row[0], row[1], Evaluation(*row[2:])) for row in rows]


@dataclass(frozen=True)
class PublicationRepo:
    """Campos de `repos` necessários para a ficha e o desempate de dedup (004-curadoria,
    data-model.md) — inclui `collected_at`, que `RepoMetadata`/`_REPO_COLUMNS` excluem de
    propósito (ver upsert_repo)."""

    repo_id: int
    owner: str
    name: str
    url: str
    license_spdx: str | None
    stars: int | None
    pushed_at: str | None
    collected_at: str


def get_repo_for_publication(conn: sqlite3.Connection, repo_id: int) -> PublicationRepo:
    row = conn.execute(
        """
        SELECT id, owner, name, url, license_spdx, stars, pushed_at, collected_at
        FROM repos WHERE id = ?
        """,
        (repo_id,),
    ).fetchone()
    return PublicationRepo(*row)
