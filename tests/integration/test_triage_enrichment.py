"""Integration test — Cenário 2 de specs/002-triagem/quickstart.md:
enriquecimento de um sobrevivente, com ausência de arquivo tratada sem erro
(T012, US2)."""

from __future__ import annotations

import sqlite3

import responses

from radar.store import RepoMetadata, connect, link_repo_capability, upsert_repo
from radar.triage import main


def _seed_repo(db_path):
    conn = connect(db_path)
    try:
        repo = RepoMetadata(
            owner="acme",
            name="no-manifest-repo",
            url="https://github.com/acme/no-manifest-repo",
            description="repo sem manifesto reconhecido",
            language="Rust",
            license_spdx="MIT",
            stars=5,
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


@responses.activate
def test_survivor_gets_enriched_with_explicit_absence(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-no-scope")
    db_path = tmp_path / "test.db"
    repo_id = _seed_repo(db_path)

    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/no-manifest-repo",
        json={"fork": False, "default_branch": "main"},
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/acme/no-manifest-repo/contents",
        json=[
            {
                "name": "README.md",
                "type": "file",
                "download_url": "https://raw.githubusercontent.com/acme/no-manifest-repo/main/README.md",
            },
            {
                "name": "Cargo.toml",
                "type": "file",
                "download_url": "https://raw.githubusercontent.com/acme/no-manifest-repo/main/Cargo.toml",
            },
        ],
        status=200,
    )
    responses.add(
        responses.GET,
        "https://raw.githubusercontent.com/acme/no-manifest-repo/main/README.md",
        body="# no-manifest-repo",
        status=200,
    )

    exit_code = main(["--capability", "audio", "--db", str(db_path)])
    assert exit_code == 0

    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT readme_present, readme_text, license_present, manifest_present, "
            "manifest_filename, enriched_at FROM enriched_content WHERE repo_id = ?",
            (repo_id,),
        ).fetchone()
    finally:
        conn.close()

    assert row is not None, "sobrevivente deveria ter enriched_content"
    (
        readme_present,
        readme_text,
        license_present,
        manifest_present,
        manifest_filename,
        enriched_at,
    ) = row
    assert readme_present == 1
    assert readme_text == "# no-manifest-repo"
    assert license_present == 0, "sem LICENSE — ausência explícita, não erro (FR-009)"
    assert manifest_present == 0, "Cargo.toml não é manifesto reconhecido nesta feature"
    assert manifest_filename is None
    assert enriched_at, "enriched_at nunca pode ficar vazio (Princípio III)"

    # apenas duas chamadas de rede vieram do CDN (README) — nenhuma chamada de
    # clonagem foi feita em nenhum momento (FR-010): as unicas 3 URLs
    # registradas em `responses` sao api.github.com (detalhe+contents) e
    # raw.githubusercontent.com (README) — nunca um endpoint de clone/tarball.
    called_urls = {call.request.url.split("?")[0] for call in responses.calls}
    assert all(
        "codeload.github.com" not in url and not url.endswith(".git") for url in called_urls
    )
