# Radar de Repositórios — fábrica de conteúdo multiagente

## 1. O que é este projeto

Duas camadas, e elas só fazem sentido juntas:

- **Camada A — o Radar (o que construímos aqui).** Um pipeline em Python que varre o GitHub, avalia repositórios por uma rubrica fixa e devolve uma decisão fundamentada: `adotar`, `observar` ou `rejeitar`.
- **Camada B — o alvo (o que vamos construir depois).** Um sistema orquestrado de agentes que produz conteúdo de ponta a ponta: pauta → roteiro → áudio → vídeo → arte → publicação → métricas → volta pra pauta.

**A camada B é a função de avaliação da camada A.** "Esse repositório serve?" só tem resposta contra um alvo descrito. Sem isso o radar vira colecionador de estrelinhas — que é exatamente o modo de falha deste tipo de projeto.

O problema real que estamos resolvendo: **montar a camada B sem reescrever o que já existe em open source, e sem herdar dependência que quebra depois** — por licença incompatível com uso comercial, por abandono do mantenedor, ou por violar termo de uso de plataforma e derrubar a conta onde o conteúdo é publicado.

### Idioma
Documentação, fichas e commits em **PT-BR**. Código, identificadores, nomes de tabela e de coluna em **inglês**.

---

## 2. Camada B — mapa de capacidades

Cada linha é uma **vaga** que o radar tenta preencher. Um repositório é avaliado *contra uma capacidade específica*, nunca "em geral".

| # | Slug | Capacidade | O que precisa resolver | Termos de busca iniciais |
|---|---|---|---|---|
| 1 | `pauta` | Pauta e ideação | Tendências, análise de concorrente, seleção e priorização de tema | `trend analysis`, `content ideation`, `youtube trends api`, `topic research agent` |
| 2 | `pesquisa` | Pesquisa e checagem | Coleta de fontes, citação verificável, antialucinação | `research agent`, `web research llm`, `citation`, `fact check llm`, `deep research` |
| 3 | `roteiro` | Roteiro | Hook, estrutura, retenção; variante short vs long-form | `script generation`, `video script llm`, `storyboard generator`, `screenplay ai` |
| 4 | `audio` | Voz e áudio | TTS **com PT-BR**, clonagem de voz, dublagem, trilha, mixagem | `text to speech`, `tts portuguese`, `voice cloning`, `speech synthesis`, `audio dubbing`, `music generation` |
| 5 | `video` | Vídeo | Text-to-video, b-roll, avatar/lipsync, **edição programática**, render | `text to video`, `video generation`, `programmatic video editing`, `moviepy`, `lipsync`, `talking head`, `remotion` |
| 6 | `arte` | Arte estática | Thumbnail, capa, carrossel | `thumbnail generator`, `image generation`, `social media image`, `carousel generator` |
| 7 | `legenda` | Legenda e localização | ASR/transcrição, burn-in de legenda, tradução | `speech to text`, `whisper`, `subtitle generator`, `srt burn in`, `video translation` |
| 8 | `publicacao` | Publicação | YouTube, TikTok, Instagram/Reels, X, LinkedIn; agendamento, metadata/SEO | `social media scheduler`, `youtube upload api`, `tiktok api`, `instagram graph api`, `crossposting` |
| 9 | `metricas` | Métricas e realimentação | Performance do publicado voltando para a pauta | `social media analytics`, `youtube analytics api`, `engagement tracking` |
| 10 | `orquestracao` | Orquestração | Grafo de estados, fila, retry, aprovação humana, versão do asset | `agent orchestration`, `workflow engine`, `langgraph`, `durable execution`, `human in the loop` |
| 11 | `observabilidade` | Observabilidade e custo | Trace, custo por vídeo, latência, teto de gasto | `llm observability`, `llm tracing`, `token cost tracking`, `opentelemetry llm` |
| 12 | `ativos` | Ativos e identidade | Asset store, brand kit, persona e voz da marca | `digital asset management`, `media asset pipeline`, `brand kit`, `prompt versioning` |

