"""Integration test — Cenário 2 de specs/004-curadoria/quickstart.md: ficha gerada para
avaliação completa e para avaliação sem notas opcionais (T009, US2)."""

from __future__ import annotations

import responses

from radar.curate import main
from radar.store import RepoMetadata, connect, save_evaluation, upsert_repo


def _seed(db_path, owner, name, *, with_notes, capability_slug="audio"):
    conn = connect(db_path)
    repo = RepoMetadata(
        owner=owner,
        name=name,
        url=f"https://github.com/{owner}/{name}",
        description="repo de teste",
        language="Python",
        license_spdx="MIT",
        stars=10,
        forks=0,
        contributors=None,
        open_issues=0,
        archived=False,
        pushed_at="2026-07-01T00:00:00Z",
    )
    repo_id = upsert_repo(conn, repo)
    kwargs = dict(
        decision="adotar",
        reason="fit alto, sem bloqueios",
        pushed_at_snapshot=repo.pushed_at,
        archived_snapshot=False,
        license_snapshot=repo.license_spdx,
    )
    if with_notes:
        kwargs["tech_notes"] = "Ferramenta de TTS, roda local."
        kwargs["business_notes"] = "Mantenedor único (bus factor 1)."
    save_evaluation(conn, repo_id, capability_slug, **kwargs)
    conn.close()


@responses.activate
def test_ficha_generated_with_and_without_optional_notes(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    docs_dir = tmp_path / "docs"

    _seed(db_path, "acme", "with-notes", with_notes=True)
    _seed(db_path, "acme", "no-notes", with_notes=False)

    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/with-notes",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/no-notes",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )

    exit_code = main(["--capability", "audio", "--db", str(db_path), "--docs-dir", str(docs_dir)])
    assert exit_code == 0

    repos_dir = docs_dir / "repos"

    with_notes_content = (repos_dir / "acme__with-notes.md").read_text(encoding="utf-8")
    assert "**Repositório**: acme/with-notes" in with_notes_content
    assert "**URL**: https://github.com/acme/with-notes" in with_notes_content
    assert "**Capacidade**: audio" in with_notes_content
    assert "**Decisão**: adotar" in with_notes_content
    assert "**Licença**: MIT" in with_notes_content
    assert "**Última coleta**:" in with_notes_content
    assert "Ferramenta de TTS" in with_notes_content
    assert "bus factor 1" in with_notes_content

    no_notes_content = (repos_dir / "acme__no-notes.md").read_text(encoding="utf-8")
    assert "fit alto, sem bloqueios" in no_notes_content
    assert "Nenhum registrado." in no_notes_content


@responses.activate
def test_reexecution_overwrites_ficha_with_latest_content(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    docs_dir = tmp_path / "docs"
    conn = connect(db_path)
    repo = RepoMetadata(
        owner="acme",
        name="repo-x",
        url="https://github.com/acme/repo-x",
        description=None,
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
    save_evaluation(
        conn,
        repo_id,
        "audio",
        decision="observar",
        reason="primeira avaliação",
        pushed_at_snapshot=repo.pushed_at,
        archived_snapshot=False,
        license_snapshot="MIT",
    )
    conn.close()

    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/repo-x",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )
    assert main(["--capability", "audio", "--db", str(db_path), "--docs-dir", str(docs_dir)]) == 0
    first_content = (docs_dir / "repos" / "acme__repo-x.md").read_text(encoding="utf-8")
    assert "primeira avaliação" in first_content

    conn = connect(db_path)
    save_evaluation(
        conn,
        repo_id,
        "audio",
        decision="adotar",
        reason="segunda avaliação, mais recente",
        pushed_at_snapshot=repo.pushed_at,
        archived_snapshot=False,
        license_snapshot="MIT",
    )
    conn.close()

    responses.reset()
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/repo-x",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )
    assert main(["--capability", "audio", "--db", str(db_path), "--docs-dir", str(docs_dir)]) == 0
    second_content = (docs_dir / "repos" / "acme__repo-x.md").read_text(encoding="utf-8")
    assert "segunda avaliação, mais recente" in second_content
    assert "primeira avaliação" not in second_content
