"""Unit tests dos critérios só-de-metadados de filters.py (T004, US1).

Fork (T008) e README ausente (T009) exigem chamada de rede mockada — cobertos
em tests/integration/test_triage_single_capability.py (T006), não aqui.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import responses

from radar.filters import is_license_blocked, is_stale, screen_repository
from radar.github import GitHubClient
from radar.store import RepoMetadata


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def test_is_stale_true_for_push_over_12_months_ago():
    old_push = _iso(datetime.now(UTC) - timedelta(days=400))
    assert is_stale(old_push) is True


def test_is_stale_false_for_recent_push():
    recent_push = _iso(datetime.now(UTC) - timedelta(days=10))
    assert is_stale(recent_push) is False


def test_is_stale_false_when_pushed_at_missing():
    assert is_stale(None) is False


def test_license_blocked_for_agpl_family():
    assert is_license_blocked("AGPL-3.0-only") is True
    assert is_license_blocked("AGPL-3.0-or-later") is True


def test_license_blocked_for_business_source_license():
    assert is_license_blocked("BUSL-1.1") is True


def test_license_blocked_for_sspl():
    assert is_license_blocked("SSPL-1.0") is True


def test_license_blocked_for_nc_suffix():
    assert is_license_blocked("CC-BY-NC-4.0") is True


def test_license_not_blocked_for_permissive_license():
    assert is_license_blocked("MIT") is False
    assert is_license_blocked("Apache-2.0") is False
    assert is_license_blocked("BSD-3-Clause") is False


def test_license_not_blocked_when_unknown():
    """Assumption do spec.md: licença desconhecida não é bloqueada aqui — vai
    para julgamento humano/LLM no scoring (feature 003)."""
    assert is_license_blocked(None) is False
    assert is_license_blocked("NOASSERTION") is False


def test_license_not_blocked_for_unlisted_copyleft():
    """MPL-2.0/LGPL não estão na lista de bloqueio explícita (research.md §3)."""
    assert is_license_blocked("MPL-2.0") is False
    assert is_license_blocked("LGPL-3.0-only") is False


def _fork_repo(name="orphan-fork"):
    return RepoMetadata(
        owner="acme",
        name=name,
        url=f"https://github.com/acme/{name}",
        description=None,
        language="Python",
        license_spdx="MIT",
        stars=0,
        forks=0,
        contributors=None,
        open_issues=0,
        archived=False,
        pushed_at="2026-07-01T00:00:00Z",
    )


@responses.activate
def test_fork_with_incomplete_parent_info_is_not_discarded(monkeypatch):
    """Edge case do spec.md: repositório original apagado/renomeado — sem
    parent.full_name/default_branch, não há como comparar; não descarta por
    suposição."""
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    client = GitHubClient()
    repo = _fork_repo()

    responses.add(
        responses.GET,
        f"https://api.github.com/repos/acme/{repo.name}",
        json={"fork": True, "default_branch": "main", "parent": {}},
        status=200,
    )
    responses.add(
        responses.GET,
        f"https://api.github.com/repos/acme/{repo.name}/contents",
        json=[
            {
                "name": "README.md",
                "type": "file",
                "download_url": "https://raw.githubusercontent.com/x/README.md",
            }
        ],
        status=200,
    )

    outcome = screen_repository(client, repo)
    assert outcome.status == "sobrevivente"


@responses.activate
def test_fork_with_failing_compare_is_not_discarded(monkeypatch):
    """Edge case do spec.md: chamada de compare falha (ex.: histórico
    divergente sem ancestral comum) — sem evidência, segue sobrevivente."""
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    client = GitHubClient()
    repo = _fork_repo(name="diverged-fork")

    responses.add(
        responses.GET,
        f"https://api.github.com/repos/acme/{repo.name}",
        json={
            "fork": True,
            "default_branch": "main",
            "parent": {"full_name": "upstream/original", "default_branch": "main"},
        },
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/diverged-fork/compare/upstream:main...acme:main",
        status=404,
    )
    responses.add(
        responses.GET,
        f"https://api.github.com/repos/acme/{repo.name}/contents",
        json=[
            {
                "name": "README.md",
                "type": "file",
                "download_url": "https://raw.githubusercontent.com/x/README.md",
            }
        ],
        status=200,
    )

    outcome = screen_repository(client, repo)
    assert outcome.status == "sobrevivente"
