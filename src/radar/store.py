"""Persistencia SQLite: repos, repo_capabilities, collection_runs.

Schema replicado de specs/001-coleta-github/data-model.md — nao alterar aqui
sem atualizar o data model primeiro (constituicao, Principio I).
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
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
"""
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