### Regra de arquitetura da camada B
**O default é agente único com boas ferramentas.** Multiagente só onde as etapas são de fato independentes e paralelizáveis (ex.: gerar áudio e gerar thumbnail ao mesmo tempo). Multiagente prematuro custa mais por tarefa, falha mais e é quase indebugável — se um agente com ferramentas melhores resolve, é isso que fazemos.

**Corolário para o radar:** capacidade 10 (orquestração) é a última a ser decidida, não a primeira. Escolher o framework antes de saber quais peças ele vai orquestrar é a inversão clássica.

---

## 3. Rubrica de avaliação

Dois eixos. Sinais determinísticos (lidos da API) alimentam o julgamento; o julgamento é sempre **justificado por escrito**, nunca um número solto.

### 3.1 Eixo técnico

| Critério | Pergunta | Sinal |
|---|---|---|
| **Fit** | Cobre a capacidade inteira ou só um pedaço? | leitura do README |
| **Maturidade** | Tem releases versionados, testes, CHANGELOG? | `releases`, presença de `tests/`, CI |
| **Integrabilidade** | É lib/CLI/API? Roda headless? Tem Docker? | manifesto, README |
| **Aderência ao stack** | Python? Se não, exige processo separado ou runtime extra? | `language` |
| **Custo de operação** | Roda local? Exige GPU? Depende de API paga por chamada? | README, `requirements` |
| **Qualidade da saída** | Existe exemplo real publicado, ou só demo de laboratório? | README, issues |

### 3.2 Eixo de negócio

| Critério | Pergunta | Corte |
|---|---|---|
| **Licença** | Permite uso comercial? | MIT/Apache-2.0/BSD = verde · **AGPL/BSL/SSPL/`*-NC`/"research only" = bloqueio** |
| **Manutenção** | Último push, cadência de commits, issues respondidas | sem push há **> 12 meses** = bloqueio · 6–12 meses = alerta |
| **Bus factor** | Quantos mantenedores ativos? | 1 mantenedor único = alerta explícito |
| **Tração real** | Forks e contribuidores acima de estrelas | estrela é vaidade; fork é uso |
| **Lock-in** | Amarra a um fornecedor único ou formato fechado? | julgamento |
| **Termo de uso da plataforma** | Publicação via **API oficial** ou automação não sancionada? | automação não sancionada = **bloqueio** (risco de banir a conta que sustenta o negócio) |
| **Direitos sobre a saída** | Os pesos do modelo restringem uso comercial do que ele gera? | restrição comercial = bloqueio |

> **Os dois bloqueios mais caros são de negócio, não técnicos:** licença não comercial (derruba boa parte dos repositórios de voz e vídeo, que são justamente os mais atraentes) e publicação por automação não sancionada. Verifique esses dois **antes** de gastar tempo avaliando qualidade técnica.

### 3.3 Eixo zero — construir ou contratar

**Rodar antes dos outros dois.** Vários slots da seção 2 já têm provedor conectado neste ambiente via MCP (Higgsfield: geração de imagem, vídeo, áudio, voz, dublagem, publicação no TikTok, predição de viralidade, saldo e custo; Google Drive: armazenamento de ativos). Procurar OSS para um slot já resolvido é desperdício de rodada.

Para cada capacidade, decidir primeiro:

| Pergunta | Puxa para OSS | Puxa para o provedor |
|---|---|---|
| O custo por unidade é aceitável no volume previsto? | não | sim |
| Preciso de controle sobre o modelo, a versão ou os dados? | sim | não |
| Existe risco de o provedor mudar preço, política ou encerrar? | alto | baixo |
| A qualidade OSS chega perto sem GPU dedicada? | sim | não |
| Isso é diferencial do negócio ou commodity? | diferencial | commodity |

Resultado registrado por capacidade: `oss`, `provedor`, ou `híbrido` (ex.: provedor agora, OSS quando o volume justificar). **Um slot marcado `provedor` sai da fila de busca do radar** — mas com data e motivo, porque preço e política mudam.

