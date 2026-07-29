"""Integration test — Cenário 3 de specs/003-avaliacao/quickstart.md: avaliação anterior
registrada para a capacidade aparece como contexto de calibração ao pontuar um novo candidato
(T014, US3)."""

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
    save_evaluation,
    save_screening_result,
    upsert_repo,
)


def _seed_survivor(db_path, owner, name):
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
    return repo_id, conn


def test_prior_evaluation_of_another_repo_reaches_scoring_prompt(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-openrouter-key")
    db_path = tmp_path / "test.db"

    old_repo_id, conn = _seed_survivor(db_path, "acme", "old-repo")
    save_evaluation(
        conn,
        old_repo_id,
        "audio",
        decision="rejeitar",
        reason="licença non-commercial",
        blockers="licença CC-BY-NC-4.0",
    )
    conn.close()

    new_repo_id, conn = _seed_survivor(db_path, "acme", "new-repo")
    conn.close()

    classifications = {
        new_repo_id: RepoClassification(repo_id=new_repo_id, capabilities=["audio"], summary="x")
    }
    scores = {
        (new_repo_id, "audio"): RepoScore(
            repo_id=new_repo_id, capability_slug="audio", decision="observar", reason="promissor"
        )
    }

    with (
        patch("radar.evaluate.classify_batch", return_value=classifications),
        patch("radar.evaluate.score_batch", return_value=scores) as mock_score,
    ):
        exit_code = main(["--capability", "audio", "--db", str(db_path)])

    assert exit_code == 0
    mock_score.assert_called_once()
    _client, _items, calibration_context = mock_score.call_args.args
    assert "audio" in calibration_context
    assert ("rejeitar", "licença non-commercial") in calibration_context["audio"]


def test_no_prior_evaluation_runs_without_calibration_context(tmp_path, monkeypatch):
    """Primeira rodada para uma capacidade: ausência de histórico não é erro."""
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-openrouter-key")
    db_path = tmp_path / "test.db"
    repo_id, conn = _seed_survivor(db_path, "acme", "solo-repo")
    conn.close()

    classifications = {
        repo_id: RepoClassification(repo_id=repo_id, capabilities=["audio"], summary="x")
    }
    scores = {
        (repo_id, "audio"): RepoScore(
            repo_id=repo_id, capability_slug="audio", decision="observar", reason="promissor"
        )
    }

    with (
        patch("radar.evaluate.classify_batch", return_value=classifications),
        patch("radar.evaluate.score_batch", return_value=scores) as mock_score,
    ):
        exit_code = main(["--capability", "audio", "--db", str(db_path)])

    assert exit_code == 0
    _client, _items, calibration_context = mock_score.call_args.args
    assert calibration_context["audio"] == []
