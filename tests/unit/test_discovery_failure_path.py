"""Testes do caminho de falha (FR-009): uma busca que quebra nunca derruba a
execução, e nunca aparece com a mesma contagem de uma busca vazia (FR-011)."""

from __future__ import annotations

import re

import responses

from radar.collect import main
from radar.discovery import collect_capability
from radar.github import GitHubClient
from radar.store import connect


@responses.activate
def test_collect_capability_marks_failure_without_raising(tmp_path):
    responses.add(
        responses.GET,
        re.compile(r"https://api\.github\.com/search/repositories"),
        status=500,
    )

    conn = connect(tmp_path / "test.db")
    client = GitHubClient(token="fake", conn=conn)

    result = collect_capability(client, conn, "audio")

    assert result["status"] == "falhou"
    assert result["error_message"]
    assert "candidates_found" not in result or result.get("candidates_found") is None
    conn.close()


@responses.activate
def test_cli_summary_distinguishes_failure_from_zero_results(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    responses.add(
        responses.GET,
        re.compile(r"https://api\.github\.com/search/repositories"),
        status=500,
    )

    db_path = tmp_path / "test.db"
    exit_code = main(["--capability", "audio", "--db", str(db_path)])

    assert exit_code == 0, "falha de uma capacidade não deve abortar o processo (FR-009)"


@responses.activate
def test_cli_summary_line_format_on_failure(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    responses.add(
        responses.GET,
        re.compile(r"https://api\.github\.com/search/repositories"),
        status=500,
    )

    db_path = tmp_path / "test.db"
    main(["--capability", "audio", "--db", str(db_path)])

    out = capsys.readouterr().out.strip()
    assert re.match(r"^audio: falhou — .+$", out), (
        f"linha de falha deve seguir o formato do contrato, veio: {out!r}"
    )
    assert "0 candidatos" not in out, (
        "falha nunca pode aparecer como '0 candidatos' — essa é exatamente a "
        "ambiguidade que a Clarification de FR-011 resolveu"
    )
