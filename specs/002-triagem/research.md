# Research: Triagem — filtro heurístico e enriquecimento

**Feature**: `002-triagem` | **Date**: 2026-07-29

Todas as decisões abaixo foram verificadas contra fonte primária ou contra chamada real à API
antes de serem tomadas (constituição, Princípio I). URL/comando e data em cada uma.

---

## 1. Como detectar "sem README", "sem LICENSE", "sem manifesto"

Verificado em <https://docs.github.com/en/rest/repos/contents?apiVersion=2022-11-28> (consultado
2026-07-29) e confirmado com chamada real:

```
curl -s https://api.github.com/repos/github/spec-kit/contents
```

(consultado 2026-07-29) — a resposta lista cada entrada da raiz do repositório com `name`, `path`,
`type` e `download_url`, e para `github/spec-kit` especificamente:

```
LICENSE          -> https://raw.githubusercontent.com/github/spec-kit/main/LICENSE
README.md        -> https://raw.githubusercontent.com/github/spec-kit/main/README.md
README.zh-CN.md  -> https://raw.githubusercontent.com/github/spec-kit/main/README.zh-CN.md
```

**Decision**: uma única chamada `GET /repos/{owner}/{repo}/contents` (raiz, sem `path`) resolve ao
mesmo tempo a pergunta do filtro heurístico ("existe README?", FR-005) e o ponto de partida do
enriquecimento (FR-008) — o `download_url` de cada entrada **já é** uma URL
`raw.githubusercontent.com`, satisfazendo literalmente CLAUDE.md §4 ("via raw.githubusercontent.com,
sem clonar") sem precisar adivinhar nome de arquivo nem montar a URL manualmente.

**Regra de seleção quando há mais de um candidato** (ex.: `README.md` e `README.zh-CN.md` acima):
- README: prefere, em ordem, `readme.md` exato (case-insensitive) → primeiro arquivo cujo nome
  comece com `readme` (case-insensitive), em ordem alfabética.
- LICENSE: prefere, em ordem, `license` exato (sem extensão, case-insensitive) → `license.md` →
  `license.txt` → primeiro arquivo cujo nome comece com `license`/`licence`, em ordem alfabética.
- Manifesto: correspondência exata de nome — `pyproject.toml` ou `package.json` (Assumptions do
  spec.md já restringem o escopo a esses dois).

**Rationale**: evita uma segunda chamada de API só para descobrir se o README existe (o que
duplicaria custo com o enriquecimento), e evita adivinhar nomes de arquivo por conta própria — a
lista de conteúdo é a fonte de verdade.

**Alternatives considered**:
- `GET /repos/{owner}/{repo}/readme` (endpoint dedicado) — devolve conteúdo em base64 direto da
  API, não via `raw.githubusercontent.com`; rejeitado por não seguir a instrução explícita de
  CLAUDE.md §4 de usar o domínio raw.
- Montar a URL manualmente (`raw.githubusercontent.com/{owner}/{repo}/{branch}/README.md`) —
  rejeitado por exigir adivinhar variações de nome (`Readme.rst`, `README`, etc.) e a branch
  correta; a Contents API já resolve os dois.

---

## 2. Como detectar "fork sem commits próprios"

Verificado em <https://docs.github.com/en/rest/repos/repos?apiVersion=2022-11-28#get-a-repository>
e <https://docs.github.com/en/rest/commits/commits?apiVersion=2022-11-28#compare-two-commits>
(consultados 2026-07-29):

- `GET /repos/{owner}/{repo}` inclui `fork: boolean` e, quando `fork == true`, um objeto `parent`
  completo (inclui `full_name` e `default_branch` do repositório original).
- `GET /repos/{owner}/{repo}/compare/{basehead}` aceita `basehead` no formato
  `USERNAME:BASE...USERNAME:HEAD` para comparar com uma branch de outro repositório da mesma rede
  (documentação: "compare with a branch that exists in a different repository in the same network
  ... USERNAME:BASE...USERNAME:HEAD"), e devolve `ahead_by` — quantos commits o `HEAD` tem que o
  `BASE` não tem.

**Decision**: para todo repositório que sobreviver aos critérios só de metadados (arquivado,
defasado, licença bloqueada — já disponíveis em `repos` sem chamada nova), buscar
`GET /repos/{owner}/{repo}` uma vez. Se `fork == true`, comparar
`{parent.owner}:{parent.default_branch}...{owner}:{default_branch}` e descartar
("fork sem contribuição própria") quando `ahead_by == 0`. Se a chamada de compare falhar (ex.: 404
— histórico divergente sem ancestral comum, ou repositório pai removido), **não descartar** — sem
evidência, o repositório segue como sobrevivente (Edge Cases do spec.md).

**Efeito colateral útil**: essa mesma chamada devolve `default_branch`, necessário tanto para o
`compare` quanto para resolver o branch padrão na Contents API — nenhuma chamada extra além da já
descrita na Decisão 1.

**Rationale**: é o único sinal com evidência real de "o fork não contribuiu nada"; qualquer
heurística baseada só em contagem de commits do próprio repositório (sem comparar com o pai)
confundiria "poucos commits" com "zero commits próprios", que são coisas diferentes.

**Alternatives considered**:
- Descartar todo fork sem checar `ahead_by` — rejeitado: um fork pode ser exatamente o lugar onde
  a manutenção real acontece hoje (upstream abandonado), e isso é medido como manutenção/bus
  factor no scoring (feature `003-avaliacao`), não deveria ser descartado cegamente aqui.

---

## 3. Licença bloqueada: lista fechada de códigos SPDX, não texto livre

**Decision**: o critério de "licença bloqueada" (FR-004) compara `repos.license_spdx` contra um
conjunto fechado: prefixo `AGPL` (`AGPL-3.0-only`, `AGPL-3.0-or-later`), `BUSL-1.1` (código SPDX da
Business Source License), `SSPL-1.0`, e qualquer código com o segmento `NC` separado por hífen
(ex.: `CC-BY-NC-4.0` → `["CC","BY","NC","4.0"]`) — **correção registrada durante a implementação**:
a formulação original ("terminado em `-NC`") estava incorreta para o próprio exemplo citado, que
tem `NC` no meio do código, não no final; o critério real é "segmento `NC` entre hífens", verificado
contra `CC-BY-NC-4.0` (SPDX License List).
"Research only" **não** entra nesse critério automático: não existe código SPDX padronizado para
essa condição — o GitHub normalmente devolve `license_spdx = NULL`/`NOASSERTION` para licenças
personalizadas desse tipo, e `NULL`/`NOASSERTION` já está coberto pela Assumption do spec.md
("licença desconhecida não é descartada aqui, vai para julgamento humano/LLM no scoring").

**Rationale**: um critério baseado em código SPDX é 100% determinístico e testável; tentar
detectar a frase "research only" exigiria ler o texto da LICENSE antes do enriquecimento (US2), o
que inverteria a ordem do pipeline (CLAUDE.md §4: filtro barato antes de enriquecer).

**Alternatives considered**:
- Bloquear todo `license_spdx` que não esteja numa lista de permissão (MIT/Apache-2.0/BSD) —
  rejeitado: CLAUDE.md §3.2 define bloqueio como lista negra explícita, não lista branca; uma
  licença como `MPL-2.0` ou `LGPL-3.0` não está bloqueada nem "verde" — é julgamento de negócio do
  scoring, não descarte automático da triagem.

---

## 4. `raw.githubusercontent.com`: fora do rate limit da API, mas sem garantia documentada

Verificado em
<https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api?apiVersion=2022-11-28>
(consultado 2026-07-29): a página **não menciona** `raw.githubusercontent.com` em nenhum momento —
a documentação de rate limit cobre exclusivamente `api.github.com`.

Confirmado empiricamente:

```
curl -s -D - -o /dev/null https://raw.githubusercontent.com/github/spec-kit/main/LICENSE
```

(consultado 2026-07-29) — a resposta não traz nenhum header `x-ratelimit-*` (presentes em toda
resposta de `api.github.com`), vem com `Cache-Control: max-age=300` e `X-Served-By:
cache-gru-sbsp2090025-GRU` — um nó de CDN, não a API REST.

**Decision**: tratar `raw.githubusercontent.com` como um serviço **separado** do rate limit da API
(coerente com a ausência total de headers de limite), mas sem assumir que é ilimitado — a
implementação aplica o mesmo tratamento defensivo de erro 429/503 já existente em
`GitHubClient.get_json` (backoff com teto de tentativas) a qualquer resposta não-200 vinda do CDN,
por precaução, já que nenhuma fonte confirma um teto explícito.

**Rationale**: Princípio I proíbe afirmar "não tem limite" sem fonte que confirme isso — a
verificação mostrou ausência de evidência de limite (headers, documentação), não confirmação
positiva de ausência de limite. A postura defensiva cobre a lacuna sem inventar um número.

**Alternatives considered**: assumir throughput ilimitado e disparar todos os downloads sem
nenhum tratamento de erro — rejeitado por depender de uma garantia que não foi encontrada em
nenhuma fonte consultada.

---

## 5. Persistência: duas tabelas novas, reaproveitando o padrão de `001-coleta-github`

**Decision**: `data-model.md` (Fase 1) adiciona `screening_results` (resultado do filtro
heurístico, uma linha por repositório, sobrescrita a cada reexecução) e `enriched_content`
(conteúdo de README/LICENSE/manifesto, mesma política de sobrescrita). Nenhuma tabela nova além
dessas duas — `repos`, `repo_capabilities`, `collection_runs` e `http_cache` (feature
`001-coleta-github`) são reaproveitadas sem alteração de schema.

**Rationale**: mantém o padrão já estabelecido (uma tabela por conceito novo, chave primária no
`repo_id` para que reexecução seja upsert, não acúmulo de histórico) em vez de introduzir uma
abordagem de persistência diferente para esta feature.

**Alternatives considered**: estender `repos` com colunas de triagem/enriquecimento diretamente —
rejeitado por misturar o que a coleta (`001`) já define como schema estável com o que é específico
desta feature; tabelas novas isolam a mudança sem tocar em `upsert_repo`.

---

## Sumário das decisões

| Área | Decisão | Verificado em |
|---|---|---|
| README/LICENSE/manifesto: existência e conteúdo | `GET /repos/{owner}/{repo}/contents` (raiz), `download_url` já é `raw.githubusercontent.com` | docs.github.com/rest/repos/contents + chamada real, 2026-07-29 |
| Fork sem contribuição própria | `GET /repos/{owner}/{repo}` (fork+parent) seguido de `GET .../compare/{basehead}` (`ahead_by == 0`) | docs.github.com/rest/repos/repos + rest/commits/commits, 2026-07-29 |
| Licença bloqueada | Lista fechada de códigos SPDX (não lista de permissão, não texto livre) | CLAUDE.md §3.2 (já ratificado) |
| Rate limit de `raw.githubusercontent.com` | Tratado como separado da API, mas com backoff defensivo — sem garantia documentada de ausência de limite | docs.github.com/rest/using-the-rest-api/rate-limits + inspeção real de headers, 2026-07-29 |
| Persistência | Duas tabelas novas (`screening_results`, `enriched_content`), schema de `001` inalterado | julgamento de continuidade com o padrão já ratificado |

Nenhum `NEEDS CLARIFICATION` remanescente.
