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
"""
# Nota: http_cache nao esta em data-model.md ainda — adicionada durante a
# implementacao de US3 para viabilizar cache condicional persistente entre
# execucoes (FR-008, research.md §3). Mesma pendencia de T027: propagar para
# CLAUDE.md §7 depois de validado na pratica.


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


def get_cached_response(conn: sqlite3.Connection, cache_key: str) -> tuple[str, dict] | None:
    """Retorna (etag, corpo) do cache persistente, se existir (FR-008)."""
    row = conn.execute(
        "SELECT etag, response_json FROM http_cache WHERE cache_key = ?", (cache_key,)
    ).fetchone()
    if row is None:
        return None
    etag, response_json = row
    return etag, json.loads(response_json)


def save_cached_response(
    conn: sqlite3.Connection, cache_key: str, etag: str, response_body: dict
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
