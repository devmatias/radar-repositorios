# Research: Coleta via API do GitHub

**Feature**: `001-coleta-github` | **Date**: 2026-07-28

Todas as decisões abaixo foram verificadas contra fonte primária antes de serem tomadas
(constituição, Princípio I). URL e data de consulta em cada uma.

---

## 1. Cliente HTTP: `requests`, não `httpx`

**Decision**: `requests` + `urllib3.util.retry.Retry` para a camada HTTP.

**Rationale**: esta feature faz chamadas síncronas e sequenciais (o próprio FR-007/constituição
exige backoff serial, não concorrência — GitHub recomenda explicitamente evitar requisições
concorrentes para não disparar o limite secundário). `httpx` adiciona suporte a async e HTTP/2,
nenhum dos dois necessário aqui. Adotar `httpx` agora seria desenhar para uma necessidade
hipotética de feature futura, o que a filosofia de entrega do projeto rejeita explicitamente
("Don't design for hypothetical future requirements"). `requests` é o padrão mais simples e
maduro para o que esta feature precisa.

**Alternatives considered**:
- `httpx` — rejeitado por adicionar capacidade (async, HTTP/2) sem necessidade concreta nesta
  feature.
- `urllib` (stdlib) — rejeitado por exigir reimplementar manualmente o que `requests`/`urllib3`
  já dão pronto (retry, sessão persistente, parsing de headers).

**Nota de revisão futura**: se uma feature posterior (ex.: enriquecimento em `002-triagem`, que
baixa README/LICENSE de muitos repositórios) se beneficiar genuinamente de concorrência, a
reavaliação é feita naquela feature — não retroativamente aqui.

---

## 2. Estratégia de rate limit: dois limites, duas respostas diferentes

Verificado em <https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api>
(consultado 2026-07-28):

**Decision**:
- **Limite primário** (REST: 5.000 req/h autenticado; Search: 30 req/min autenticado, exceto
  busca de código: 10 req/min) — quando `x-ratelimit-remaining` chega a `0`, dormir
  **deterministicamente** até o instante exato em `x-ratelimit-reset` (epoch UTC), nunca backoff
  exponencial aqui. Emitir mensagem ao início e ao fim da pausa (Clarifications, FR-007).
- **Limite secundário** (abuso — respostas 403/429 fora do padrão acima) — se o header
  `retry-after` estiver presente, esperar exatamente esse tempo; senão, esperar ao menos 60s.
  **Se a falha persistir após uma nova tentativa, aí sim aplicar backoff exponencial**, com teto
  de tentativas antes de desistir e reportar erro.

**Rationale**: a constituição (Princípio IV) exige "backoff exponencial", e a leitura ingênua
seria aplicá-lo ao limite primário. A documentação oficial do GitHub recomenda o oposto para esse
caso — backoff exponencial é a resposta correta apenas para falha **repetida** no limite
secundário; o limite primário tem instante de reset conhecido e determinístico, então dormir até
esse instante é estritamente mais preciso (nem menos nem mais que o necessário). Esta pesquisa
reconcilia os dois: o requisito constitucional é satisfeito no caminho do limite secundário, sem
aplicar uma estratégia pior no caminho primário onde já existe informação exata disponível.

**Alternatives considered**:
- Backoff exponencial para os dois casos — rejeitado por ser demonstravelmente pior que dormir até
  o reset exato quando esse instante é conhecido (sub-ótimo por definição).

---

## 3. Cache local: requisições condicionais (ETag), não TTL arbitrário

Verificado em
<https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api>
(consultado 2026-07-28): "Make authenticated conditional requests, so that unchanged data does
not count against your primary rate limit."

**Decision**: o cache local (FR-008) usa requisições condicionais HTTP — guarda o `ETag` da
resposta anterior por endpoint+parâmetros, e reenvia com `If-None-Match` na próxima chamada. Uma
resposta `304 Not Modified` **não consome cota do rate limit primário**.

**Rationale**: um cache por TTL arbitrário (ex.: "não repetir chamada por 6h") força uma escolha
sem fundamento sobre por quanto tempo um dado fica "fresco o suficiente", e ainda assim gasta cota
sempre que o TTL expira, mesmo se nada mudou no repositório. Requisição condicional resolve os
dois problemas: sempre pergunta ao GitHub se mudou, e só paga o custo de cota quando a resposta é
"sim, mudou".

**Correção registrada durante a implementação (2026-07-28):** a decisão acima foi verificada
contra a documentação da API REST **em geral**, não contra o endpoint de Search especificamente.
Rodando a coleta real (`GET /search/repositories`), a resposta vem com `Cache-Control: no-cache` e
**sem header `ETag`** — o mecanismo de requisição condicional simplesmente não está disponível
para busca. Isso é consistente com o Search ter um limite de taxa próprio e mais restrito
(30 req/min vs. 5.000 req/h do REST core): o GitHub trata resultado de busca como não-cacheável,
provavelmente porque o índice muda com frequência.

**Impacto:** `FR-008` não é satisfeito por cache condicional para este endpoint. O código de cache
(`store.http_cache`, `GitHubClient.get_json`) permanece — é infraestrutura correta e genérica,
reaproveitável quando uma feature futura chamar um endpoint que devolve `ETag` (ex.: `GET
/repos/{owner}/{repo}` na etapa de enriquecimento, feature `002-triagem`). Para a busca em si,
`FR-008` acaba satisfeito de forma mais modesta: um termo nunca é buscado duas vezes **dentro da
mesma execução** (já garantido — cada termo de cada capacidade é buscado uma única vez por rodada),
mas execuções separadas não reaproveitam nada entre si. Reaproveitamento entre execuções para busca
especificamente exigiria uma estratégia diferente (ex.: não re-buscar uma capacidade já coletada
há menos de N horas) — decisão explicitamente **não tomada aqui**, porque reintroduziria o TTL
arbitrário que esta seção rejeitou, sem uma janela de tempo com justificativa real. Fica registrado
como lacuna conhecida, não como TTL implementado às pressas para preencher a lacuna.

**Alternatives considered**:
- Cache por TTL fixo em disco — rejeitado por gastar cota desnecessariamente após o TTL expirar
  mesmo sem mudança real nos dados.

---

## 4. Persistência: reuso do schema já ratificado

**Decision**: nenhuma decisão nova aqui — `data-model.md` (Fase 1) replica o schema `repos` já
definido em `CLAUDE.md` §7, sem alteração. SQLite via `sqlite3` da stdlib (nenhuma dependência
externa necessária para esta feature).

**Rationale**: constituição, Restrições Técnicas, já fixa SQLite. Adicionar um ORM ou driver
externo para uma tabela com um `INSERT OR REPLACE` seria complexidade sem necessidade concreta
nesta feature.

**Alternatives considered**: nenhuma — a escolha de storage não está em aberto (constituição já
decidiu).

---

## Sumário das decisões

| Área | Decisão | Verificado em |
|---|---|---|
| Cliente HTTP | `requests` | (julgamento de escopo, sem fonte externa a verificar) |
| Rate limit primário | Dormir até `x-ratelimit-reset` exato | docs.github.com, rate-limits-for-the-rest-api, 2026-07-28 |
| Rate limit secundário | `retry-after` ou ≥60s; backoff exponencial só se persistir | idem |
| Cache | Requisição condicional via `ETag`/`If-None-Match` | docs.github.com, best-practices-for-using-the-rest-api, 2026-07-28 |
| Persistência | SQLite via `sqlite3` (stdlib) | constituição, Restrições Técnicas (já ratificado) |

Nenhum `NEEDS CLARIFICATION` remanescente.
