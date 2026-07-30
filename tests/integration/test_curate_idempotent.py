"""Integration test — Cenário 5 de specs/004-curadoria/quickstart.md: duas execuções seguidas
produzem exatamente o mesmo conteúdo, e evaluations permanece inalterada (T019, FR-008/FR-010)."""

from __future__ import annotations

import responses

from radar.curate import main
from radar.store import RepoMetadata, connect, save_evaluation, upsert_repo


def _seed(db_path):
    conn = connect(db_path)
    repo = RepoMetadata(
        owner="acme",
        name="repo-x",
        url="https://github.com/acme/repo-x",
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
        reason="fit alto",
        pushed_at_snapshot=repo.pushed_at,
        archived_snapshot=False,
        license_snapshot="MIT",
    )
    conn.close()


def _all_evaluations(db_path):
    import sqlite3

    conn = sqlite3.connect(db_path)
    try:
        return conn.execute("SELECT * FROM evaluations ORDER BY id").fetchall()
    finally:
        conn.close()


def _mock_no_fork():
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/repo-x",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )


@responses.activate
def test_second_run_produces_identical_content_and_leaves_evaluations_untouched(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    docs_dir = tmp_path / "docs"
    _seed(db_path)

    _mock_no_fork()
    assert main(["--db", str(db_path), "--docs-dir", str(docs_dir)]) == 0
    first_ficha = (docs_dir / "repos" / "acme__repo-x.md").read_text(encoding="utf-8")
    first_radar = (docs_dir / "radar.md").read_text(encoding="utf-8")
    evaluations_before = _all_evaluations(db_path)

    responses.reset()
    _mock_no_fork()
    assert main(["--db", str(db_path), "--docs-dir", str(docs_dir)]) == 0
    second_ficha = (docs_dir / "repos" / "acme__repo-x.md").read_text(encoding="utf-8")
    second_radar = (docs_dir / "radar.md").read_text(encoding="utf-8")
    evaluations_after = _all_evaluations(db_path)

    assert first_ficha == second_ficha
    assert first_radar == second_radar
    assert evaluations_before == evaluations_after, "FR-010: curate.py nunca escreve em evaluations"
