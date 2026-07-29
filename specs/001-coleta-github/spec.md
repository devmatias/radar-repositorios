# Feature Specification: Coleta via API do GitHub

**Feature Branch**: `001-coleta-github`

**Created**: 2026-07-28

**Status**: Draft

**Input**: User description: "Coleta via API do GitHub. Cobre as etapas 1-2 do pipeline da Camada A descrito em CLAUDE.md §4: Descoberta e Coleta. Para cada uma das 12 capacidades do mapa, buscar repositórios via GitHub Search API (texto e `topic:`), coletar metadados públicos padrão, persistir num armazenamento estruturado local com data de coleta, respeitando rate limit e usando exclusivamente a API oficial (nunca HTML nem clone). Sem duplicar repositório já coletado."

## Clarifications

### Session 2026-07-28

- Q: Quando a coleta pausa automaticamente por causa do limite de requisições da API, o
  mantenedor deve ver alguma indicação de que ela está pausada (e não travada), ou o silêncio
  durante a pausa é aceitável? → A: Emitir uma mensagem quando a pausa começa e quando a execução
  retoma, sem atualização contínua durante a espera (Opção A).
- Q: O resumo final deve diferenciar "capacidade sem nenhum resultado relevante encontrado" de
  "capacidade cuja busca falhou por erro", ou os dois casos podem aparecer como a mesma contagem
  zero? → A: O resumo marca explicitamente cada capacidade como "zero resultados" ou "falhou",
  nunca trata os dois como equivalentes (Opção A).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Descobrir candidatos para uma capacidade (Priority: P1)

Como mantenedor do projeto, eu quero rodar a coleta para uma capacidade específica do mapa (por
exemplo, "audio") e receber uma lista de repositórios candidatos com seus metadados essenciais já
coletados — sem precisar pesquisar manualmente no GitHub e copiar dados um por um.

**Why this priority**: é a unidade mínima de valor do sistema. Sem conseguir coletar candidatos
para uma única capacidade, nada mais no pipeline tem o que processar.

**Independent Test**: rodar a coleta para uma única capacidade e conferir que os repositórios
retornados correspondem a uma busca manual equivalente no site do GitHub, com os metadados
coletados corretos e a data de coleta registrada.

**Acceptance Scenarios**:

1. **Given** os termos de busca da capacidade "audio" estão definidos, **When** a coleta é
   executada para essa capacidade, **Then** uma lista de repositórios candidatos é retornada com
   metadados completos e data de coleta registrada em cada um.
2. **Given** um termo de busca não retorna nenhum resultado relevante, **When** a coleta roda,
   **Then** a capacidade fica registrada com zero candidatos, sem interromper a execução.

---

### User Story 2 - Coletar as 12 capacidades numa única execução (Priority: P1)

Como mantenedor do projeto, eu quero rodar a coleta para todas as 12 capacidades do mapa numa
única execução e obter o conjunto completo de candidatos persistido, pronto para a próxima etapa
(triagem).

**Why this priority**: sem isso, o critério de pronto da primeira rodada (CLAUDE.md §9) não pode
nem começar a ser avaliado — ele exige candidatos para cada uma das 12 capacidades.

**Independent Test**: rodar a coleta completa uma vez e verificar que todas as 12 capacidades têm
pelo menos uma tentativa de busca registrada (mesmo que o resultado seja zero candidatos).

**Acceptance Scenarios**:

1. **Given** as 12 capacidades e seus termos de busca, **When** a coleta completa roda, **Then**
   existe um registro de tentativa de busca para cada uma das 12 capacidades.
2. **Given** a execução é interrompida no meio (por exemplo, falha de rede), **When** ela é rodada
   novamente, **Then** o progresso já persistido não se perde e repositórios já coletados não são
   duplicados.

---

### User Story 3 - Repetir a coleta sem duplicar nem estourar o limite da API (Priority: P2)

Como mantenedor do projeto, eu quero re-rodar a coleta periodicamente sem gerar duplicatas do
mesmo repositório e sem que a execução falhe por exceder o limite de requisições da API.

**Why this priority**: importante para uso recorrente e sustentável do radar, mas o MVP (P1) já
entrega valor real mesmo rodando manualmente uma única vez.

**Independent Test**: rodar a coleta duas vezes seguidas para a mesma capacidade e confirmar que
nenhum repositório aparece duplicado no resultado, e que chamadas já em cache não repetem contra a
API dentro da janela de reaproveitamento.

**Acceptance Scenarios**:

1. **Given** um repositório já coletado anteriormente aparece de novo numa busca, **When** a
   coleta roda de novo, **Then** o registro existente é atualizado, não duplicado.
2. **Given** o limite de requisições da API está prestes a se esgotar, **When** a coleta está em
   andamento, **Then** a execução pausa e retoma automaticamente quando o limite se renova, sem
   abortar.

---

### Edge Cases

- O que acontece quando um termo de busca não retorna nenhum repositório?
- Como o sistema trata um repositório que muda de owner/nome entre duas coletas?
- O que acontece se a credencial de acesso à API for inválida ou expirar no meio da execução?
- Como o sistema trata um repositório sem licença declarada?
- O que acontece se a API do GitHub ficar temporariamente indisponível?
- Como o sistema trata um repositório que aparece em buscas de mais de uma capacidade?

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: O sistema MUST buscar repositórios no GitHub usando os termos de busca já definidos
  para cada uma das 12 capacidades do mapa do projeto.
- **FR-002**: O sistema MUST coletar, para cada repositório encontrado, um conjunto padrão de
  metadados públicos (indicadores de popularidade e atividade, licença, linguagem principal,
  status de arquivamento).
