"""Integration test — Cenário 4 de specs/003-avaliacao/quickstart.md: modelo principal falha,
sistema usa o fallback automaticamente sem interromper o lote; e o caso em que toda a cadeia
falha, marcando o lote como pendente sem derrubar a execução (T016, US4)."""

from __future__ import annotations

from unittest.mock import patch

from radar.classify import ClassificationBatch, RepoClassification
from radar.evaluate import main
from radar.llm import LLMClient
from radar.score import RepoScore, ScoringBatch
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


def test_gemini_failure_falls_back_to_openrouter_transparently(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-openrouter-key")
    db_path = tmp_path / "test.db"
    repo_id = _seed_survivor(db_path)

    classification_batch = ClassificationBatch(
        results=[RepoClassification(repo_id=repo_id, capabilities=["audio"], summary="x")]
    )
    scoring_batch = ScoringBatch(
        results=[
            RepoScore(repo_id=repo_id, capability_slug="audio", decision="observar", reason="y")
        ]
    )

    # _generate_gemini falha sempre; _generate_fallback responde com o payload esperado conforme
    # o schema pedido (classify.py chama uma vez, score.py chama outra).
    with (
        patch.object(
            LLMClient, "_generate_gemini", side_effect=RuntimeError("cota do Gemini esgotada")
        ),
        patch.object(
            LLMClient,
            "_generate_fallback",
            side_effect=[classification_batch, scoring_batch],
        ) as mock_fallback,
    ):
        exit_code = main(["--capability", "audio", "--db", str(db_path)])

    assert exit_code == 0, "falha do provedor principal nao deveria impedir a conclusao (FR-004)"
    assert mock_fallback.call_count == 2  # classificacao + scoring, ambos via fallback


def test_entire_chain_failing_marks_batch_as_pending(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-openrouter-key")
    db_path = tmp_path / "test.db"
    _seed_survivor(db_path)

    with (
        patch.object(
            LLMClient, "_generate_gemini", side_effect=RuntimeError("gemini indisponivel")
        ),
        patch.object(
            LLMClient,
            "_generate_fallback",
            side_effect=RuntimeError("openrouter tambem indisponivel"),
        ),
    ):
        exit_code = main(["--capability", "audio", "--db", str(db_path)])

    assert exit_code == 0, "lote pendente nao deveria derrubar a execucao (FR-012)"
    out = capsys.readouterr().out
    assert "1 pendentes" in out
