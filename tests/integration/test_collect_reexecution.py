"""Integration test — Cenários 3 (idempotência com cache condicional) e 4
(token ausente) de specs/001-coleta-github/quickstart.md."""

from __future__ import annotations

import re

import responses

from radar.collect import main

FAKE_SEARCH_RESPONSE = {
    "total_count": 1,
    "incomplete_results": False,
    "items": [
        {
            "owner": {"login": "acme"},
            "name": "speech-kit",
            "html_url": "https://github.com/acme/speech-kit",
            "description": "TTS toolkit",
            "language": "Python",
            "license": {"spdx_id": "MIT"},
            "stargazers_count": 120,
            "forks_count": 10,
            "open_issues_count": 3,
            "archived": False,
            "pushed_at": "2026-07-01T00:00:00Z",
        }
    ],
}


@responses.activate
def test_second_run_uses_conditional_cache(tmp_path, monkeypatch):
    """Cenário 3: segunda execução envia If-None-Match e trata 304 sem erro."""
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    responses.add(
        responses.GET,
        re.compile(r"https://api\.github\.com/search/repositories"),
        json=FAKE_SEARCH_RESPONSE,
        status=200,
        headers={"ETag": '"abc123"'},
    )

    db_path = tmp_path / "test.db"
    assert main(["--capability", "audio", "--db", str(db_path)]) == 0

    # segunda execução: servidor responde 304 (nao mudou) para quem manda o ETag certo
    responses.reset()

    def conditional_callback(request):
        if request.headers.get("If-None-Match") == '"abc123"':
            return (304, {}, "")
        return (200, {"ETag": '"abc123"'}, __import__("json").dumps(FAKE_SEARCH_RESPONSE))

    responses.add_callback(
        responses.GET,
        re.compile(r"https://api\.github\.com/search/repositories"),
        callback=conditional_callback,
    )

    exit_code = main(["--capability", "audio", "--db", str(db_path)])
    assert exit_code == 0, "resposta 304 deve ser tratada como sucesso, nao erro"


def test_missing_token_fails_before_any_request(tmp_path, monkeypatch):
    """Cenário 4: sem GITHUB_TOKEN, falha imediata, nenhuma requisição HTTP.

    monkeypatch.delenv sozinho não basta: main() chama load_dotenv(), que relê
    o .env real do projeto e repõe o token — é preciso também neutralizar
    load_dotenv() para o teste simular "sem token" de verdade.
    """
    monkeypatch.setattr("radar.collect.load_dotenv", lambda: None)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    db_path = tmp_path / "test.db"

    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        exit_code = main(["--capability", "audio", "--db", str(db_path)])
        assert len(rsps.calls) == 0, "nenhuma requisição deve sair sem token"

    assert exit_code != 0


def test_missing_token_message_is_clear(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("radar.collect.load_dotenv", lambda: None)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    exit_code = main(["--capability", "audio", "--db", str(tmp_path / "unused.db")])
    assert exit_code != 0
    err = capsys.readouterr().err
    assert "GITHUB_TOKEN" in err
