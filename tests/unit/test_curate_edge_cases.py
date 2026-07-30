"""Cobre os caminhos de curate.py não exercitados pelos testes de fluxo feliz: sufixo de
capacidade no nome do arquivo (FR-009) e GITHUB_TOKEN ausente via main()."""

from __future__ import annotations

import responses

from radar.curate import main
from radar.store import RepoMetadata, connect, save_evaluation, upsert_repo


def test_missing_github_token_fails_before_any_request(tmp_path, monkeypatch):
    monkeypatch.setattr("radar.curate.load_dotenv", lambda: None)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        exit_code = main(
            ["--db", str(tmp_path / "unused.db"), "--docs-dir", str(tmp_path / "docs")]
        )
        assert len(rsps.calls) == 0

    assert exit_code != 0


@responses.activate
def test_repo_with_multiple_capabilities_gets_filename_suffix(tmp_path, monkeypatch):
    """FR-009: repositório com avaliações para mais de uma capacidade gera uma ficha por par,
    com sufixo de capacidade -- nunca uma ficha só misturando decisões diferentes."""
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    docs_dir = tmp_path / "docs"

    conn = connect(db_path)
    repo = RepoMetadata(
        owner="acme",
        name="multi-tool",
        url="https://github.com/acme/multi-tool",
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
        decision="adotar",
        reason="serve para audio",
        pushed_at_snapshot=repo.pushed_at,
        archived_snapshot=False,
        license_snapshot="MIT",
    )
    save_evaluation(
        conn,
        repo_id,
        "video",
        decision="observar",
        reason="serve tambem para video",
        pushed_at_snapshot=repo.pushed_at,
        archived_snapshot=False,
        license_snapshot="MIT",
    )
    conn.close()

    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/multi-tool",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )

    exit_code = main(["--db", str(db_path), "--docs-dir", str(docs_dir)])
    assert exit_code == 0

    repos_dir = docs_dir / "repos"
    assert (repos_dir / "acme__multi-tool__audio.md").exists()
    assert (repos_dir / "acme__multi-tool__video.md").exists()
    assert not (repos_dir / "acme__multi-tool.md").exists()

    audio_content = (repos_dir / "acme__multi-tool__audio.md").read_text(encoding="utf-8")
    video_content = (repos_dir / "acme__multi-tool__video.md").read_text(encoding="utf-8")
    assert "**Decisão**: adotar" in audio_content
    assert "**Decisão**: observar" in video_content


@responses.activate
def test_single_capability_repo_has_no_filename_suffix(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    docs_dir = tmp_path / "docs"

    conn = connect(db_path)
    repo = RepoMetadata(
        owner="acme",
        name="single-tool",
        url="https://github.com/acme/single-tool",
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
        decision="adotar",
        reason="serve para audio",
        pushed_at_snapshot=repo.pushed_at,
        archived_snapshot=False,
        license_snapshot="MIT",
    )
    conn.close()

    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/single-tool",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )

    assert main(["--db", str(db_path), "--docs-dir", str(docs_dir)]) == 0
    assert (docs_dir / "repos" / "acme__single-tool.md").exists()
