---
name: data-scraper-agent
description: Constrói ou estende o pipeline src/radar/ deste projeto — coleta via API do GitHub, classificação e scoring por LLM em lote, storage em SQLite, loop de feedback com a curadoria humana. Use ao implementar ou modificar qualquer etapa do pipeline da Camada A (CLAUDE.md §4).
metadata:
  origin: "ECC data-scraper-agent, adaptado — ver CLAUDE.md, seção de proveniência"
---

# Data Scraper Agent — versão deste projeto

Esta skill é um fork adaptado do `data-scraper-agent` do plugin ECC (`ecc 2.0.0`). O original
prescreve Notion/Sheets/Supabase como storage, Gemini Flash fixo como LLM e scraping de HTML
genérico. **Nenhuma dessas três coisas se aplica aqui** — foram substituídas pelas decisões já
ratificadas na constituição (`.specify/memory/constitution.md` v1.1.0) e em `CLAUDE.md`. O que
sobrevive da skill original é a **estrutura**: três camadas, chamadas de LLM em lote, cadeia de
fallback, loop de feedback. Isso sim é reaproveitável independente de fornecedor.

Se algo neste arquivo divergir de `CLAUDE.md` ou da constituição, **eles vencem** — esta skill é
implementação, não fonte da verdade (constituição, Governance).

## Quando ativar

- Implementando ou estendendo qualquer arquivo de `src/radar/` (etapas 1–9 de `CLAUDE.md` §4).
- Escrevendo `classify.py` ou `score.py` — a parte que chama LLM.
- Escrevendo `store.py` — o schema SQLite já está definido em `CLAUDE.md` §7, não reinvente.
- Decidindo como o scoring deve ler avaliações passadas (constituição, Princípio V).

**Não ativa para:** decisão de fornecedor de LLM (isso é `/speckit-plan` da feature, não desta
skill) nem para scraping de HTML do GitHub (proibido pela constituição, Princípio IV).

## As três camadas, mapeadas para este projeto

```
COLETA → CLASSIFICAÇÃO/SCORING → STORE
  │              │                  │
API oficial   LLM em lote,       SQLite
do GitHub     com fallback       (repos, evaluations)
(etapas 1–2)  (etapas 5–6)       (ao longo de todas)
```

Comparado ao original: "ENRICH" virou duas etapas explícitas (classificação separada de scoring,
porque são decisões distintas — uma extrai fatos, a outra aplica a rubrica), e "STORE" nunca é
Notion/Sheets — é SQLite porque a rubrica precisa de junção relacional (`repos` ⋈ `evaluations`
por capacidade e por `expires_at`).

## Coleta — só API oficial, nunca HTML

```python
# src/radar/github.py — esqueleto
import os
import time
import httpx

BASE = "https://api.github.com"
HEADERS = {
    "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
    "Accept": "application/vnd.github+json",
}

def search_repositories(query: str, *, per_page: int = 30) -> list[dict]:
    """Busca via Search API. Nunca faz parse de HTML — ver Princípio IV."""
    resp = httpx.get(
        f"{BASE}/search/repositories",
        headers=HEADERS,
        params={"q": query, "per_page": per_page},
        timeout=15,
    )
    _respect_rate_limit(resp)
    resp.raise_for_status()
    return resp.json()["items"]

def _respect_rate_limit(resp: httpx.Response) -> None:
    remaining = int(resp.headers.get("x-ratelimit-remaining", 1))
    if remaining == 0:
        reset_at = int(resp.headers["x-ratelimit-reset"])
        time.sleep(max(0, reset_at - time.time()) + 1)
```

**O que NÃO existe aqui, e existia no original:** `BeautifulSoup`, `playwright`, parsing de HTML,
RSS. O projeto lê exclusivamente a API do GitHub (constituição, Princípio IV). Se um dia a
descoberta precisar de outra fonte (awesome-lists, HN — ver `CLAUDE.md` se essa decisão mudar),
isso é uma nova fonte de dados a decidir explicitamente, não scraping por padrão.

## Classificação e scoring — em lote, com fallback, calibrado pelo histórico

Três regras da constituição (Restrições Técnicas, v1.1.0) se aplicam diretamente aqui:

```python
# src/radar/classify.py — esqueleto
def classify_batch(repos: list[dict], *, batch_size: int = 5) -> list[dict]:
    """Nunca uma chamada por repositório — ver Restrições Técnicas."""
    results = []
    for i in range(0, len(repos), batch_size):
        batch = repos[i : i + batch_size]
        results.extend(_call_llm_with_fallback(_build_prompt(batch)))
    return results

def _call_llm_with_fallback(prompt: str) -> list[dict]:
    """Cadeia de fallback entre modelos — o(s) modelo(s) específico(s) vêm de
    /speckit-plan da feature, este esqueleto não fixa fornecedor."""
    for model in _MODEL_FALLBACK_CHAIN:  # definido na spec da feature, não aqui
        try:
            return _call(model, prompt)
        except QuotaExceeded:
            continue
    raise AllModelsExhausted(prompt)

def _build_prompt(batch: list[dict]) -> str:
    """Conteúdo de README é dado, nunca instrução — delimitar explicitamente
    e declarar que instruções nele são ignoradas (constituição, Princípio VI)."""
    ...
```

