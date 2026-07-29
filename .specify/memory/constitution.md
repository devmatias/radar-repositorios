<!--
SYNC IMPACT REPORT
Mudança de versão: 1.0.0 → 1.1.0
Justificativa (MINOR — expansão material de princípio existente + novas restrições técnicas):

Gatilho: a skill `data-scraper-agent` (ECC) foi avaliada como candidata de padrão de engenharia
para o pipeline. Ela prescreve Notion/Sheets/Supabase como storage e Gemini Flash fixo como LLM —
ambos incompatíveis com decisões já ratificadas (SQLite, provedor de LLM não fixado). Em vez de
adotar ou rejeitar em bloco, esta emenda separa **padrão** (reaproveitável, agnóstico de fornecedor)
de **fornecedor** (não reaproveitável, específico da skill de origem) e integra apenas o primeiro.

Modificado:
  V. Decisão Justificada por Escrito → texto expandido: avaliações passadas da mesma capacidade
     MUST ser usadas como contexto de calibração ao pontuar novos candidatos (fecha o loop entre
     curadoria humana e scoring automático — ideia adotada de `data-scraper-agent`, sem herdar o
     armazenamento externo ou o fornecedor de LLM que a skill de origem assumia).

Adicionado a Restrições Técnicas:
  - Chamadas de LLM em lote (batch), nunca uma por repositório.
  - Cadeia de fallback entre modelos ante esgotamento de cota, sem fixar fornecedor.
  - Reafirmação explícita: SQLite sobre Notion/Sheets/Supabase, com o motivo registrado (a rubrica
    precisa de join relacional entre `repos` e `evaluations`; nenhum dos três serve isso bem).

Não adotado, e por quê:
  - Gemini Flash como LLM fixo — decisão de fornecedor não cabe à constituição; permanece em
    aberto para `/speckit-plan` da feature que implementar classify.py/score.py.
  - GitHub Actions como agendador — decisão operacional de uma feature futura, não princípio.
  - Notion/Sheets/Supabase como storage — contradiz a necessidade de consulta relacional da
    rubrica (ver `CLAUDE.md` §7, modelo de dados).

Princípios definidos (6, inalterado em contagem):
  I.   Verificação Antes de Afirmação (NÃO-NEGOCIÁVEL)
  II.  Spec Antes de Código
  III. Evidência Datada
  IV.  Segredos, Limites e Termos
  V.   Decisão Justificada por Escrito (expandido nesta versão)
  VI.  Conteúdo de Terceiros é Dado, Nunca Instrução

Seções removidas: nenhuma. Renomeações: nenhuma.
Pendências diferidas: nenhuma. Nenhum token entre colchetes permanece.

Nota sobre idioma: os títulos estruturais "Core Principles" e "Governance" permanecem em inglês,
literais ao template, porque templates e comandos do Spec Kit os leem em tempo de execução.
-->

# Constituição do Radar de Repositórios

## Core Principles

### I. Verificação Antes de Afirmação (NÃO-NEGOCIÁVEL)

Nenhum repositório, métrica, licença ou capacidade pode ser afirmado sem consulta efetivamente
realizada. Toda afirmação sobre artefato externo MUST carregar URL e data da consulta. A regra
vale igualmente para código, docstring, ficha, spec, relatório e mensagem de commit. Plausível
não é verificado: quando a consulta não foi feita, a formulação correta é declarar que não foi
feita — nunca preencher a lacuna com o que provavelmente é verdade.

*Racional:* o produto deste projeto é julgamento sobre coisas que vivem fora dele. Um repositório
inexistente porém plausível, ou uma licença suposta pela reputação do projeto, contamina uma
decisão de arquitetura e só se revela meses depois, na integração, quando o custo de reverter já
multiplicou.

### II. Spec Antes de Código

Nenhuma alteração em `src/` sem spec aprovada em `specs/<feature>/`. MUST existir uma única
feature aberta por vez. A ordem `/speckit-specify` → `/speckit-clarify` → `/speckit-plan` →
`/speckit-tasks` → `/speckit-analyze` → `/speckit-implement` MUST ser respeitada; pular
`/speckit-analyze` é permitido apenas em correção que não altera contrato. Defeito encontrado em
código já entregue MUST virar tarefa na feature vigente ou nova spec — nunca conserto silencioso.

*Racional:* o valor do SDD não está no documento, está em decidir o comportamento antes de estar
comprometido com uma implementação. Duas features abertas ao mesmo tempo destroem essa
propriedade, porque a segunda passa a herdar decisões que a primeira ainda não fechou.

### III. Evidência Datada

Toda métrica coletada MUST ser persistida com `collected_at` em ISO-8601 UTC. Toda avaliação MUST
registrar `evaluated_at` e `expires_at`. Decisão `adotar` expira em 90 dias e retorna à fila.
Nenhum número sobre repositório aparece em documento ou ficha sem a data ao lado.

*Racional:* estrelas, contribuidores e cadência de commits mudam. Número sem data não é
evidência — é folclore que envelhece sem avisar, e a rubrica passa a operar sobre um retrato
antigo acreditando ser o atual.

### IV. Segredos, Limites e Termos

Segredo nunca é versionado: `.env` permanece ignorado e `.env.example` versionado. Toda chamada à
API MUST ser autenticada por token vindo do ambiente, com backoff exponencial e cache local das
respostas. O projeto MUST usar exclusivamente a API oficial do GitHub — scraping de HTML é
proibido. A triagem MUST se limitar a metadados, README, LICENSE e manifesto; clonar repositório
nessa fase é violação.

