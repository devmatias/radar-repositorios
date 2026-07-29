"""Integration test — Cenário 3 de specs/002-triagem/quickstart.md:
reaproveitamento sem mudança de metadados (FR-012) e reavaliação quando
metadados mudam (FR-013) (T016, US3)."""

from __future__ import annotations

import sqlite3

import responses

from radar.store import RepoMetadata, connect, link_repo_capability, upsert_repo
from radar.triage import main

_README_RESPONSE = [
    {
        "name": "README.md",
        "type": "file",
        "download_url": "https://raw.githubusercontent.com/acme/reexec-repo/main/README.md",
    }
]


def _seed_repo(db_path, *, pushed_at="2026-07-01T00:00:00Z"):
    conn = connect(db_path)
    try:
        repo = RepoMetadata(
            owner="acme",
            name="reexec-repo",
            url="https://github.com/acme/reexec-repo",
            description="repo de teste de reexecucao",
            language="Python",
            license_spdx="MIT",
            stars=1,
            forks=0,
            contributors=None,
            open_issues=0,
            archived=False,
            pushed_at=pushed_at,
        )
        repo_id = upsert_repo(conn, repo)
        link_repo_capability(conn, repo_id, "audio")
        return repo_id
    finally:
        conn.close()


def _screening_row(db_path, repo_id):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(
            "SELECT status, reason, screened_at, pushed_at_snapshot FROM screening_results "
            "WHERE repo_id = ?",
            (repo_id,),
        ).fetchone()
    finally:
        conn.close()


@responses.activate
def test_second_run_without_metadata_change_makes_no_new_request(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    repo_id = _seed_repo(db_path)

    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/reexec-repo",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/reexec-repo/contents",
        json=_README_RESPONSE,
        status=200,
    )
    responses.add(
        responses.GET,
        "https://raw.githubusercontent.com/acme/reexec-repo/main/README.md",
        body="# reexec-repo",
        status=200,
    )

    assert main(["--capability", "audio", "--db", str(db_path)]) == 0
    first_row = _screening_row(db_path, repo_id)
    assert first_row[0] == "sobrevivente"

    responses.calls.reset()
    assert main(["--capability", "audio", "--db", str(db_path)]) == 0

    assert len(responses.calls) == 0, "reexecucao sem mudanca de metadados nao deveria chamar a API"
    second_row = _screening_row(db_path, repo_id)
    assert second_row == first_row, "resultado deveria ser reaproveitado sem alteracao (FR-012)"


@responses.activate
def test_metadata_change_triggers_full_reevaluation(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    repo_id = _seed_repo(db_path, pushed_at="2020-01-01T00:00:00Z")  # defasado -> descartado

    assert main(["--capability", "audio", "--db", str(db_path)]) == 0
    first_row = _screening_row(db_path, repo_id)
    assert first_row[0] == "descartado"
    assert first_row[1] == "sem_atividade_recente"
    assert len(responses.calls) == 0, "criterio so-de-metadados nao chama a API"

    # mantenedor voltou a commitar: pushed_at mudou -> reavaliacao completa (FR-013)
    _seed_repo(db_path, pushed_at="2026-07-01T00:00:00Z")

    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/reexec-repo",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/reexec-repo/contents",
        json=_README_RESPONSE,
        status=200,
    )
    responses.add(
        responses.GET,
        "https://raw.githubusercontent.com/acme/reexec-repo/main/README.md",
        body="# reexec-repo",
        status=200,
    )

    assert main(["--capability", "audio", "--db", str(db_path)]) == 0
    second_row = _screening_row(db_path, repo_id)
    assert second_row[0] == "sobrevivente"
    assert second_row[3] == "2026-07-01T00:00:00Z"
