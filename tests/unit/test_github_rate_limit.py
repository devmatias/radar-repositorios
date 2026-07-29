"""Testes unitários dos caminhos de rate limit primário e secundário de
GitHubClient.get_json (research.md §2). time.sleep é mockado — estes testes
não esperam de verdade."""

from __future__ import annotations

import time

import responses

from radar.github import GitHubClient


@responses.activate
def test_primary_limit_sleeps_until_reset_then_succeeds(monkeypatch):
    reset_at = int(time.time()) + 42
    responses.add(
        responses.GET,
        "https://api.github.com/search/repositories",
        status=403,
        headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": str(reset_at)},
    )
    responses.add(
        responses.GET,
        "https://api.github.com/search/repositories",
        json={"items": []},
        status=200,
    )

    sleeps: list[float] = []
    monkeypatch.setattr(time, "sleep", lambda s: sleeps.append(s))

    client = GitHubClient(token="fake")
    body = client.get_json("https://api.github.com/search/repositories", {"q": "x"})

    assert body == {"items": []}
    assert len(sleeps) == 1
    assert sleeps[0] <= 42  # nunca dorme mais do que o necessário até o reset


@responses.activate
def test_secondary_limit_respects_retry_after_then_succeeds(monkeypatch):
    responses.add(
        responses.GET,
        "https://api.github.com/search/repositories",
        status=403,
        headers={"retry-after": "17"},  # sem x-ratelimit-remaining=0 -> limite secundario
    )
    responses.add(
        responses.GET,
        "https://api.github.com/search/repositories",
        json={"items": []},
        status=200,
    )

    sleeps: list[float] = []
    monkeypatch.setattr(time, "sleep", lambda s: sleeps.append(s))

    client = GitHubClient(token="fake")
    body = client.get_json("https://api.github.com/search/repositories", {"q": "x"})

    assert body == {"items": []}
    assert sleeps == [17.0], "deve respeitar retry-after exatamente, nao um backoff proprio"


@responses.activate
def test_secondary_limit_gives_up_after_max_attempts(monkeypatch):
    for _ in range(10):
        responses.add(
            responses.GET,
            "https://api.github.com/search/repositories",
            status=403,
            headers={},  # sem retry-after nem x-ratelimit-remaining=0
        )

    monkeypatch.setattr(time, "sleep", lambda s: None)

    client = GitHubClient(token="fake")
    try:
        client.get_json("https://api.github.com/search/repositories", {"q": "x"})
        raised = False
    except Exception:
        raised = True

    assert raised, "apos o teto de tentativas, o erro deve propagar (nao loop infinito)"