> Cuidado com o inverso também: o Higgsfield cobre publicação **apenas no TikTok**. YouTube, Instagram, X e LinkedIn continuam descobertos — para esses, a capacidade 8 segue sendo busca de OSS ou integração direta com a API oficial.

### 3.4 Decisão

- **`adotar`** — sem nenhum bloqueio, fit alto, integrável hoje.
- **`observar`** — promissor mas imaturo, ou tem alerta não resolvido. Volta para a fila com data.
- **`rejeitar`** — qualquer bloqueio, ou fit baixo.

**Toda rejeição é registrada com o motivo.** Repositório rejeitado não é reavaliado do zero dois meses depois — a menos que o motivo tenha mudado (relicenciamento, retomada de manutenção).

---

## 4. Camada A — pipeline do radar

Ordem deliberada; o barato roda antes do caro.

1. **Descoberta** — para cada capacidade, buscar por termos e por `topic:` na Search API do GitHub.
2. **Coleta** — metadados: estrelas, forks, `pushed_at`, licença, linguagem, issues abertas, arquivado, releases.
3. **Filtro heurístico** — corta o grosso **antes de gastar LLM**: arquivado, sem push há > 12 meses, licença bloqueada, sem README, fork sem commits próprios.
4. **Enriquecimento** — baixar apenas `README`, `LICENSE` e o manifesto (`pyproject.toml`/`package.json`). Via `raw.githubusercontent.com`, sem clonar.
5. **Classificação** — LLM mapeia o repositório para uma ou mais capacidades e extrai: o que faz, como se integra, requisitos. Chamadas em lote (vários repositórios por chamada) e com cadeia de fallback entre modelos — nunca uma chamada por repositório, nunca sem plano B para esgotamento de cota.
6. **Scoring** — aplicação da rubrica da seção 3, com justificativa em texto. **Usa as avaliações anteriores da mesma capacidade como contexto de calibração** (`evaluations.decision` + `.reason` já registrados) — o scoring não parte do zero a cada candidato, ele recebe o histórico de decisão humana daquela capacidade como sinal.
7. **Deduplicação** — consolidar forks do mesmo upstream e projetos que são o mesmo software renomeado.
8. **Curadoria humana** — a decisão final é sua. O radar propõe, você aprova.
9. **Publicação** — gerar `docs/repos/<owner>__<name>.md` e atualizar `docs/radar.md`.

---

## 5. Como desenvolvemos: SDD com Spec Kit

Este projeto é desenvolvido por **Spec-Driven Development**: a especificação é o artefato primário e o código é a saída dela. **Não há implementação sem spec aprovada.**