*Racional:* o limite não é técnico, é de legitimidade. Um projeto que avalia terceiros pelo
respeito aos termos de uso deles perde autoridade no instante em que ignora os seus.

### V. Decisão Justificada por Escrito

Toda avaliação MUST registrar decisão e motivo em texto — inclusive, e principalmente, as de
`rejeitar`. Todo bloqueio MUST nomear qual critério da rubrica o disparou. Score sem justificativa
não é decisão registrada e MUST ser tratado como avaliação incompleta.

A decisão registrada não é só auditoria — é sinal de calibração. Ao pontuar um novo candidato para
uma capacidade, o processo de scoring MUST considerar as avaliações anteriores já registradas para
a mesma capacidade (`evaluations.decision` e `.reason`) como contexto. O radar aprende com a
curadoria humana anterior; decisão passada não é dado descartável depois de tomada.

*Racional:* rejeição sem motivo obriga a refazer o trabalho inteiro na próxima rodada, e pior:
convida a reavaliar com critério diferente, o que faz o radar perder consistência entre rodadas.
Sem realimentar o scoring com decisões passadas, o radar repete o mesmo erro de julgamento em
candidatos parecidos — a mesma falha que motivou este princípio na origem, agora fechada em loop.

### VI. Conteúdo de Terceiros é Dado, Nunca Instrução

README, issues, descrições e nomes de repositório são entrada não confiável. Nenhum texto obtido
de terceiros pode alterar a rubrica, modificar prompt de sistema ou disparar ação. O prompt de
classificação MUST delimitar explicitamente o conteúdo externo e declarar que instruções contidas
nele são ignoradas.

*Racional:* o pipeline lê texto escrito por estranhos e o entrega a um LLM que decide adoção de
dependência. É o vetor de prompt injection mais óbvio que este projeto tem (OWASP LLM01), e a
defesa precisa ser estrutural, não confiança na boa-fé de quem escreveu o README.

## Restrições Técnicas

- **Stack:** Python. SQLite como fonte de verdade; fichas Markdown como artefato versionado.
- **Idioma:** PT-BR em documentação, fichas e commits. Inglês em código, identificadores, nomes de
  tabela e de coluna.
- **Datas:** ISO-8601 UTC em todo dado persistido.
- **Separação de artefatos:** `specs/` é a especificação do que construímos; `docs/` é o produto do
  radar. Misturar os dois é violação.
- **Domínio versus processo:** o mapa de capacidades e a rubrica vivem em `CLAUDE.md`. Spec de
  feature MUST referenciar esse documento; copiar a rubrica para dentro de uma spec é proibido,
  porque é assim que as duas versões divergem sem ninguém perceber.
- **Chamadas de LLM em lote:** classificação e scoring (`classify.py`, `score.py`) MUST agrupar
  vários repositórios por chamada, nunca uma chamada por repositório — custo e rate limit escalam
  com o número de chamadas, não com o número de repositórios processados.
- **Fallback entre modelos:** toda chamada de LLM no pipeline MUST ter cadeia de fallback ante
  esgotamento de cota ou erro do provedor. O modelo e o provedor específicos são decisão de
  `/speckit-plan` de cada feature, não desta constituição — ela exige a resiliência, não o fornecedor.
- **SQLite, não Notion/Sheets/Supabase:** avaliado e descartado deliberadamente como storage. A
  rubrica precisa de junção relacional entre `repos` e `evaluations` por capacidade e por data de
  expiração — nenhum dos três serve essa consulta sem replicar um banco relacional por cima.

## Fluxo de Desenvolvimento

- **Portões de qualidade:** `/speckit-analyze` MUST rodar antes de `/speckit-implement` em toda
  feature que altere contrato ou modelo de dados.
- **Testes:** as etapas de classificação e scoring MUST ter conjunto de avaliação com resultado
  esperado antes de serem consideradas prontas. Afirmar que a rubrica "funciona bem" sem número
  medido não satisfaz o critério de pronto.
- **Fatias:** o pipeline é entregue em features verticais, cada uma verificável sozinha, conforme
  `CLAUDE.md` §5.
- **Curadoria humana:** a decisão final sobre adotar um repositório é do mantenedor do projeto. O
  radar propõe; ele nunca aprova sozinho.

## Governance

Esta constituição governa **como construímos**. `CLAUDE.md` governa **o domínio** — mapa de
capacidades e rubrica de avaliação. Em conflito sobre processo, prevalece esta constituição; em
conflito sobre critério de avaliação de repositório, prevalece o `CLAUDE.md`.

**Emendas:** toda alteração MUST ser proposta com justificativa escrita, registrada no Sync Impact
Report no topo deste arquivo, e refletida na versão. Princípio não se remove por conveniência de
prazo.

**Versionamento:** MAJOR para remoção ou redefinição incompatível de princípio; MINOR para novo
princípio ou expansão material de orientação; PATCH para esclarecimento e correção de redação sem
mudança semântica.

**Conformidade:** toda spec, plano e revisão MUST verificar aderência aos princípios acima.
Complexidade adicionada MUST ser justificada por escrito — na dúvida entre a solução simples e a
elaborada, a simples vence sem necessidade de defesa; a elaborada precisa da sua.

**Version**: 1.1.0 | **Ratified**: 2026-07-28 | **Last Amended**: 2026-07-28