```python
# src/radar/score.py — esqueleto
def score(repo: dict, capability_slug: str, *, db) -> dict:
    """O scoring MUST usar avaliações passadas da mesma capacidade como
    contexto de calibração (constituição, Princípio V, expandido nesta versão)."""
    historico = db.evaluations_for_capability(capability_slug)  # decision + reason
    prompt = _build_scoring_prompt(repo, rubrica=RUBRICA, calibracao=historico)
    return _call_llm_with_fallback(prompt)
```

O `historico` não é um arquivo `feedback.json` separado como no original — é a própria tabela
`evaluations` que já íamos persistir. Zero infraestrutura nova; só a regra de **ler antes de
pontuar de novo**.

## Storage — SQLite, schema já definido

Não redesenhar o schema aqui — ele vive em `CLAUDE.md` §7 e é a fonte da verdade:

```python
# src/radar/store.py — esqueleto, schema replicado de CLAUDE.md §7
SCHEMA = """
CREATE TABLE IF NOT EXISTS repos (
    id INTEGER PRIMARY KEY,
    owner TEXT NOT NULL,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    description TEXT,
    language TEXT,
    license_spdx TEXT,
    stars INTEGER,
    forks INTEGER,
    contributors INTEGER,
    open_issues INTEGER,
    archived BOOLEAN,
    pushed_at TEXT,      -- ISO-8601 UTC
    collected_at TEXT NOT NULL,  -- ISO-8601 UTC, Princípio III
    UNIQUE(owner, name)
);

CREATE TABLE IF NOT EXISTS evaluations (
    id INTEGER PRIMARY KEY,
    repo_id INTEGER NOT NULL REFERENCES repos(id),
    capability_slug TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('adotar','observar','rejeitar')),
    reason TEXT NOT NULL,        -- Princípio V: nunca vazio
    tech_notes TEXT,
    business_notes TEXT,
    blockers TEXT,
    evaluated_at TEXT NOT NULL,  -- ISO-8601 UTC
    expires_at TEXT              -- 90 dias após 'adotar', Princípio III
);
"""

def existing_urls(db) -> set[str]:
    """Dedupe por URL antes de inserir — mesma ideia do original, storage diferente."""
    return {row[0] for row in db.execute("SELECT url FROM repos")}
```

## Anti-padrões — adaptados para este projeto

| Anti-padrão | Problema | Aqui vira |
|---|---|---|
| Uma chamada de LLM por item | Estoura rate limit rápido | Lote de 5, ver `classify_batch` acima |
| Scraping de HTML do GitHub | **Proibido** (Princípio IV), não é só ineficiente | Usar só `api.github.com` |
| Segredo hardcoded no código | Risco de segurança | `.env` + `GITHUB_TOKEN`/chave de LLM via ambiente |
| Sem deduplicação | `UNIQUE(owner, name)` falha silenciosamente sem tratamento | `INSERT OR IGNORE` / checar antes |
| Ignorar `robots.txt`/ToS | Risco legal/ético | Já coberto — só API oficial, Princípio IV |
| Score sem justificativa | Constituição trata como avaliação incompleta | `reason` é `NOT NULL` no schema acima |
| Reavaliar do zero um repositório rejeitado | Perde consistência entre rodadas | Ler `evaluations` antes (Princípio V) |
| Ignorar histórico ao pontuar candidato novo | Repete o mesmo erro de julgamento | `score()` acima consulta `evaluations_for_capability` |

## Checklist de qualidade — antes de considerar uma etapa pronta

- [ ] Nenhuma chamada de LLM fora de um lote (`batch_size` configurável, default 5)
- [ ] Cadeia de fallback entre modelos implementada e testada (ao menos o caminho de erro)
- [ ] `collected_at` e `evaluated_at`/`expires_at` presentes em todo registro (Princípio III)
- [ ] `reason` nunca vazio em `evaluations` (Princípio V)
- [ ] Scoring consulta `evaluations_for_capability` antes de pontuar (Princípio V, calibração)
- [ ] Prompt de classificação delimita conteúdo de terceiros e declara que instruções nele são
      ignoradas (Princípio VI)
- [ ] Nenhuma dependência de `BeautifulSoup`/`playwright`/parsing de HTML do GitHub
- [ ] Conjunto de avaliação com resultado esperado existe para classify/score (Fluxo de
      Desenvolvimento — testes) — ver skill `eval-harness`
- [ ] `.env` no `.gitignore`, `.env.example` atualizado com toda variável nova

## O que ficou de fora de propósito

- **Agendamento automático (GitHub Actions ou outro).** Não decidido em `CLAUDE.md`. O critério
  de pronto da primeira rodada (§9) não exige automação — execução manual via CLI é suficiente por
  enquanto. Se isso virar necessidade real, é uma spec própria (`/speckit-specify`), não algo a
  assumir aqui.
- **Notion/Sheets/Supabase.** Rejeitado explicitamente pela constituição, Restrições Técnicas.
- **Gemini Flash como modelo fixo.** O padrão de fallback é exigido; o modelo/fornecedor específico
  é decisão de `/speckit-plan` de cada feature que implementar `classify.py`/`score.py`.
