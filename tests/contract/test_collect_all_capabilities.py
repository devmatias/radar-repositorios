"""Contract test: `python -m radar.collect` sem --capability cobre as 12
capacidades no resumo (FR-010, FR-011)."""

from __future__ import annotations

import re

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
def test_summary_mentions_every_capability_slug(tmp_path, monkeypatch, capsys):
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

    out = capsys.readouterr().out
    for slug in CAPABILITIES_BY_SLUG:
        assert re.search(rf"^{re.escape(slug)}: \d+ candidatos$", out, re.MULTILINE), (
            f"capacidade '{slug}' ausente do resumo"
        )
