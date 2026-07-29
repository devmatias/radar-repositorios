"""Contract test — duas execuções seguidas não duplicam registros (FR-005)."""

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
def test_two_runs_do_not_duplicate_repos(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    responses.add(
        responses.GET,
        re.compile(r"https://api\.github\.com/search/repositories"),
        json=FAKE_SEARCH_RESPONSE,
        status=200,
    )

    db_path = tmp_path / "test.db"

    assert main(["--capability", "audio", "--db", str(db_path)]) == 0
    assert main(["--capability", "audio", "--db", str(db_path)]) == 0

    conn = sqlite3.connect(db_path)
    try:
        count = conn.execute(
            "SELECT COUNT(*) FROM repos WHERE owner = 'acme' AND name = 'speech-kit'"
        ).fetchone()[0]
        assert count == 1, "duas execuções não devem duplicar o mesmo repositório"

        link_count = conn.execute(
            "SELECT COUNT(*) FROM repo_capabilities WHERE capability_slug = 'audio'"
        ).fetchone()[0]
        assert link_count == 1, "a associação repo↔capacidade também não deve duplicar"
    finally:
        conn.close()
