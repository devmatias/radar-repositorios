"""Integration test — Cenário 2 de specs/003-avaliacao/quickstart.md: repositório com licença
bloqueada é rejeitado citando o bloqueio; repositório limpo é adotar/observar com expires_at
correto quando adotar (T011, US2)."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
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


def _seed_survivor(db_path, owner, name, license_spdx):
    conn = connect(db_path)
    try:
        repo = RepoMetadata(
            owner=owner,
            name=name,
            url=f"https://github.com/{owner}/{name}",
            description="repo de teste",
            language="Python",
            license_spdx=license_spdx,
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
            license_text="texto da licenca",
            manifest_filename=None,
            manifest_present=False,
            manifest_text=None,
        )
        return repo_id
    finally:
        conn.close()


def test_blocked_license_rejected_and_clean_repo_adopted(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-openrouter-key")
    db_path = tmp_path / "test.db"

    blocked_id = _seed_survivor(db_path, "acme", "agpl-repo", "AGPL-3.0-only")
    clean_id = _seed_survivor(db_path, "acme", "clean-repo", "MIT")

    classifications = {
        blocked_id: RepoClassification(repo_id=blocked_id, capabilities=["audio"], summary="x"),
        clean_id: RepoClassification(repo_id=clean_id, capabilities=["audio"], summary="y"),
    }
    scores = {
        (blocked_id, "audio"): RepoScore(
            repo_id=blocked_id,
            capability_slug="audio",
            decision="rejeitar",
            reason="licença incompatível",
            blockers="licença AGPL-3.0-only",
        ),
        (clean_id, "audio"): RepoScore(
            repo_id=clean_id,
            capability_slug="audio",
            decision="adotar",
            reason="fit alto, sem bloqueios",
        ),
    }

    with (
        patch("radar.evaluate.classify_batch", return_value=classifications),
        patch("radar.evaluate.score_batch", return_value=scores),
    ):
        exit_code = main(["--capability", "audio", "--db", str(db_path)])

    assert exit_code == 0

    conn = sqlite3.connect(db_path)
    try:
        blocked_row = conn.execute(
            "SELECT decision, blockers FROM evaluations WHERE repo_id = ?", (blocked_id,)
        ).fetchone()
        clean_row = conn.execute(
            "SELECT decision, evaluated_at, expires_at FROM evaluations WHERE repo_id = ?",
            (clean_id,),
        ).fetchone()
    finally:
        conn.close()

    assert blocked_row == ("rejeitar", "licença AGPL-3.0-only")

    decision, evaluated_at, expires_at = clean_row
    assert decision == "adotar"
    evaluated = datetime.strptime(evaluated_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    expires = datetime.strptime(expires_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    assert (expires - evaluated).days == 90
