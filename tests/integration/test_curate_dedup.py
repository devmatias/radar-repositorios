"""Integration test — Cenário 1 de specs/004-curadoria/quickstart.md: fork confirmado é
consolidado, só o de maior sinal vira ficha (T005, US1)."""

from __future__ import annotations

import responses

from radar.curate import main
from radar.store import RepoMetadata, connect, save_evaluation, upsert_repo


def _seed(db_path, owner, name, stars, capability_slug="audio"):
    conn = connect(db_path)
    repo = RepoMetadata(
        owner=owner,
        name=name,
        url=f"https://github.com/{owner}/{name}",
        description="repo de teste",
        language="Python",
        license_spdx="MIT",
        stars=stars,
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
        capability_slug,
        decision="observar",
        reason="promissor",
        tech_notes="faz coisas",
        pushed_at_snapshot=repo.pushed_at,
        archived_snapshot=False,
        license_snapshot=repo.license_spdx,
    )
    conn.close()
    return repo_id


@responses.activate
def test_confirmed_fork_only_winner_gets_ficha(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    docs_dir = tmp_path / "docs"

    original_id = _seed(db_path, "upstream", "tool", stars=100)
    fork_id = _seed(db_path, "acme", "tool", stars=10)

    responses.add(
        responses.GET,
        "https://api.github.com/repos/upstream/tool",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/tool",
        json={
            "fork": True,
            "default_branch": "main",
            "parent": {"full_name": "upstream/tool", "default_branch": "main"},
        },
        status=200,
    )

    exit_code = main(["--capability", "audio", "--db", str(db_path), "--docs-dir", str(docs_dir)])
    assert exit_code == 0

    repos_dir = docs_dir / "repos"
    assert (repos_dir / "upstream__tool.md").exists()
    assert not (repos_dir / "acme__tool.md").exists()

    winner_content = (repos_dir / "upstream__tool.md").read_text(encoding="utf-8")
    assert "Consolida os forks: acme/tool" in winner_content

    assert original_id != fork_id  # sanity: sao repos distintos de fato
