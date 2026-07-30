"""Integration test — Cenário 4 de specs/004-curadoria/quickstart.md: repositórios com nome
normalizado igual, sem fork confirmado, ganham nota cruzada (T016, US4)."""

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
def test_similar_names_without_fork_relation_are_both_flagged(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    docs_dir = tmp_path / "docs"

    _seed(db_path, "acme", "speech-kit")
    _seed(db_path, "other", "Speech_Kit")

    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/speech-kit",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/other/Speech_Kit",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )

    exit_code = main(["--capability", "audio", "--db", str(db_path), "--docs-dir", str(docs_dir)])
    assert exit_code == 0

    repos_dir = docs_dir / "repos"
    acme_content = (repos_dir / "acme__speech-kit.md").read_text(encoding="utf-8")
    other_content = (repos_dir / "other__Speech_Kit.md").read_text(encoding="utf-8")

    assert "Possível duplicata" in acme_content
    assert "other/Speech_Kit" in acme_content
    assert "Possível duplicata" in other_content
    assert "acme/speech-kit" in other_content

    # nenhum dos dois foi descartado -- ambos tem ficha propria
    assert acme_content.strip() != ""
    assert other_content.strip() != ""


@responses.activate
def test_different_names_are_not_flagged(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    docs_dir = tmp_path / "docs"

    _seed(db_path, "acme", "speech-kit")
    _seed(db_path, "acme", "video-editor")

    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/speech-kit",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/video-editor",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )

    assert main(["--capability", "audio", "--db", str(db_path), "--docs-dir", str(docs_dir)]) == 0

    repos_dir = docs_dir / "repos"
    content = (repos_dir / "acme__speech-kit.md").read_text(encoding="utf-8")
    assert "Possível duplicata" not in content
