"""Integration test — Cenário 3 de specs/004-curadoria/quickstart.md: docs/radar.md agrega só
os 'adotar' vigentes por capacidade, e reflete reavaliação (T012, US3)."""

from __future__ import annotations

import responses

from radar.curate import main
from radar.store import RepoMetadata, connect, save_evaluation, upsert_repo


def _seed(db_path, owner, name, capability_slug, decision):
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
        capability_slug,
        decision=decision,
        reason=f"decisao {decision}",
        pushed_at_snapshot=repo.pushed_at,
        archived_snapshot=False,
        license_snapshot="MIT",
    )
    conn.close()
    return repo_id


def _mock_no_fork(owner, name):
    responses.add(
        responses.GET,
        f"https://api.github.com/repos/{owner}/{name}",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )


@responses.activate
def test_radar_lists_only_adopted_grouped_by_capability(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    docs_dir = tmp_path / "docs"

    _seed(db_path, "acme", "audio-tool", "audio", "adotar")
    _seed(db_path, "acme", "video-tool", "video", "adotar")
    _seed(db_path, "acme", "arte-tool", "arte", "adotar")
    _seed(db_path, "acme", "rejected-tool", "audio", "rejeitar")

    for owner, name in [
        ("acme", "audio-tool"),
        ("acme", "video-tool"),
        ("acme", "arte-tool"),
        ("acme", "rejected-tool"),
    ]:
        _mock_no_fork(owner, name)

    exit_code = main(["--db", str(db_path), "--docs-dir", str(docs_dir)])
    assert exit_code == 0

    radar_content = (docs_dir / "radar.md").read_text(encoding="utf-8")
    assert "acme/audio-tool" in radar_content
    assert "acme/video-tool" in radar_content
    assert "acme/arte-tool" in radar_content
    assert "acme/rejected-tool" not in radar_content
    assert "## audio" in radar_content
    assert "## video" in radar_content
    assert "## arte" in radar_content


@responses.activate
def test_radar_reflects_reevaluation_from_adopted_to_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    docs_dir = tmp_path / "docs"

    _seed(db_path, "acme", "flaky-tool", "audio", "adotar")
    _mock_no_fork("acme", "flaky-tool")

    assert main(["--db", str(db_path), "--docs-dir", str(docs_dir)]) == 0
    first_radar = (docs_dir / "radar.md").read_text(encoding="utf-8")
    assert "acme/flaky-tool" in first_radar

    conn = connect(db_path)
    repo_row = conn.execute(
        "SELECT id FROM repos WHERE owner = 'acme' AND name = 'flaky-tool'"
    ).fetchone()
    save_evaluation(
        conn,
        repo_row[0],
        "audio",
        decision="rejeitar",
        reason="licenca mudou",
        pushed_at_snapshot="2026-07-01T00:00:00Z",
        archived_snapshot=False,
        license_snapshot="AGPL-3.0-only",
    )
    conn.close()

    responses.reset()
    _mock_no_fork("acme", "flaky-tool")
    assert main(["--db", str(db_path), "--docs-dir", str(docs_dir)]) == 0

    second_radar = (docs_dir / "radar.md").read_text(encoding="utf-8")
    assert "acme/flaky-tool" not in second_radar
