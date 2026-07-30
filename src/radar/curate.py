"""CLI de curadoria — contrato em specs/004-curadoria/contracts/cli.md.

Uso: python -m radar.curate [--capability <slug>] [--db <caminho>] [--docs-dir <caminho>]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

from radar.capabilities import CAPABILITIES_BY_SLUG
from radar.dedupe import flag_suspected_duplicates, group_confirmed_forks
from radar.github import GitHubClient, MissingTokenError
from radar.report import render_ficha, render_radar
from radar.store import connect, get_current_evaluations, get_repo_for_publication

DEFAULT_DB_PATH = "data/radar.db"
DEFAULT_DOCS_DIR = "docs"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="radar.curate")
    parser.add_argument(
        "--capability",
        choices=sorted(CAPABILITIES_BY_SLUG),
        default=None,
        help="publica só as fichas desta capacidade; docs/radar.md sempre agrega tudo",
    )
    parser.add_argument(
        "--db",
        default=DEFAULT_DB_PATH,
        help=f"caminho do banco SQLite (default: {DEFAULT_DB_PATH})",
    )
    parser.add_argument(
        "--docs-dir",
        default=DEFAULT_DOCS_DIR,
        help=f"raiz onde repos/ e radar.md são escritos (default: {DEFAULT_DOCS_DIR})",
    )
    return parser


def _ficha_filename(owner: str, name: str, capability_slug: str, *, needs_suffix: bool) -> str:
    base = f"{owner}__{name}"
    if needs_suffix:
        base += f"__{capability_slug}"
    return base + ".md"


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    args = _build_parser().parse_args(argv)
    conn = connect(args.db)

    try:
        try:
            client = GitHubClient(conn=conn)
        except MissingTokenError as exc:
            print(str(exc), file=sys.stderr)
            return 1

        # Universo completo (todas as capacidades) -- fork é propriedade do repositório, não da
        # capacidade (research.md §2, achado do /speckit-analyze).
        all_current = get_current_evaluations(conn)
        repo_ids = sorted({repo_id for repo_id, _cap, _ev in all_current})
        publication_repos = {
            repo_id: get_repo_for_publication(conn, repo_id) for repo_id in repo_ids
        }

        groups, ungrouped_ids = group_confirmed_forks(client, list(publication_repos.values()))
        superseded_ids = {loser for group in groups for loser in group.superseded_repo_ids}
        consolidated_notes = {
            group.winner_repo_id: [
                f"{publication_repos[loser_id].owner}/{publication_repos[loser_id].name}"
                for loser_id in group.superseded_repo_ids
            ]
            for group in groups
        }

        suspected = flag_suspected_duplicates(list(publication_repos.values()), ungrouped_ids)

        # Pares pós-dedup: exclui os "perdedores" -- usado tanto pelas fichas quanto pelo radar
        # consolidado, para os dois artefatos ficarem consistentes entre si (achado I1).
        surviving_pairs = [
            (repo_id, capability_slug, evaluation)
            for repo_id, capability_slug, evaluation in all_current
            if repo_id not in superseded_ids
        ]

        # --capability só decide quais pares pós-dedup geram ficha nesta execução.
        pairs_to_publish = (
            [pair for pair in surviving_pairs if pair[1] == args.capability]
            if args.capability
            else surviving_pairs
        )

        capabilities_per_repo: dict[int, int] = {}
        for repo_id, _capability_slug, _evaluation in surviving_pairs:
            capabilities_per_repo[repo_id] = capabilities_per_repo.get(repo_id, 0) + 1

        docs_dir = Path(args.docs_dir)
        repos_dir = docs_dir / "repos"
        repos_dir.mkdir(parents=True, exist_ok=True)

        fichas_published = 0
        for repo_id, capability_slug, evaluation in pairs_to_publish:
            repo = publication_repos[repo_id]
            duplicate_names = [
                f"{publication_repos[other_id].owner}/{publication_repos[other_id].name}"
                for other_id in suspected.get(repo_id, [])
            ]
            content = render_ficha(
                repo,
                evaluation,
                capability_slug,
                consolidated_from=consolidated_notes.get(repo_id),
                suspected_duplicates=duplicate_names or None,
            )
            filename = _ficha_filename(
                repo.owner,
                repo.name,
                capability_slug,
                needs_suffix=capabilities_per_repo.get(repo_id, 1) > 1,
            )
            (repos_dir / filename).write_text(content, encoding="utf-8")
            fichas_published += 1

        # docs/radar.md sempre agrega TUDO (surviving_pairs pós-dedup), nunca filtrado por
        # --capability desta execução (contracts/cli.md).
        adopted_by_capability: dict[str, list] = {}
        for repo_id, capability_slug, evaluation in surviving_pairs:
            if evaluation.decision != "adotar":
                continue
            adopted_by_capability.setdefault(capability_slug, []).append(
                (publication_repos[repo_id], evaluation)
            )
        (docs_dir / "radar.md").write_text(render_radar(adopted_by_capability), encoding="utf-8")

        total_adopted = sum(len(entries) for entries in adopted_by_capability.values())
        total_capabilities = len(adopted_by_capability)
        consolidated_count = sum(len(group.superseded_repo_ids) for group in groups)
        flagged_count = len(suspected)

        slug_label = args.capability or "total"
        print(
            f"{slug_label}: {fichas_published} fichas publicadas, {consolidated_count} "
            f"consolidadas por dedup, {flagged_count} sinalizadas como possível duplicata"
        )
        print(
            f"docs/radar.md atualizado com {total_adopted} repositórios adotados "
            f"em {total_capabilities} capacidades"
        )

        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
