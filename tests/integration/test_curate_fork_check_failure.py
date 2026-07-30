"""Integration test — Cenário 6 de specs/004-curadoria/quickstart.md: falha isolada de
`get_repo` para um repositório não interrompe a publicação dos demais (T020)."""

from __future__ import annotations

import responses

from radar.curate import main
from radar.store import RepoMetadata, connect, save_evaluation, upsert_repo


def _seed(db_path, owner, name):
    conn = connect(db_path)
    repo = RepoMetadata(
        owner=owner,
        name=name,
        url=f"https://github.com/{owner}/{name}",
        description=None,
        language="Python",
        license_spdx="MIT",
        stars=10,
        forks=0,
        contributors=None,
        open_issues=0,
        archived=False,
        pushed_at="2026-07-01T00:00:00Z",
    )
    repo_id = upsert_repo(conn, repo)
    save_evaluation(
        conn,
        repo_id,
        "audio",
        decision="observar",
        reason="promissor",
        pushed_at_snapshot=repo.pushed_at,
        archived_snapshot=False,
        license_snapshot="MIT",
    )
    conn.close()


@responses.activate
def test_isolated_get_repo_failure_still_publishes_all_fichas(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    docs_dir = tmp_path / "docs"

    _seed(db_path, "acme", "broken-check")
    _seed(db_path, "acme", "healthy-check")

    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/broken-check",
        body=ConnectionError("falha de rede simulada"),
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/healthy-check",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )

    exit_code = main(["--capability", "audio", "--db", str(db_path), "--docs-dir", str(docs_dir)])

    assert exit_code == 0, "falha isolada de verificacao de fork nao deve derrubar a execucao"
    repos_dir = docs_dir / "repos"
    assert (repos_dir / "acme__broken-check.md").exists()
    assert (repos_dir / "acme__healthy-check.md").exists()
