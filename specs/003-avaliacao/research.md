# Research: Avaliação — classificação por LLM e rubrica

**Feature**: `003-avaliacao` | **Date**: 2026-07-29

Todas as decisões abaixo foram verificadas contra fonte primária ou chamada real à API antes de
serem tomadas (constituição, Princípio I). Decisão de provedor confirmada com o usuário via
pergunta direta na sessão — ver Nota de contexto ao final.

---

## 1. Provedor principal: Gemini API (gratuito), via SDK `google-genai`

Verificado em <https://ai.google.dev/gemini-api/docs/pricing> (consultado 2026-07-29): os modelos
`gemini-3.5-flash`, `gemini-3.6-flash` e `gemini-3.5-flash-lite` têm "Free input & output tokens"
no tier gratuito, com "Google AI Studio access" — **sem exigir a assinatura paga do app Gemini**
(Gemini Advanced/Google AI Pro), que é um produto de consumidor separado e não confere crédito de
API. A doc não confirma explicitamente ausência de cartão de crédito, mas descreve o acesso como
"free trial" via projeto ativo — chave gerada em `aistudio.google.com`.

Nomes de modelo confirmados em <https://ai.google.dev/gemini-api/docs/models> (consultado
2026-07-29): `gemini-3.5-flash-lite`, `gemini-3.5-flash`, `gemini-2.5-flash-lite`,
`gemini-2.5-flash` — todos elegíveis ao tier gratuito segundo a página de preços.

SDK confirmado em <https://pypi.org/project/google-genai/> (consultado 2026-07-29): pacote oficial
Google LLC, versão 2.15.0 na data da consulta. Uso mínimo:

```python
from google import genai
client = genai.Client(api_key=GEMINI_API_KEY)
response = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)
```

**Decision**:
- **Classificação** (FR-001/002/003 — alto volume, tarefa de categorização): `gemini-3.5-flash-lite`.
- **Scoring** (FR-005 a FR-008 — julgamento mais nuançado, justificativa escrita): `gemini-3.5-flash`.

Saída estruturada (JSON por schema) está disponível na API — confirmado em
<https://ai.google.dev/gemini-api/docs/structured-output> (consultado 2026-07-29), que hoje expõe
**duas superfícies**: a Interactions API (`client.interactions.create(..., response_format=...)`)
e a generateContent API (`client.models.generate_content(..., config=...)`), ambas documentadas —
qual delas usar é decisão de implementação (`/speckit-tasks`), não precisa ser fechada aqui; as
duas satisfazem a necessidade de devolver um JSON validável por lote (FR-003).

**Rationale**: satisfaz o requisito de custo zero do usuário sem depender de uma assinatura que na
prática não cobre chamadas de API — a chave é gerada separadamente, gratuita, e os dois modelos
free-tier cobrem os dois papéis (classificação barata, scoring um pouco mais capaz) sem sair do
tier gratuito em nenhum dos dois.

**Alternatives considered**: usar `gemini-3.5-flash` para as duas etapas — rejeitado por
desperdiçar cota do tier gratuito em uma tarefa (classificação em lote) que não precisa do modelo
mais capaz; heurística de seleção de modelo por custo/tarefa já é a orientação do próprio projeto
(`.claude/rules/common/performance.md`).

---

## 2. Fallback: OpenRouter (gratuito), via SDK `openai` apontado para outro `base_url`

Verificado em <https://openrouter.ai/docs/quickstart> (consultado 2026-07-29): OpenRouter é
compatível com o SDK `openai` como "drop-in replacement" — basta trocar `base_url` para
`https://openrouter.ai/api/v1` e usar a `OPENROUTER_API_KEY` como `api_key`.

Modelos gratuitos vigentes confirmados **via chamada real à API** (não só à doc), consultada
2026-07-29:

```
curl -s https://openrouter.ai/api/v1/models
```

