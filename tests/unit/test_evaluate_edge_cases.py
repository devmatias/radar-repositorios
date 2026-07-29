"""Cobre os caminhos de evaluate.py não exercitados pelos testes de fluxo feliz: reaproveitar
avaliação 'observar'/'rejeitar' por snapshot (não só 'adotar'), escopo sem sobreviventes, falha do
fallback especificamente no scoring, resultado parcial do lote, e GEMINI_API_KEY ausente via
main()."""

from __future__ import annotations

from unittest.mock import patch

import responses

from radar.classify import ClassificationBatch, RepoClassification
from radar.evaluate import main
from radar.llm import FallbackExhaustedError, LLMClient
from radar.score import RepoScore
from radar.store import (
    RepoMetadata,
    connect,
    link_repo_capability,
    save_enriched_content,
    save_screening_result,
    upsert_repo,
)


def _seed_survivor(db_path, owner="acme", name="repo-x", pushed_at="2026-07-01T00:00:00Z"):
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
        pushed_at=pushed_at,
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


def test_run_with_no_survivors_returns_zero_without_crashing(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    db_path = tmp_path / "empty.db"
    connect(db_path).close()

    exit_code = main(["--capability", "audio", "--db", str(db_path)])

    assert exit_code == 0
    assert capsys.readouterr().out == ""


def test_observar_decision_is_reused_when_metadata_unchanged(tmp_path, monkeypatch, capsys):
    """T019 só cobriu 'adotar'; 'observar'/'rejeitar' usam o ramo de comparação de snapshot,
    nunca expires_at."""
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    db_path = tmp_path / "test.db"
    repo_id = _seed_survivor(db_path)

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
        patch("radar.evaluate.score_batch", return_value=scores),
    ):
        assert main(["--capability", "audio", "--db", str(db_path)]) == 0
    assert "1 observar" in capsys.readouterr().out

    with (
        patch("radar.evaluate.classify_batch", return_value=classifications),
        patch("radar.evaluate.score_batch") as mock_score_second,
    ):
        assert main(["--capability", "audio", "--db", str(db_path)]) == 0

    mock_score_second.assert_not_called()
    assert "1 ja_avaliados" in capsys.readouterr().out


def test_score_fallback_exhausted_marks_pending_without_touching_classification(
    tmp_path, monkeypatch, capsys
):
    """Classificação sucede, scoring falha por completo -- caminho distinto de 'classify falha'
    (já coberto em test_evaluate_fallback.py)."""
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    db_path = tmp_path / "test.db"
    _seed_survivor(db_path)

    classifications_obj = ClassificationBatch(
        results=[RepoClassification(repo_id=1, capabilities=["audio"], summary="x")]
    )
    with (
        patch.object(LLMClient, "_generate_gemini", return_value=classifications_obj),
        patch("radar.evaluate.score_batch", side_effect=FallbackExhaustedError("tudo falhou")),
    ):
        exit_code = main(["--capability", "audio", "--db", str(db_path)])

    assert exit_code == 0
    assert "1 pendentes" in capsys.readouterr().out


def test_score_batch_missing_pair_in_results_counts_as_pending(tmp_path, monkeypatch, capsys):
    """score_batch devolveu com sucesso, mas sem entrada para um par esperado -- resultado
    parcial tratado como pendente, não como crash."""
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    db_path = tmp_path / "test.db"
    repo_id = _seed_survivor(db_path)

    classifications = {
        repo_id: RepoClassification(repo_id=repo_id, capabilities=["audio"], summary="x")
    }
    with (
        patch("radar.evaluate.classify_batch", return_value=classifications),
        patch("radar.evaluate.score_batch", return_value={}),
    ):
        exit_code = main(["--capability", "audio", "--db", str(db_path)])

    assert exit_code == 0
    assert "1 pendentes" in capsys.readouterr().out


def test_missing_gemini_key_fails_before_any_request_via_main(tmp_path, monkeypatch):
    monkeypatch.setattr("radar.evaluate.load_dotenv", lambda: None)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        exit_code = main(["--capability", "audio", "--db", str(tmp_path / "unused.db")])
        assert len(rsps.calls) == 0

    assert exit_code != 0