- **FR-003**: O sistema MUST registrar a data e hora em que cada conjunto de metadados foi
  coletado.
- **FR-004**: O sistema MUST persistir os candidatos coletados em um armazenamento estruturado
  local, associando cada repositório à(s) capacidade(s) para as quais foi encontrado.
- **FR-005**: O sistema MUST evitar registros duplicados do mesmo repositório quando encontrado
  por buscas diferentes ou em execuções repetidas — atualizando o registro existente em vez de
  criar um novo.
- **FR-006**: O sistema MUST operar exclusivamente através da API oficial e autenticada do
  GitHub; MUST NOT inspecionar páginas HTML do GitHub nem clonar repositórios nesta etapa.
- **FR-007**: O sistema MUST respeitar os limites de requisição da API, pausando e retomando
  automaticamente quando o limite é atingido, sem falhar a execução. MUST emitir uma mensagem ao
  mantenedor quando a pausa começa e quando a execução retoma, para que uma pausa longa nunca seja
  confundida com travamento (Clarifications, sessão 2026-07-28).
- **FR-008**: O sistema MUST reaproveitar respostas já obtidas da API dentro de uma janela de
  tempo razoável, reduzindo chamadas repetidas em execuções subsequentes.
- **FR-009**: O sistema MUST continuar a coleta das demais capacidades quando uma busca
  específica falhar ou não retornar resultados, sem interromper a execução inteira. MUST registrar
  esses dois casos de forma distinta — "busca sem resultado relevante" e "busca que falhou por
  erro" nunca podem ficar indistinguíveis um do outro (Clarifications, sessão 2026-07-28): um é uma
  conclusão válida sobre a capacidade, o outro exige nova tentativa.
- **FR-010**: O sistema MUST permitir executar a coleta para todas as capacidades de uma vez ou
  para uma capacidade específica isoladamente.
- **FR-011**: O sistema MUST apresentar, ao final da execução, um resumo de quantos candidatos
  foram encontrados por capacidade, marcando explicitamente cada capacidade como "zero resultados"
  ou "busca falhou" quando aplicável — as duas situações MUST NOT aparecer como a mesma contagem
  zero sem distinção (Clarifications, sessão 2026-07-28).
- **FR-012**: O sistema MUST falhar de forma clara e imediata se a credencial de acesso à API não
  estiver configurada, em vez de tentar prosseguir sem autenticação.

### Key Entities *(include if feature involves data)*

- **Repositório candidato**: um repositório do GitHub encontrado durante a busca de uma
  capacidade. Atributos-chave: identificação (dono, nome, URL), indicadores de popularidade e
  atividade, licença, e a data em que essas informações foram coletadas.
- **Capacidade**: uma das 12 categorias do mapa de necessidades do projeto, cada uma com seus
  próprios termos de busca. Um repositório pode estar associado a mais de uma capacidade.
- **Execução de coleta**: o registro de quando a coleta rodou, para quais capacidades, e quantos
  candidatos resultaram — usado para auditoria e para decidir quando repetir uma busca.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Uma execução completa da coleta cobre as 12 capacidades do mapa sem intervenção
  manual durante o processamento.
- **SC-002**: Rodar a coleta duas vezes seguidas para a mesma capacidade não produz nenhum
  repositório duplicado no resultado.
- **SC-003**: Nenhuma execução falha por exceder o limite de requisições da API — ao atingir o
  limite, a execução pausa e conclui automaticamente em vez de abortar, sinalizando claramente o
  início e o fim de cada pausa (nunca silêncio total durante a espera).
- **SC-004**: 100% dos repositórios coletados têm data de coleta registrada; nenhum registro fica
  sem essa informação.
- **SC-005**: Uma execução completa para as 12 capacidades conclui dentro de uma única sessão de
  trabalho, mesmo respeitando os limites de requisição da API.

## Out of Scope

- Filtro heurístico sobre os candidatos coletados (repositório arquivado, sem atividade recente,
  licença bloqueada) — etapa seguinte do pipeline (triagem).
- Enriquecimento com conteúdo de README, LICENSE ou manifesto do repositório.
- Classificação e scoring por LLM contra a rubrica de avaliação.
- Deduplicação de forks do mesmo projeto upstream (esta feature só evita duplicar o mesmo
  owner+nome; forks distintos do mesmo software original continuam sendo candidatos separados).
- Geração de fichas de repositório e do radar consolidado.
- Curadoria humana (aprovação/rejeição final).
- Qualquer forma de agendamento ou execução automática recorrente.

## Assumptions

- O repositório de destino (dono + nome) é a chave de identidade usada para deduplicação nesta
  etapa; identificar forks do mesmo projeto upstream como duplicatas é tratado numa etapa
  posterior do pipeline (curadoria), não aqui.
- O volume de resultados por termo de busca é limitado pela própria busca do GitHub; esta feature
  não pretende esgotar exaustivamente cada busca, apenas coletar uma amostra ampla o suficiente
  para alimentar a triagem seguinte.
- A execução é iniciada manualmente pelo mantenedor; não há gatilho automático ou agendado nesta
  feature — agendamento é uma decisão em aberto, fora de escopo até haver necessidade real.
- O armazenamento estruturado local já decidido pelo projeto é reaproveitado nesta feature; esta
  spec não reabre essa escolha.
- A forma exata de obter indicadores mais custosos (como contagem precisa de contribuidores) fica
  para o plano técnico desta feature — a spec exige o dado, não o método de obtê-lo.