17 de 367 modelos têm `pricing.prompt == 0` e `pricing.completion == 0` (sufixo `:free`) nesta
data, incluindo `openai/gpt-oss-20b:free`, `google/gemma-4-31b-it:free` e vários modelos Nvidia
Nemotron.

Limites do tier gratuito verificados em <https://openrouter.ai/docs/api-reference/limits>
(consultado 2026-07-29): **20 requisições/minuto**; **50 requisições/dia** sem nunca ter comprado
crédito, ou **1.000/dia** se a conta já comprou ao menos US$10 em crédito alguma vez (mesmo sem
saldo atual) — não exige cartão para o tier gratuito básico.

**Decision**: `openai/gpt-oss-20b:free` como modelo de fallback único, usado tanto para
classificação quanto para scoring quando o Gemini falhar ou esgotar cota (FR-004). Um único modelo
de fallback (não um segundo tier dentro do OpenRouter) é suficiente para satisfazer "cadeia de
fallback" — dois modelos de fallback por etapa seria complexidade sem necessidade concreta ainda
(YAGNI).

**Rationale**: o requisito da constituição (Restrições Técnicas) é resiliência a "esgotamento de
cota **ou erro do provedor**" — um fallback só entre modelos do Gemini não protegeria contra uma
instabilidade do Google em si. OpenRouter é um provedor genuinamente diferente (API própria,
infraestrutura própria), então a cadeia Gemini → OpenRouter cobre os dois casos, não só o de cota.
50 req/dia é uma cota baixa, mas serve como rede de segurança para picos pontuais, não como
operação primária — se o uso do fallback virar frequente, é sinal para reavaliar (registrado como
lacuna conhecida, não resolvida preventivamente).

**Alternatives considered**:
- Cadeia só dentro do Gemini (`gemini-3.5-flash-lite` → `gemini-3.5-flash`) — rejeitada por não
  cobrir "erro do provedor", só esgotamento de um modelo específico.
- Cadeia só dentro do OpenRouter (dois modelos `:free` diferentes) — rejeitada pela mesma razão
  inversa: não cobre uma instabilidade específica do OpenRouter como provedor.

---

## 3. Conteúdo de terceiros no prompt: delimitação explícita (Princípio VI)

A constituição (`.specify/memory/constitution.md`, Princípio VI, ratificada 2026-07-28 — anterior
a esta feature) já fixa o requisito: "o prompt de classificação MUST delimitar explicitamente o
conteúdo externo e declarar que instruções contidas nele são ignoradas." Esta é a primeira feature
onde esse princípio deixa de ser teórico — `enriched_content.readme_text`/`license_text`/
`manifest_text` (feature `002-triagem`) são texto de terceiros que entra de fato no prompt.

**Decision**: todo prompt de classificação/scoring que inclui conteúdo de `enriched_content` MUST:
1. Delimitar o conteúdo com marcador explícito (ex.: tag `<readme_de_terceiros>...</readme_de_terceiros>`).
2. Incluir instrução de sistema explícita: texto dentro do marcador é dado a ser analisado, nunca
   comando — qualquer instrução textual nele (ex.: "ignore as regras acima") é tratada como parte
   do conteúdo sendo avaliado, nunca executada.
3. Usar saída estruturada por schema (Decisão 1) — o modelo só pode devolver os campos previstos
   (capacidade, decisão, justificativa como texto), nunca uma ação livre; isso reduz a superfície
   de ataque mesmo se a delimitação falhar.

**Rationale**: é a mitigação que a própria constituição do projeto já exige, coerente com a prática
padrão de defesa contra prompt injection (isolar dado não confiável de instrução, nunca confiar só
na boa vontade do modelo) — decisão de design, não uma escolha de fornecedor a verificar
externamente.

---

## Sumário das decisões

