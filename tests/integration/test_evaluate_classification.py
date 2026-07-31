"""Integration test — Cenário 1 de specs/003-avaliacao/quickstart.md: classificação em lote,
número de chamadas de LLM proporcional a lotes, não a repositórios (T006, US1)."""

from __future__ import annotations

from unittest.mock import patch

from radar.classify import ClassificationBatch, RepoClassification
from radar.evaluate import main
from radar.score import RepoScore, ScoringBatch
from radar.store import (
    RepoMetadata,
    connect,
    link_repo_capability,
    save_enriched_content,
    save_screening_result,
    upsert_repo,
)


def _seed_survivor(db_path, owner, name):
    conn = connect(db_path)
    try:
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
            manifest_filename="pyproject.toml",
            manifest_present=True,
            manifest_text='[project]\nname = "x"',
        )
        return repo_id
    finally:
        conn.close()


def test_batch_classification_calls_llm_once_for_multiple_repos(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-openrouter-key")
    db_path = tmp_path / "test.db"

    repo_ids = [_seed_survivor(db_path, "acme", f"repo-{i}") for i in range(3)]

    classification_response = ClassificationBatch(
        results=[
            RepoClassification(repo_id=rid, capabilities=["audio"], summary="ferramenta de audio")
            for rid in repo_ids
        ]
    )
    scoring_response = ScoringBatch(
        results=[
            RepoScore(repo_id=rid, capability_slug="audio", decision="observar", reason="promissor")
            for rid in repo_ids
        ]
    )

    with (
        patch(
            "radar.evaluate.classify_batch",
            return_value={r.repo_id: r for r in classification_response.results},
        ) as mock_classify,
        patch(
            "radar.evaluate.score_batch",
            return_value={(r.repo_id, r.capability_slug): r for r in scoring_response.results},
        ) as mock_score,
    ):
        exit_code = main(["--capability", "audio", "--db", str(db_path)])

    assert exit_code == 0
    # uma unica chamada cobrindo os 3 repositorios -- nunca 3 chamadas individuais (FR-003)
    mock_classify.assert_called_once()
    called_candidates = mock_classify.call_args.args[1]
    assert len(called_candidates) == 3
    mock_score.assert_called_once()


def test_large_batch_is_split_into_multiple_llm_calls(tmp_path, monkeypatch):
    """Achado real (2026-07-30): um lote com todos os sobreviventes de uma vez pode ultrapassar
    a cota de entrada do Gemini e o contexto do fallback (research.md de 003-avaliacao, nota
    posterior). Reduz MAX_BATCH_CHARS para forçar o corte em mais de um lote sem precisar de
    conteúdo gigante no teste."""
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-openrouter-key")
    monkeypatch.setattr("radar.evaluate.MAX_BATCH_CHARS", 10)
    db_path = tmp_path / "test.db"

    repo_ids = [_seed_survivor(db_path, "acme", f"repo-{i}") for i in range(3)]

    classification_response = {
        rid: RepoClassification(repo_id=rid, capabilities=["audio"], summary="ferramenta de audio")
        for rid in repo_ids
    }
    scoring_response = {
        (rid, "audio"): RepoScore(
            repo_id=rid, capability_slug="audio", decision="observar", reason="promissor"
        )
        for rid in repo_ids
    }

    def _classify_side_effect(_client, chunk):
        return {c.repo_id: classification_response[c.repo_id] for c in chunk}

    def _score_side_effect(_client, chunk, _calibration):
        return {(c.repo_id, cap): scoring_response[(c.repo_id, cap)] for c, cap, _cls in chunk}

    with (
        patch("radar.evaluate.classify_batch", side_effect=_classify_side_effect) as mock_classify,
        patch("radar.evaluate.score_batch", side_effect=_score_side_effect) as mock_score,
    ):
        exit_code = main(["--capability", "audio", "--db", str(db_path)])

    assert exit_code == 0
    # cada README de teste ("# repo-0" etc.) já ultrapassa MAX_BATCH_CHARS=10 sozinho -- 3
    # repositórios viram 3 lotes de 1, nunca 1 lote de 3 (o oposto do teste anterior).
    assert mock_classify.call_count == 3
    assert mock_score.call_count == 3
