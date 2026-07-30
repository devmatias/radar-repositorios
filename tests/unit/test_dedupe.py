"""Unit tests de dedupe.py: agrupamento de forks confirmados (T004) e sinalização de duplicidade
não verificável por nome (T015)."""

from __future__ import annotations

import responses

from radar.dedupe import flag_suspected_duplicates, group_confirmed_forks
from radar.github import GitHubClient
from radar.store import PublicationRepo


def _repo(repo_id, owner, name, stars=10, pushed_at="2026-07-01T00:00:00Z"):
    return PublicationRepo(
        repo_id=repo_id,
        owner=owner,
        name=name,
        url=f"https://github.com/{owner}/{name}",
        license_spdx="MIT",
        stars=stars,
        pushed_at=pushed_at,
        collected_at="2026-07-01T00:00:00Z",
    )


@responses.activate
def test_confirmed_fork_pair_keeps_higher_stars(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    client = GitHubClient()
    original = _repo(1, "upstream", "tool", stars=100)
    fork = _repo(2, "acme", "tool", stars=10)

    responses.add(
        responses.GET,
        "https://api.github.com/repos/upstream/tool",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/tool",
        json={
            "fork": True,
            "default_branch": "main",
            "parent": {"full_name": "upstream/tool", "default_branch": "main"},
        },
        status=200,
    )

    groups, ungrouped = group_confirmed_forks(client, [original, fork])

    assert len(groups) == 1
    assert groups[0].winner_repo_id == 1
    assert groups[0].superseded_repo_ids == [2]
    assert ungrouped == set()


@responses.activate
def test_tie_break_uses_pushed_at_then_repo_id(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    client = GitHubClient()
    older = _repo(1, "upstream", "tool", stars=10, pushed_at="2026-01-01T00:00:00Z")
    newer_fork = _repo(2, "acme", "tool", stars=10, pushed_at="2026-06-01T00:00:00Z")

    responses.add(
        responses.GET,
        "https://api.github.com/repos/upstream/tool",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/tool",
        json={
            "fork": True,
            "default_branch": "main",
            "parent": {"full_name": "upstream/tool", "default_branch": "main"},
        },
        status=200,
    )

    groups, _ungrouped = group_confirmed_forks(client, [older, newer_fork])

    assert groups[0].winner_repo_id == 2, "mesmas estrelas -- push mais recente vence"


@responses.activate
def test_no_fork_relation_keeps_both_ungrouped(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    client = GitHubClient()
    repo_a = _repo(1, "acme", "tool-a")
    repo_b = _repo(2, "acme", "tool-b")

    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/tool-a",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/tool-b",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )

    groups, ungrouped = group_confirmed_forks(client, [repo_a, repo_b])

    assert groups == []
    assert ungrouped == {1, 2}


@responses.activate
def test_transitive_fork_chain_resolves_to_single_final_winner(monkeypatch):
    """A é fork de B, que é fork de C -- todos os três consolidam em C."""
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    client = GitHubClient()
    a = _repo(1, "acme", "tool", stars=5)
    b = _repo(2, "middle", "tool", stars=50)
    c = _repo(3, "root", "tool", stars=500)

    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/tool",
        json={
            "fork": True,
            "default_branch": "main",
            "parent": {"full_name": "middle/tool", "default_branch": "main"},
        },
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/middle/tool",
        json={
            "fork": True,
            "default_branch": "main",
            "parent": {"full_name": "root/tool", "default_branch": "main"},
        },
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/root/tool",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )

    groups, ungrouped = group_confirmed_forks(client, [a, b, c])

    assert len(groups) == 1
    assert groups[0].winner_repo_id == 3
    assert set(groups[0].superseded_repo_ids) == {1, 2}
    assert ungrouped == set()


@responses.activate
def test_isolated_get_repo_failure_does_not_group_and_does_not_crash(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    client = GitHubClient()
    repo_a = _repo(1, "acme", "tool-a")
    repo_b = _repo(2, "acme", "tool-b")

    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/tool-a",
        body=ConnectionError("falha de rede simulada"),
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/tool-b",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )

    groups, ungrouped = group_confirmed_forks(client, [repo_a, repo_b])

    assert groups == []
    assert ungrouped == {1, 2}


@responses.activate
def test_fork_whose_parent_is_not_in_evaluated_set_is_not_grouped(monkeypatch):
    """Fork confirmado, mas o repositório original nunca foi avaliado (não está no conjunto) --
    nada para consolidar, o fork segue como se não tivesse par."""
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    client = GitHubClient()
    fork = _repo(1, "acme", "tool")

    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/tool",
        json={
            "fork": True,
            "default_branch": "main",
            "parent": {"full_name": "upstream/tool-not-evaluated", "default_branch": "main"},
        },
        status=200,
    )

    groups, ungrouped = group_confirmed_forks(client, [fork])

    assert groups == []
    assert ungrouped == {1}


def test_flag_suspected_duplicates_matches_normalized_name():
    repo_a = _repo(1, "acme", "speech-kit")
    repo_b = _repo(2, "other", "Speech_Kit")
    repo_c = _repo(3, "third", "unrelated-tool")

    flagged = flag_suspected_duplicates([repo_a, repo_b, repo_c], {1, 2, 3})

    assert flagged[1] == [2]
    assert flagged[2] == [1]
    assert 3 not in flagged


def test_flag_suspected_duplicates_ignores_already_grouped_repos():
    repo_a = _repo(1, "acme", "speech-kit")
    repo_b = _repo(2, "other", "speech-kit")

    flagged = flag_suspected_duplicates([repo_a, repo_b], ungrouped_repo_ids={1})

    assert flagged == {}, "repo_b nao esta em ungrouped -- ja foi resolvido por fork confirmado"


def test_flag_suspected_duplicates_different_names_not_flagged():
    repo_a = _repo(1, "acme", "speech-kit")
    repo_b = _repo(2, "other", "video-editor")

    flagged = flag_suspected_duplicates([repo_a, repo_b], {1, 2})

    assert flagged == {}
