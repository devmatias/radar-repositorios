"""Integration test — Cenário 2 de specs/001-coleta-github/quickstart.md:
coleta completa registra tentativa para as 12 capacidades."""

from __future__ import annotations

import re
import sqlite3

import responses

from radar.capabilities import CAPABILITIES_BY_SLUG
from radar.collect import main

FAKE_SEARCH_RESPONSE = {
    "total_count": 1,
    "incomplete_results": False,
    "items": [
        {
            "owner": {"login": "acme"},
            "name": "generic-repo",
            "html_url": "https://github.com/acme/generic-repo",
            "description": "repo generico para teste",
            "language": "Python",
            "license": {"spdx_id": "MIT"},
            "stargazers_count": 10,
            "forks_count": 1,
            "open_issues_count": 0,
            "archived": False,
            "pushed_at": "2026-07-01T00:00:00Z",
        }
    ],
}


@responses.activate
def test_full_run_registers_collection_run_for_all_twelve(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    responses.add(
        responses.GET,
        re.compile(r"https://api\.github\.com/search/repositories"),
        json=FAKE_SEARCH_RESPONSE,
        status=200,
    )

    db_path = tmp_path / "test.db"
    exit_code = main(["--db", str(db_path)])
    assert exit_code == 0

    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            "SELECT capability_slug, status, finished_at FROM collection_runs"
        ).fetchall()

        slugs_with_run = {row[0] for row in rows}
        assert slugs_with_run == set(CAPABILITIES_BY_SLUG), "faltou tentativa p/ alguma capacidade"

        for _slug, status, finished_at in rows:
            assert status in ("ok", "falhou")
            assert finished_at, "collection_runs.finished_at nunca deve ficar vazio ao final"
    finally:
        conn.close()
