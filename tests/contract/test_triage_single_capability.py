"""Contract test — formato do resumo do CLI de triagem (T005, US1),
specs/002-triagem/contracts/cli.md."""

from __future__ import annotations

import re

import pytest
import responses

from radar.store import RepoMetadata, connect, link_repo_capability, upsert_repo
from radar.triage import main

_SUMMARY_RE = re.compile(
    r"^audio: \d+ sobreviventes, \d+ descartados "
    r"\(arquivado: \d+, sem_atividade_recente: \d+, licenca_incompativel: \d+, "
    r"sem_readme: \d+, fork_sem_contribuicao_propria: \d+\)"
    r"( — \d+ pendentes por erro de rede)?$"
)


def _seed_repo(db_path):
    conn = connect(db_path)
    try:
        repo = RepoMetadata(
            owner="acme",
            name="speech-kit",
            url="https://github.com/acme/speech-kit",
            description="TTS toolkit",
            language="Python",
            license_spdx="MIT",
            stars=120,
            forks=10,
            contributors=None,
            open_issues=3,
            archived=False,
            pushed_at="2026-07-01T00:00:00Z",
        )
        repo_id = upsert_repo(conn, repo)
        link_repo_capability(conn, repo_id, "audio")
    finally:
        conn.close()


@responses.activate
def test_triage_summary_matches_contract_format(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    _seed_repo(db_path)

    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/speech-kit",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/speech-kit/contents",
        json=[
            {
                "name": "README.md",
                "type": "file",
                "download_url": "https://raw.githubusercontent.com/acme/speech-kit/main/README.md",
            }
        ],
        status=200,
    )
    responses.add(
        responses.GET,
        "https://raw.githubusercontent.com/acme/speech-kit/main/README.md",
        body="# speech-kit",
        status=200,
    )

    exit_code = main(["--capability", "audio", "--db", str(db_path)])
    assert exit_code == 0

    out = capsys.readouterr().out.strip()
    assert _SUMMARY_RE.match(out), f"formato inesperado: {out!r}"


def test_invalid_capability_fails_before_any_request(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        with pytest.raises(SystemExit) as excinfo:
            main(["--capability", "inexistente", "--db", str(tmp_path / "unused.db")])
        assert len(rsps.calls) == 0

    assert excinfo.value.code != 0