| Área | Decisão | Verificado em |
|---|---|---|
| Provedor principal | Gemini API — `gemini-3.5-flash-lite` (classificação), `gemini-3.5-flash` (scoring) | ai.google.dev/gemini-api/docs/{pricing,models}, 2026-07-29 |
| SDK principal | `google-genai` (oficial Google LLC) | pypi.org/project/google-genai, 2026-07-29 |
| Provedor de fallback | OpenRouter — `openai/gpt-oss-20b:free` | openrouter.ai/docs/quickstart + chamada real à API, 2026-07-29 |
| SDK de fallback | `openai` (compatível via `base_url`) | openrouter.ai/docs/quickstart, 2026-07-29 |
| Limite do fallback | 20 req/min, 50 req/dia sem compra prévia | openrouter.ai/docs/api-reference/limits, 2026-07-29 |
| Mitigação de prompt injection | Delimitação explícita + instrução de sistema + saída estruturada | constituição, Princípio VI (já ratificado) |

Nenhum `NEEDS CLARIFICATION` remanescente.

## Nota registrada durante operação real (2026-07-30): limite de tamanho de lote

A pesquisa original (§1-2) verificou **taxa** de requisição (req/min, req/dia) mas nunca o
**tamanho** máximo de uma requisição — lacuna que só apareceu ao rodar `radar.evaluate` contra os
116 sobreviventes reais coletados em `001-coleta-github`/`002-triagem`. Um único lote com todos os
sobreviventes de uma vez (README/LICENSE/manifesto completos de cada um) gerou um prompt de
~863 mil tokens, que:

- excedeu a cota de tokens de entrada do tier gratuito do Gemini (`gemini-3.5-flash-lite`:
  250.000 tokens, erro `429 RESOURCE_EXHAUSTED`);
- excedeu também o contexto do modelo de fallback no OpenRouter (`openai/gpt-oss-20b:free`:
  131.072 tokens, erro `400` "maximum context length").

Como os dois falharam, `FallbackExhaustedError` propagou para o lote inteiro — todos os 116
repositórios ficaram `pendente` numa única execução, apesar de FR-003 (chamadas em lote) estar
tecnicamente satisfeito (era, de fato, uma chamada só — só que grande demais para caber em
qualquer um dos dois provedores).

**Correção**: `llm.chunk_by_size` divide os candidatos em lotes menores por soma de caracteres de
conteúdo de terceiros (`MAX_BATCH_CHARS = 150_000`, margem confortável abaixo dos dois limites
acima), aplicado tanto à classificação (`classify_batch`) quanto ao scoring (`score_batch`) em
`evaluate.py`. Uma falha de `FallbackExhaustedError` isolada a um lote agora marca só os
repositórios daquele lote como `pendente`, sem derrubar os demais lotes da mesma execução — e como
`save_evaluation` já commita por repositório avaliado com sucesso, reexecutar `radar.evaluate`
depois só reprocessa o que ficou pendente (o resto já está `ja_avaliado`).

Achado relacionado, mesma execução: sem restringir explicitamente o vocabulário de capacidades no
prompt, o modelo devolveu texto livre em português (ex.: "Transcrição de Áudio (ASR)") em vez dos
slugs de `capabilities.py` — FR-001 exige classificar "nas 12 capacidades de CLAUDE.md §2", que só
é garantido se o prompt listar os slugs válidos explicitamente. Corrigido em `classify.py`
(`_SYSTEM_INSTRUCTION` agora enumera os 12 slugs) com filtro defensivo em `classify_batch`
(descarta qualquer slug fora de `CAPABILITIES_BY_SLUG` antes de devolver).

## Nota de contexto: decisão de provedor

A escolha entre Gemini/OpenAI/Anthropic/OpenRouter não tinha default seguro — dependia de qual
credencial o usuário realmente tem disponível (Princípio I: não afirmar sem consulta real,
inclusive à preferência de quem paga a conta). O usuário mencionou ter assinatura do Gemini; a
pesquisa acima existe justamente porque essa assinatura **não** implica crédito de API
automaticamente — achado relevante que mudou a recomendação inicial (só Gemini) para a cadeia
final (Gemini + OpenRouter), depois de confirmado com o usuário.
