"""Integration test — Cenário 5 de specs/003-avaliacao/quickstart.md: repositório com avaliação
vigente não é reavaliado, e conta como `ja_avaliados` no resumo (T019, FR-010)."""

from __future__ import annotations

from unittest.mock import patch

from radar.classify import RepoClassification
from radar.evaluate import main
from radar.score import RepoScore
from radar.store import (
    RepoMetadata,
    connect,
    link_repo_capability,
    save_enriched_content,
    save_screening_result,
    upsert_repo,
)


def _seed_survivor(db_path, owner="acme", name="repo-x"):
    conn = connect(db_path)
    repo = RepoMetadata(
        owner=owner,
        name=name,
        url=f"https://github.com/{owner}/{name}",
        description="repo de teste",
        language="Python",
        license_spdx="MIT",
        stars=10,
        forks=1,
        contributors=None,
        open_issues=0,
        archived=False,
        pushed_at="2026-07-01T00:00:00Z",
    )
    repo_id = upsert_repo(conn, repo)
    link_repo_capability(conn, repo_id, "audio")
    save_screening_result(
        conn,
        repo_id,
        status="sobrevivente",
        reason=None,
        pushed_at_snapshot=repo.pushed_at,
        archived_snapshot=False,
        license_snapshot=repo.license_spdx,
    )
    save_enriched_content(
        conn,
        repo_id,
        readme_present=True,
        readme_text=f"# {name}",
        license_present=True,
        license_text="MIT License",
        manifest_filename=None,
        manifest_present=False,
        manifest_text=None,
    )
    conn.close()
    return repo_id


def test_second_run_skips_repo_with_current_evaluation(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-openrouter-key")
    db_path = tmp_path / "test.db"
    repo_id = _seed_survivor(db_path)

    classifications = {
        repo_id: RepoClassification(repo_id=repo_id, capabilities=["audio"], summary="x")
    }
    scores = {
        (repo_id, "audio"): RepoScore(
            repo_id=repo_id, capability_slug="audio", decision="adotar", reason="fit alto"
        )
    }

    with (
        patch("radar.evaluate.classify_batch", return_value=classifications),
        patch("radar.evaluate.score_batch", return_value=scores),
    ):
        assert main(["--capability", "audio", "--db", str(db_path)]) == 0
    first_out = capsys.readouterr().out
    assert "1 adotar" in first_out

    # segunda execucao: avaliacao 'adotar' ainda vigente (nao passou 90 dias) -- nao deveria
    # chamar score_batch para este repositorio (classify_batch ainda roda, e mais barato)
    with (
        patch("radar.evaluate.classify_batch", return_value=classifications),
        patch("radar.evaluate.score_batch") as mock_score_second_run,
    ):
        assert main(["--capability", "audio", "--db", str(db_path)]) == 0

    mock_score_second_run.assert_not_called()
    second_out = capsys.readouterr().out
    assert "1 ja_avaliados" in second_out
    assert "0 adotar" in second_out
