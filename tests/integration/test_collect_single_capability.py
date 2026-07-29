"""Integration test — Cenário 1 de specs/001-coleta-github/quickstart.md:
coleta de uma capacidade persiste repos + repo_capabilities com collected_at."""

from __future__ import annotations

import re
import sqlite3

import responses

from radar.collect import main

FAKE_SEARCH_RESPONSE = {
    "total_count": 1,
    "incomplete_results": False,
    "items": [
        {
            "owner": {"login": "acme"},
            "name": "speech-kit",
            "html_url": "https://github.com/acme/speech-kit",
            "description": "TTS toolkit",
            "language": "Python",
            "license": {"spdx_id": "MIT"},
            "stargazers_count": 120,
            "forks_count": 10,
            "open_issues_count": 3,
            "archived": False,
            "pushed_at": "2026-07-01T00:00:00Z",
        }
    ],
}


@responses.activate
def test_single_capability_persists_repo_and_capability_link(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    responses.add(
        responses.GET,
        re.compile(r"https://api\.github\.com/search/repositories"),
        json=FAKE_SEARCH_RESPONSE,
        status=200,
    )

    db_path = tmp_path / "test.db"
    exit_code = main(["--capability", "audio", "--db", str(db_path)])
    assert exit_code == 0

    conn = sqlite3.connect(db_path)
    try:
        repo = conn.execute(
            "SELECT owner, name, collected_at FROM repos "
            "WHERE owner = 'acme' AND name = 'speech-kit'"
        ).fetchone()
        assert repo is not None, "repo deveria ter sido persistido"
        owner, name, collected_at = repo
        assert collected_at, "collected_at nunca pode ficar vazio (FR-003, Princípio III)"
        assert re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", collected_at)

        repo_id = conn.execute(
            "SELECT id FROM repos WHERE owner = 'acme' AND name = 'speech-kit'"
        ).fetchone()[0]
        link = conn.execute(
            "SELECT capability_slug FROM repo_capabilities "
            "WHERE repo_id = ? AND capability_slug = 'audio'",
            (repo_id,),
        ).fetchone()
        assert link is not None, "repo_capabilities deveria associar repo à capacidade (FR-004)"

        run = conn.execute(
            "SELECT status, candidates_found FROM collection_runs WHERE capability_slug = 'audio'"
        ).fetchone()
        assert run == ("ok", 1)
    finally:
        conn.close()
