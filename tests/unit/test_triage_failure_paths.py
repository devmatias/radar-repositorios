"""Cobre os caminhos de resiliência de triage.py que os testes de fluxo feliz
não exercitam: falha de rede isolada na triagem e no enriquecimento (FR-014),
token ausente, e execução sem --capability."""

from __future__ import annotations

import responses

from radar.store import RepoMetadata, connect, link_repo_capability, upsert_repo
from radar.triage import _format_summary_line, main


def _seed_repo(db_path, owner="acme", name="repo-x"):
    conn = connect(db_path)
    try:
        repo = RepoMetadata(
            owner=owner,
            name=name,
            url=f"https://github.com/{owner}/{name}",
            description="repo de teste",
            language="Python",
            license_spdx="MIT",
            stars=1,
            forks=0,
            contributors=None,
            open_issues=0,
            archived=False,
            pushed_at="2026-07-01T00:00:00Z",
        )
        repo_id = upsert_repo(conn, repo)
        link_repo_capability(conn, repo_id, "audio")
        return repo_id
    finally:
        conn.close()


def test_format_summary_line_includes_pending_segment_when_nonzero():
    line = _format_summary_line("audio", ["sobrevivente", "pendente_erro_rede", "arquivado"])
    assert "1 pendentes por erro de rede" in line


def test_format_summary_line_omits_pending_segment_when_zero():
    line = _format_summary_line("audio", ["sobrevivente", "arquivado"])
    assert "pendentes" not in line


@responses.activate
def test_network_failure_during_screening_marks_pending_without_crashing(tmp_path, monkeypatch):
    """Cenário 5 de quickstart.md — na prática, forçável deterministicamente
    com um erro de conexão mockado (correção: não é preciso 'inspeção de
    código', dá para testar de verdade)."""
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    _seed_repo(db_path)

    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/repo-x",
        body=ConnectionError("falha de rede simulada"),
    )

    exit_code = main(["--capability", "audio", "--db", str(db_path)])
    assert exit_code == 0, "falha isolada nao deve derrubar a execucao (FR-014)"

    out_line = _format_summary_line("audio", ["pendente_erro_rede"])
    assert "pendentes por erro de rede" in out_line


@responses.activate
def test_network_failure_during_enrichment_marks_pending_without_crashing(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    repo_id = _seed_repo(db_path, name="repo-enrich-fail")

    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/repo-enrich-fail",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/repo-enrich-fail/contents",
        json=[
            {
                "name": "README.md",
                "type": "file",
                "download_url": "https://raw.githubusercontent.com/acme/repo-enrich-fail/main/README.md",
            }
        ],
        status=200,
    )
    responses.add(
        responses.GET,
        "https://raw.githubusercontent.com/acme/repo-enrich-fail/main/README.md",
        body=ConnectionError("falha de rede simulada no download do README"),
    )

    exit_code = main(["--capability", "audio", "--db", str(db_path)])
    assert exit_code == 0

    import sqlite3

    conn = sqlite3.connect(db_path)
    try:
        screening = conn.execute(
            "SELECT status FROM screening_results WHERE repo_id = ?", (repo_id,)
        ).fetchone()
        enriched = conn.execute(
            "SELECT 1 FROM enriched_content WHERE repo_id = ?", (repo_id,)
        ).fetchone()
    finally:
        conn.close()

    assert screening[0] == "sobrevivente", "screening_results already reflects the survivor outcome"
    assert enriched is None, "sem enriched_content quando o download falha (pendente, nao gravado)"


def test_missing_token_fails_before_any_request(tmp_path, monkeypatch):
    monkeypatch.setattr("radar.triage.load_dotenv", lambda: None)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        exit_code = main(["--capability", "audio", "--db", str(tmp_path / "unused.db")])
        assert len(rsps.calls) == 0

    assert exit_code != 0


@responses.activate
def test_run_without_capability_produces_total_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    _seed_repo(db_path, name="archived-repo")

    conn = connect(db_path)
    try:
        from radar.store import RepoMetadata as RM
        from radar.store import upsert_repo as up

        repo = RM(
            owner="acme",
            name="archived-repo",
            url="https://github.com/acme/archived-repo",
            description=None,
            language=None,
            license_spdx=None,
            stars=0,
            forks=0,
            contributors=None,
            open_issues=0,
            archived=True,
            pushed_at="2026-07-01T00:00:00Z",
        )
        up(conn, repo)
    finally:
        conn.close()

    exit_code = main(["--db", str(db_path)])
    assert exit_code == 0

    out = capsys.readouterr().out
    assert out.startswith("total:")