Ferramenta: **[github/spec-kit](https://github.com/github/spec-kit)** — MIT, Python. Consulta em 2026-07-28: 124.285 ★ / 11.096 forks, último push no mesmo dia, release `v0.14.3` publicada no mesmo dia. Pela rubrica da seção 3: **`adotar`**, sem bloqueios em nenhum dos dois eixos.

### Bootstrap — **já executado em 2026-07-28**

```powershell
python -m pip install uv
python -m uv tool install specify-cli --from "git+https://github.com/github/spec-kit.git@v0.14.3"
$env:PATH = "C:\Users\Usuário\.local\bin;$env:PATH"
specify init --here --integration claude --script ps --force
```

Estado resultante: `specify-cli 0.14.3` (pinado na tag da release, commit `b46ce37`), integração `claude` em modo skills, scripts em PowerShell, repositório git na branch `main`.

> **O `specify` vive em `C:\Users\Usuário\.local\bin`**, que não está no PATH permanente. Ou prefixe `$env:PATH` como acima, ou rode `uv tool update-shell` uma vez.

> **Versão fixada em 2026-07-28.** O bootstrap original instalou de `git+…` sem tag, trazendo o HEAD da `main` (`0.14.4.dev0`, commit `a9c9905`) — reinstalado depois com `@v0.14.3` para reprodutibilidade (constituição, Princípio I). Reinstalação não altera os arquivos já gerados em `.specify/`/`.claude/skills/` nesta sessão; só afeta o binário `specify` para usos futuros (ex.: `specify check`, um novo `init`).

O Spec Kit não exige branch por feature: o estado vem de `.specify/feature.json` ou das variáveis `SPECIFY_FEATURE`/`SPECIFY_FEATURE_DIRECTORY`. O git existe aqui para que a spec evolua junto do código no histórico — sem isso o `/speckit-converge` perde referência.

### O ciclo

| Ordem | Comando | Produz |
|---|---|---|
| 1 | `/speckit-constitution` | `.specify/memory/constitution.md` — princípios invioláveis do projeto |
| 2 | `/speckit-specify` | `specs/<feature>/spec.md` — **o quê e por quê**, sem decisão técnica |
| 3 | `/speckit-clarify` | perguntas dirigidas que fecham a ambiguidade da spec |
| 4 | `/speckit-plan` | `plan.md`, `research.md`, `data-model.md`, `contracts/`, `quickstart.md` — **o como** |
| 5 | `/speckit-tasks` | `tasks.md` — tarefas executáveis e ordenadas |
| 6 | `/speckit-analyze` | consistência cruzada spec ↔ plan ↔ tasks, **antes** de codar |
| 7 | `/speckit-implement` | execução das tarefas |

Opcionais: `/speckit-checklist` (valida completude e clareza da spec — "teste unitário do português"), `/speckit-converge` (compara o código real contra spec/plan e reabre o que ficou faltando), `/speckit-taskstoissues` (tarefas → issues do GitHub).

> **Atenção ao separador: hífen, não ponto.** A documentação do spec-kit usa `/speckit.specify`, mas a integração `claude` instala os comandos como **skills** em `.claude/skills/`, e nesse modo o separador é `-` (registrado em `.specify/integration.json` como `"invoke_separator": "-"`). O prefixo `speckit-` garante que nada colida com o `/plan` e demais comandos já instalados neste ambiente.

### Divisão de responsabilidade entre os documentos

Três coisas diferentes, e confundi-las é o jeito mais rápido de o projeto perder o rumo:

| Artefato | Governa | Vida |
|---|---|---|
| **`CLAUDE.md`** (este) | **o domínio** — mapa de capacidades e rubrica de avaliação | estável, muda pouco |
| **constituição** (`.specify/memory/`) | **como construímos** — qualidade, testes, limites | derivada da seção 6 |
| **`specs/<feature>/`** | **uma feature por vez** | efêmera, uma por fatia |

**Regra:** o mapa da seção 2 e a rubrica da seção 3 vivem **aqui**. Spec de feature *referencia* este documento, nunca o copia — rubrica duplicada dentro de spec é exatamente como as duas versões divergem sem ninguém notar.

### Fatias iniciais

O pipeline da seção 4 vira quatro features verticais, cada uma entregando valor sozinha:

| Feature | Cobre | Entrega verificável |
|---|---|---|
| `001-coleta-github` | etapas 1–2 | busca por capacidade e grava `repos` no SQLite, com rate limit e cache |
| `002-triagem` | etapas 3–4 | filtros baratos + README/LICENSE/manifesto dos sobreviventes |
| `003-avaliacao` | etapas 5–6 | classificação e rubrica aplicadas, gravando `evaluations` com justificativa |
| `004-curadoria` | etapas 7–9 | dedupe, aprovação humana, fichas `.md` e `docs/radar.md` |

**Uma feature aberta por vez.**

---

## 6. Regras de trabalho

Estas regras valem para mim (Claude) em qualquer sessão neste projeto, e são a matéria-prima da constituição do Spec Kit:

- **Nunca afirmar que um repositório existe sem tê-lo consultado.** Toda menção carrega URL e data da consulta. Repositório plausível não é repositório real — esse é o erro mais provável e o mais caro aqui.
- **Toda métrica tem data de coleta.** Estrela envelhece; "12k estrelas" sem data é ruído.
- **Licença se lê**, do campo da API ou do arquivo `LICENSE`. Nunca se supõe pelo nome ou pela popularidade.
- **Rate limit:** token em `GITHUB_TOKEN` (env), backoff exponencial, cache local das respostas em disco. A Search API é mais restrita que a REST — não itere sem cache.
- **Na triagem não se clona repositório.** Só metadados, README, LICENSE e manifesto.
- **Nenhum segredo versionado.** `.env` no `.gitignore`, `.env.example` versionado.
- **Repositório `adotar` tem validade de 90 dias** e volta para a fila de reavaliação.
- **Respeitar `robots.txt` e ToS.** Este projeto usa a API oficial do GitHub, autenticada. Não fazemos scraping de HTML do GitHub.

---

## 7. Estrutura

```
CLAUDE.md              este documento — domínio, rubrica, regras
.specify/              Spec Kit: templates, scripts, constituição, feature.json
specs/<feature>/       spec.md · plan.md · tasks.md · research.md
                       data-model.md · contracts/ · quickstart.md
.env.example           GITHUB_TOKEN, GEMINI_API_KEY, OPENROUTER_API_KEY
pyproject.toml
src/radar/
  capabilities.py      mapa das 12 capacidades e termos de busca (fonte: §2)
  github.py            cliente da API: auth, rate limit (primário + secundário), cache condicional
  discovery.py         orquestração por capacidade — busca, persiste, resume
  collect.py           CLI (`python -m radar.collect`) — etapas 1–2 (feature 001-coleta-github)
  filters.py           heurísticas baratas (etapa 3)
  enrich.py            README, LICENSE, manifesto
  triage.py            CLI (`python -m radar.triage`) — etapas 3–4 (feature 002-triagem)
  llm.py               cliente com fallback Gemini → OpenRouter (feature 003-avaliacao)
  classify.py          LLM em lote: repositório → capacidade(s) + resumo (etapa 5)
  score.py             rubrica — eixos técnico e de negócio (etapa 6; eixo zero é manual, §3.3)
  evaluate.py          CLI (`python -m radar.evaluate`) — etapas 5–6 (feature 003-avaliacao)
  dedupe.py            consolida forks confirmados, sinaliza duplicidade não verificável (etapa 7)
  report.py            fichas .md + radar consolidado (etapas 8–9)
  curate.py            CLI (`python -m radar.curate`) — etapas 7–9 (feature 004-curadoria)
  store.py             SQLite
data/radar.db          fonte de verdade
docs/
  radar.md             consolidado: capacidade → repositórios adotados (gerado por 004-curadoria)
  repos/<owner>__<name>.md   ficha por avaliação, gerada por 004-curadoria
```

> **`specs/` ≠ `docs/`.** `specs/` é a especificação do que *nós* construímos (o radar). `docs/` é o **produto** do radar — as fichas dos repositórios avaliados. Não misturar.

### Proveniência de `.claude/skills/`, `.claude/rules/` e `.claude/agents/`

O projeto usava o plugin `ecc@ecc` (Everything Claude Code) como extensão. Em **2026-07-28**, seis skills, as rules Python/comuns e quatro agentes foram copiados do cache do plugin (`ecc 2.0.0`) para dentro do projeto, e o plugin foi **desabilitado** em `.claude/settings.json` (`"ecc@ecc": false`) — o projeto passou a ser autocontido.

**Skills copiadas:** `python-patterns`, `python-testing`, `tdd-workflow`, `verification-loop`, `eval-harness`, `security-review`; `rules/common/*` (8 arquivos); `rules/python/*` exceto `fastapi.md` (5 arquivos).

**Agentes copiados** (4 de 67 disponíveis no plugin) — `.claude/agents/`:

| Agente | Por quê |
|---|---|
| `python-reviewer` | stack é Python (Restrições Técnicas da constituição) |
| `security-reviewer` | Princípio IV (segredos, `GITHUB_TOKEN`, rate limit) e Princípio VI (README de terceiros como vetor de prompt injection) |
| `code-reviewer` | revisão de qualidade de código — papel distinto de `/speckit-analyze`, que audita consistência spec↔plan↔tasks, não qualidade do código em si |
| `silent-failure-hunter` | o pipeline depende de chamadas externas que falham de muitas formas (API do GitHub, LLM) — erro engolido em silêncio nessas chamadas é o tipo de falha mais caro de depurar depois |

**Deliberadamente fora:** `database-reviewer` é especialista em PostgreSQL/Supabase — não serve, o projeto usa SQLite (Restrições Técnicas). `planner` e `tdd-guide` foram descartados por sobreposição: planejamento já é feito por `/speckit-plan` (Princípio II exige spec antes de código — um agente de planejamento paralelo convida a pular esse portão) e TDD já está coberto pela skill `tdd-workflow`. Os outros 61 agentes são de domínios que não se aplicam (frameworks web, mobile, infra de rede, GAN harness, etc.) — nenhum foi revisado individualmente além de confirmar que o nome não sugeria fit óbvio.

**`data-scraper-agent` — integrada por padrão, não por fornecedor, e o arquivo foi inserido.** O nome combina com o projeto, mas o conteúdo original prescreve Notion/Sheets/Supabase como storage, Gemini Flash fixo como LLM e GitHub Actions como scheduler — os três contradiziam decisões já ratificadas. Em vez de copiar verbatim ou descartar em bloco, a constituição foi emendada para **1.1.0** (2026-07-28) e a skill foi **reescrita como fork** em `.claude/skills/data-scraper-agent/SKILL.md` — mesma estrutura de três camadas, stack trocada pela deste projeto (API do GitHub, não HTML; SQLite, não Notion; fallback entre modelos, sem fixar fornecedor). Copiar o texto original sem adaptar teria reintroduzido a contradição que a emenda resolveu.

| Da skill | Decisão | Onde entrou |
|---|---|---|
| Chamadas de LLM em lote, nunca uma por repositório | **adotado** (padrão, agnóstico de fornecedor) | §4 etapa 5; constituição, Restrições Técnicas |
| Cadeia de fallback entre modelos ante esgotamento de cota | **adotado** (padrão; o fornecedor fica para `/speckit-plan`) | §4 etapa 5; constituição, Restrições Técnicas |
| Decisão humana (accept/reject) realimentando o scoring futuro | **adotado**, sem infraestrutura nova — reaproveita a tabela `evaluations` que já íamos ter | §4 etapa 6; constituição, Princípio V |
| Storage em Notion/Sheets/Supabase | **rejeitado** — a rubrica precisa de junção relacional entre `repos` e `evaluations`; nenhum dos três serve isso sem virar um banco relacional por cima | constituição, Restrições Técnicas (reafirma SQLite) |
| Gemini Flash como LLM fixo | **rejeitado** — fornecedor é decisão de feature, não de constituição | — |
| GitHub Actions como agendador | **fora de escopo** — decisão operacional de feature futura, não princípio | — |

Ver o Sync Impact Report no topo de `.specify/memory/constitution.md` para a justificativa completa da emenda.

Estas cópias são **estáticas**: não recebem atualização automática do plugin. Se o `eval-harness` ou o `security-review` do ECC mudarem depois de 2026-07-28, esta cópia não acompanha — refresh é manual.

### Modelo de dados (SQLite)

```
repos(id, owner, name, url, description, language, license_spdx,
      stars, forks, contributors, open_issues, archived,
      pushed_at, collected_at)

repo_capabilities(repo_id, capability_slug, found_at)

collection_runs(id, capability_slug, started_at, finished_at,
                 status, candidates_found, error_message)

http_cache(cache_key, etag, response_json, cached_at)

screening_results(repo_id, status, reason, screened_at,
                   pushed_at_snapshot, archived_snapshot, license_snapshot)

enriched_content(repo_id, readme_present, readme_text,
                  license_present, license_text,
                  manifest_filename, manifest_present, manifest_text, enriched_at)

evaluations(id, repo_id, capability_slug, decision, reason,
            tech_notes, business_notes, blockers, evaluated_at, expires_at,
            pushed_at_snapshot, archived_snapshot, license_snapshot)
```

`decision` ∈ `adotar` | `observar` | `rejeitar`. `collection_runs.status` ∈ `ok` | `falhou`. `screening_results.status` ∈ `sobrevivente` | `descartado`. Datas em **ISO-8601 UTC** (`2026-07-28T14:30:00Z`).

**`repo_capabilities`, `collection_runs` e `http_cache`** foram adicionadas durante a implementação da feature `001-coleta-github` (2026-07-28) — não estavam neste documento na primeira versão, que só previa `repos` e `evaluations`. Detalhe e motivo de cada uma em `specs/001-coleta-github/data-model.md`. Achado relevante sobre `http_cache` naquela feature: a Search API do GitHub não devolve `ETag` (`Cache-Control: no-cache`), então a tabela ficou **inerte** para chamadas de busca.

**`screening_results` e `enriched_content`** foram adicionadas durante a implementação da feature `002-triagem` (2026-07-29) — detalhe e motivo em `specs/002-triagem/data-model.md`. Essa feature é justamente o endpoint futuro que a nota acima previa: `GET /repos/{owner}/{repo}` devolve `ETag`, então `http_cache` deixou de ser inerte — cache condicional funciona de verdade a partir daqui. `screening_results.reason` é um enum fechado em `snake_case`: `arquivado` | `sem_atividade_recente` | `licenca_incompativel` | `sem_readme` | `fork_sem_contribuicao_propria` (`NULL` quando `status = 'sobrevivente'`).

**`evaluations` foi materializada em código durante a implementação da feature `003-avaliacao` (2026-07-29)** — a tabela já estava descrita neste documento desde a primeira versão, mas nenhuma feature anterior chegou a executar o `CREATE TABLE`. Ao contrário de `screening_results`/`enriched_content` (uma linha por `repo_id`, sobrescrita a cada reexecução), `evaluations` é **append-only**: `id` autoincremento, sem `UNIQUE (repo_id, capability_slug)` — cada (re)avaliação insere uma linha nova, nunca sobrescreve, para preservar o histórico que a calibração (Princípio V) precisa ler. Os três campos `*_snapshot` (novos em relação à descrição original) espelham o mesmo padrão de `screening_results` — comparados contra `repos` a cada execução para decidir se uma avaliação `observar`/`rejeitar` ainda está vigente ou precisa ser refeita (`adotar` usa `expires_at`, 90 dias, em vez de snapshot). Detalhe completo em `specs/003-avaliacao/data-model.md`.

**Eixo zero (construir-ou-contratar, §3.3) permanece decisão manual do mantenedor, por capacidade** — `score.py` (feature `003-avaliacao`) aplica só os eixos técnico e de negócio por repositório; não há coluna nem tabela para o eixo zero, porque ele não é recalculado por repositório candidato.

### Ficha de repositório (`docs/repos/*.md`)

Cabeçalho fixo: repositório, URL, capacidade, decisão, licença, última coleta. Corpo: o que faz · como integra · o que custa para operar · bloqueios e alertas · veredito em uma frase.

---

## 8. Não-objetivos

- Não é crawler genérico da web.
- Não baixa código em massa nem faz análise estática de repositório.
- **Não publica nada em rede social nesta fase.** Publicação é capacidade 8 da camada B, ainda não implementada.
- Não implementa a camada B agora — só decide **com o que** ela será construída.

---

## 9. Critério de pronto — primeira rodada

Cada uma das 12 capacidades com **eixo zero decidido** (`oss` / `provedor` / `híbrido`) e, para as que ficaram em `oss` ou `híbrido`, **≥ 2 candidatos avaliados** e **≥ 1 marcado `adotar`** — ou declarada explicitamente **"sem opção open source viável"** com o motivo.

Um vazio declarado vale mais que um vazio silencioso: saber que a capacidade 8 não tem solução OSS confiável é uma decisão de arquitetura, não uma lacuna.
