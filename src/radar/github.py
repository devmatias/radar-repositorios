"""Cliente da API oficial do GitHub: autenticacao, busca, rate limit, cache.

Nunca inspeciona HTML nem clona repositorio (constituicao, Principio IV).
"""

from __future__ import annotations

import os
import re
import sqlite3
import sys
import time
from urllib.parse import urlencode

import requests

from radar.store import RepoMetadata, get_cached_response, save_cached_response

API_BASE = "https://api.github.com"

# Limite secundario (abuso): teto de tentativas antes de desistir e propagar
# o erro — quem chama (discovery.collect_capability) trata isso como
# 'falhou' para aquela capacidade, sem derrubar a execucao inteira (FR-009).
MAX_SECONDARY_RETRY_ATTEMPTS = 3
SECONDARY_DEFAULT_WAIT_S = 60.0


class MissingTokenError(RuntimeError):
    """GITHUB_TOKEN nao definido no ambiente (FR-012)."""


class GitHubClient:
    """Sessao autenticada contra a API oficial do GitHub.

    Falha imediatamente na construcao se GITHUB_TOKEN nao estiver definido —
    nunca tenta prosseguir sem autenticacao (FR-012).
    """

    def __init__(self, token: str | None = None, conn: sqlite3.Connection | None = None) -> None:
        token = token if token is not None else os.environ.get("GITHUB_TOKEN")
        if not token:
            raise MissingTokenError(
                "GITHUB_TOKEN nao definido. Gere um token sem escopo em "
                "https://github.com/settings/tokens e defina a variavel de ambiente "
                "antes de rodar a coleta."
            )
        self._token = token
        self._conn = conn  # None desativa o cache persistente (ex.: testes isolados)
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
            }
        )

    def _cache_key(self, url: str, params: dict) -> str:
        return f"{url}?{urlencode(sorted(params.items()))}"

    def get_json(self, url: str, params: dict) -> dict | list:
        """GET com: cache condicional via ETag (FR-008, research.md §3), espera
        deterministica no limite primario, e backoff exponencial com teto no
        limite secundario (research.md §2)."""
        cache_key = self._cache_key(url, params)
        cached = get_cached_response(self._conn, cache_key) if self._conn else None

        headers = {}
        if cached:
            headers["If-None-Match"] = cached[0]

        secondary_attempt = 0
        while True:
            resp = self.session.get(url, params=params, headers=headers, timeout=15)

            if resp.status_code == 304 and cached:
                return cached[1]

            if resp.status_code in (403, 429):
                if resp.headers.get("x-ratelimit-remaining") == "0":
                    reset_at = int(resp.headers["x-ratelimit-reset"])
                    wait_s = max(0, reset_at - time.time())
                    print(
                        f"[radar] limite de requisicoes atingido — pausando ate "
                        f"{time.strftime('%H:%M:%S', time.localtime(reset_at))} ({wait_s:.0f}s)",
                        file=sys.stderr,
                    )
                    time.sleep(wait_s)
                    print("[radar] retomando apos a pausa", file=sys.stderr)
                    continue

                # limite secundario (abuso) — nao e o limite primario acima
                secondary_attempt += 1
                if secondary_attempt > MAX_SECONDARY_RETRY_ATTEMPTS:
                    resp.raise_for_status()
                retry_after = resp.headers.get("retry-after")
                wait_s = (
                    float(retry_after)
                    if retry_after
                    else SECONDARY_DEFAULT_WAIT_S * (2 ** (secondary_attempt - 1))
                )
                print(
                    f"[radar] limite secundario atingido — esperando {wait_s:.0f}s "
                    f"(tentativa {secondary_attempt}/{MAX_SECONDARY_RETRY_ATTEMPTS})",
                    file=sys.stderr,
                )
                time.sleep(wait_s)
                continue

            resp.raise_for_status()
            body = resp.json()
            etag = resp.headers.get("ETag")
            if etag and self._conn:
                save_cached_response(self._conn, cache_key, etag, body)
            return body


def get_repo(client: GitHubClient, owner: str, name: str) -> dict:
    """Detalhe completo do repositorio (fork/parent/default_branch), 002-triagem
    research.md §2. Ao contrario da Search API, este endpoint devolve ETag
    (research.md §5 de 002) — cache condicional funciona de verdade aqui."""
    return client.get_json(f"{API_BASE}/repos/{owner}/{name}", {})


def get_root_contents(client: GitHubClient, owner: str, name: str) -> list[dict]:
    """Lista a raiz do repositorio (nome, tipo, download_url) — resolve ao mesmo
    tempo "existe README?" e o ponto de partida do enriquecimento (research.md §1
    de 002-triagem). download_url ja aponta para raw.githubusercontent.com."""
    body = client.get_json(f"{API_BASE}/repos/{owner}/{name}/contents", {})
    return body if isinstance(body, list) else []


def compare_commits(client: GitHubClient, owner: str, name: str, basehead: str) -> dict:
    """Compara duas refs, formato 'OWNER:BASE...OWNER:HEAD' (research.md §2 de
    002-triagem) — usado para checar se um fork tem commits proprios (`ahead_by`)."""
    return client.get_json(f"{API_BASE}/repos/{owner}/{name}/compare/{basehead}", {})


def fetch_raw(client: GitHubClient, download_url: str) -> str:
    """Baixa o conteudo de um arquivo via raw.githubusercontent.com (nunca clona,
    FR-010 de 002-triagem). Este host nao expoe headers de rate limit — tratamento
    defensivo sem assumir ausencia de limite (research.md §4 de 002-triagem)."""
    resp = client.session.get(download_url, timeout=15)
    resp.raise_for_status()
    return resp.text


def _to_topic_slug(term: str) -> str:
    """Deriva um slug de topic candidato a partir de um termo livre.

    'text to speech' -> 'text-to-speech'. Se o topic nao existir no GitHub, a
    busca so retorna menos resultados — nao e erro (nenhum topic curado esta
    definido em CLAUDE.md §2, entao a derivacao mecanica e a alternativa
    razoavel a nao fazer busca por topic nenhuma, que FR-001 exige)."""
    slug = re.sub(r"[^a-z0-9]+", "-", term.lower()).strip("-")
    return slug


def _normalize(item: dict) -> RepoMetadata:
    """Mapeia um item da resposta da Search API para o schema de `repos` (FR-002)."""
    license_info = item.get("license") or {}
    return RepoMetadata(
        owner=item["owner"]["login"],
        name=item["name"],
        url=item["html_url"],
        description=item.get("description"),
        language=item.get("language"),
        license_spdx=license_info.get("spdx_id"),
        stars=item.get("stargazers_count"),
        forks=item.get("forks_count"),
        contributors=None,  # contagem precisa exige chamada extra — fora de escopo desta feature
        open_issues=item.get("open_issues_count"),
        archived=bool(item.get("archived", False)),
        pushed_at=item.get("pushed_at"),
    )


def search_repositories(client: GitHubClient, term: str) -> list[RepoMetadata]:
    """Busca por um termo de texto e pelo topic derivado dele (FR-001), via
    Search API exclusivamente (FR-006). Deduplica por (owner, name) dentro do
    proprio termo antes de retornar."""
    results: dict[tuple[str, str], RepoMetadata] = {}

    for query in (term, f"topic:{_to_topic_slug(term)}"):
        body = client.get_json(f"{API_BASE}/search/repositories", {"q": query, "per_page": 30})
        for item in body.get("items", []):
            repo = _normalize(item)
            results[(repo.owner, repo.name)] = repo

    return list(results.values())
