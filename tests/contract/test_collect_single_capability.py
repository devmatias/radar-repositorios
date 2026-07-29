"""Contract test: `python -m radar.collect --capability <slug>` produz a linha
de resumo no formato de specs/001-coleta-github/contracts/cli.md."""

from __future__ import annotations

import re

import responses

from radar.collect import main

FAKE_SEARCH_RESPONSE = {
    "total_count": 2,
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
        },
        {
            "owner": {"login": "acme"},
            "name": "voice-clone",
            "html_url": "https://github.com/acme/voice-clone",
            "description": "Voice cloning lib",
            "language": "Python",
            "license": {"spdx_id": "Apache-2.0"},
            "stargazers_count": 80,
            "forks_count": 5,
            "open_issues_count": 1,
            "archived": False,
            "pushed_at": "2026-06-15T00:00:00Z",
        },
    ],
}


@responses.activate
def test_summary_line_format_for_single_capability(tmp_path, monkeypatch, capsys):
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
    out = capsys.readouterr().out
    assert re.search(r"^audio: \d+ candidatos$", out.strip())


@responses.activate
def test_invalid_capability_slug_fails_before_any_request(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"

    import pytest

    with pytest.raises(SystemExit) as excinfo:
        main(["--capability", "slug-que-nao-existe", "--db", str(db_path)])

    assert excinfo.value.code != 0
    assert len(responses.calls) == 0
