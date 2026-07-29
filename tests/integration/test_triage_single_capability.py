"""Integration test — Cenário 1 de specs/002-triagem/quickstart.md: cada
critério de descarte produz o motivo esperado, e um repositório limpo
sobrevive (T006, US1)."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

import responses

from radar.store import RepoMetadata, connect, link_repo_capability, upsert_repo
from radar.triage import main

_OLD_PUSH = (datetime.now(UTC) - timedelta(days=400)).strftime("%Y-%m-%dT%H:%M:%SZ")
_RECENT_PUSH = "2026-07-01T00:00:00Z"


def _repo(owner, name, **overrides):
    defaults = dict(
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
        pushed_at=_RECENT_PUSH,
    )
    defaults.update(overrides)
    return RepoMetadata(**defaults)


def _seed(db_path):
    conn = connect(db_path)
    try:
        repos = [
            _repo("acme", "archived-repo", archived=True),
            _repo("acme", "stale-repo", pushed_at=_OLD_PUSH),
            _repo("acme", "agpl-repo", license_spdx="AGPL-3.0-only"),
            _repo("acme", "no-readme-repo"),
            _repo("acme", "pure-fork"),
            _repo("acme", "clean-repo"),
        ]
        for repo in repos:
            repo_id = upsert_repo(conn, repo)
            link_repo_capability(conn, repo_id, "audio")
    finally:
        conn.close()


@responses.activate
def test_each_discard_criterion_and_a_survivor(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    _seed(db_path)

    # no-readme-repo: nao e fork, mas contents nao tem nenhuma entrada "readme*"
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/no-readme-repo",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/no-readme-repo/contents",
        json=[
            {
                "name": "setup.py",
                "type": "file",
                "download_url": "https://raw.githubusercontent.com/acme/no-readme-repo/main/setup.py",
            }
        ],
        status=200,
    )

    # pure-fork: fork sem nenhum commit proprio (ahead_by == 0)
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/pure-fork",
        json={
            "fork": True,
            "default_branch": "main",
            "parent": {"full_name": "upstream/original", "default_branch": "main"},
        },
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/pure-fork/compare/upstream:main...acme:main",
        json={"ahead_by": 0},
        status=200,
    )

    # clean-repo: sobrevive
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/clean-repo",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/clean-repo/contents",
        json=[
            {
                "name": "README.md",
                "type": "file",
                "download_url": "https://raw.githubusercontent.com/acme/clean-repo/main/README.md",
            }
        ],
        status=200,
    )
    responses.add(
        responses.GET,
        "https://raw.githubusercontent.com/acme/clean-repo/main/README.md",
        body="# clean-repo",
        status=200,
    )

    exit_code = main(["--capability", "audio", "--db", str(db_path)])
    assert exit_code == 0

    conn = sqlite3.connect(db_path)
    try:
        results = dict(
            conn.execute(
                "SELECT r.name, s.status || ':' || COALESCE(s.reason, '') "
                "FROM repos r JOIN screening_results s ON s.repo_id = r.id"
            ).fetchall()
        )
    finally:
        conn.close()

    assert results["archived-repo"] == "descartado:arquivado"
    assert results["stale-repo"] == "descartado:sem_atividade_recente"
    assert results["agpl-repo"] == "descartado:licenca_incompativel"
    assert results["no-readme-repo"] == "descartado:sem_readme"
    assert results["pure-fork"] == "descartado:fork_sem_contribuicao_propria"
    assert results["clean-repo"] == "sobrevivente:"
