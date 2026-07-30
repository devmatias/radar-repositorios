# Feature Specification: Curadoria — deduplicação, fichas e radar consolidado

**Feature Branch**: `004-curadoria`

**Created**: 2026-07-29

**Status**: Draft

**Input**: User description: "004-curadoria: consolida os resultados de 003-avaliacao antes de publicar. Primeiro deduplica — forks do mesmo upstream e projetos que são o mesmo software renomeado, quando ambos foram avaliados separadamente, são consolidados numa única entrada (mantendo a de maior sinal: mais estrelas, mais atividade). Depois gera uma ficha `docs/repos/<owner>__<name>.md` por avaliação (cabeçalho fixo: repositório, URL, capacidade, decisão, licença, última coleta; corpo: o que faz, como integra, o que custa operar, bloqueios e alertas, veredito em uma frase — conteúdo vem de `evaluations.tech_notes`/`business_notes`/`blockers`/`reason`), e atualiza `docs/radar.md` consolidando capacidade → repositórios com decisão `adotar`. A curadoria humana é o mantenedor revisando essas fichas geradas (arquivo em disco, versionado em git) antes de decidir manter, editar ou descartar — o radar propõe a decisão, nunca a aprova sozinho (constituição, Fluxo de Desenvolvimento). Cobre as etapas 7, 8 e 9 do pipeline descrito em CLAUDE.md seção 4."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Deduplicação de forks verificáveis (Priority: P1)

Como operador do radar, depois que repositórios são avaliados (feature `003-avaliacao`), preciso que forks confirmados do mesmo repositório original sejam consolidados numa única entrada antes da publicação — mantendo o de maior sinal — para não publicar a mesma ferramenta duas vezes com fichas concorrentes.

**Why this priority**: publicar duplicatas mina a confiança no radar inteiro — é a primeira coisa que o mantenedor notaria de errado, e o próprio pipeline (CLAUDE.md §4) trata isso como pré-requisito antes de publicar.

**Independent Test**: rodar a curadoria sobre um conjunto de avaliações que inclua dois repositórios com relação de fork confirmada e confirmar que só o de maior sinal (estrelas/atividade) segue para publicação.

**Acceptance Scenarios**:

1. **Given** dois repositórios avaliados onde um é fork confirmado do outro, **When** a curadoria roda, **Then** o repositório com mais estrelas segue para publicação e o outro não gera ficha própria.
2. **Given** dois repositórios com relação de fork confirmada e sinal empatado em estrelas, **When** a curadoria roda, **Then** o critério de desempate (atividade mais recente, depois o coletado primeiro) decide de forma determinística — nunca aleatória.
3. **Given** um repositório sem nenhuma relação de fork confirmada com outro repositório avaliado, **When** a curadoria roda, **Then** ele segue para publicação normalmente, sem ser afetado pela deduplicação.

---

### User Story 2 - Geração de fichas individuais (Priority: P1)

Como operador do radar, quero que cada avaliação sobrevivente à deduplicação vire uma ficha em disco (`docs/repos/<owner>__<name>.md`), com cabeçalho fixo e corpo estruturado extraído da avaliação, para poder revisar, editar ou descartar cada proposta do radar antes de aceitá-la.

**Why this priority**: é o produto tangível da curadoria — sem a ficha, a avaliação fica presa no banco de dados, inacessível para revisão humana fora de consultas SQL.

**Independent Test**: rodar a geração de fichas sobre avaliações conhecidas (uma "adotar", uma "rejeitar") e confirmar que cada uma produz um arquivo com cabeçalho e corpo corretos, incluindo o caso de notas técnicas/de negócio ausentes.

**Acceptance Scenarios**:

1. **Given** uma avaliação com decisão "adotar" e notas técnicas/de negócio preenchidas, **When** a ficha é gerada, **Then** o arquivo contém repositório, URL, capacidade, decisão, licença, data da última coleta no cabeçalho, e o que faz/como integra/custo de operação/bloqueios e alertas/veredito no corpo.
2. **Given** uma avaliação sem `tech_notes`/`business_notes` preenchidos (só `reason`), **When** a ficha é gerada, **Then** o arquivo é gerado mesmo assim, usando o que existe — nunca falha por campo opcional ausente.
3. **Given** uma execução anterior já gerou a ficha de um repositório, **When** a curadoria roda de novo com uma avaliação mais recente para o mesmo par repositório+capacidade, **Then** a ficha é sobrescrita com o conteúdo atualizado.
4. **Given** um repositório com avaliações para mais de uma capacidade, **When** as fichas são geradas, **Then** existe uma ficha por par repositório+capacidade, não uma única ficha misturando decisões diferentes.

---

### User Story 3 - Radar consolidado (Priority: P2)

Como operador do radar, quero um único arquivo (`docs/radar.md`) mostrando, por capacidade, quais repositórios estão atualmente marcados "adotar", para ter uma visão geral sem abrir fichas uma a uma.

**Why this priority**: é uma vista agregada sobre o que a User Story 2 já produz — valiosa, mas a curadoria já entrega valor sem ela (cada ficha individual já é consultável).

**Independent Test**: rodar a atualização do radar consolidado sobre avaliações conhecidas e confirmar que cada capacidade lista exatamente os repositórios com decisão "adotar" vigente, e nenhum com "observar"/"rejeitar".

**Acceptance Scenarios**:

1. **Given** três avaliações "adotar" em capacidades diferentes e uma "rejeitar", **When** o radar consolidado é atualizado, **Then** o arquivo lista as três adotadas, agrupadas por capacidade, e omite a rejeitada.
2. **Given** uma execução anterior do radar consolidado, **When** ele é atualizado de novo após uma avaliação mudar de "adotar" para "rejeitar" (reavaliação), **Then** o repositório não aparece mais na lista.

---

### User Story 4 - Sinalização de duplicatas não verificáveis (Priority: P3)

Como operador do radar, quero que repositórios que pareçam ser o mesmo software mas sem relação de fork confirmável sejam sinalizados para minha revisão, em vez de silenciosamente consolidados ou silenciosamente ignorados, para eu não perder um caso real de duplicidade nem correr o risco de uma fusão errada.

**Why this priority**: é uma rede de segurança sobre um caso mais ambíguo — o valor central (User Stories 1–3) já funciona sem isso; esta história reduz o risco de falso negativo (duplicata não percebida) sem introduzir o risco maior de falso positivo (fusão de dois projetos diferentes).

**Independent Test**: preparar dois repositórios com nomes/descrições muito parecidos mas sem relação de fork confirmável, rodar a curadoria, e confirmar que ambos recebem ficha própria com uma nota sinalizando a suspeita.

**Acceptance Scenarios**:

1. **Given** dois repositórios com nome ou descrição muito similares e nenhuma relação de fork confirmável entre eles, **When** a curadoria roda, **Then** nenhum dos dois é descartado automaticamente, e ambas as fichas incluem uma nota sinalizando a possível duplicidade, citando o outro repositório.
2. **Given** dois repositórios com nomes/descrições diferentes, **When** a curadoria roda, **Then** nenhuma nota de possível duplicidade é adicionada.

---

### Edge Cases

- O que acontece com a avaliação do repositório "perdedor" de uma deduplicação? Continua registrada no banco (auditoria, Princípio III) — só não gera ficha própria; a ficha do vencedor menciona que outro repositório foi consolidado nele.
- O que acontece se `docs/radar.md` já existir de uma execução anterior? É sobrescrito por completo — esse arquivo é sempre derivado do estado atual das avaliações, sem edição manual persistente esperada nele (diferente das fichas individuais, que o mantenedor pode editar).
- O que acontece se duas avaliações do mesmo par repositório+capacidade existirem (histórico de reavaliação, `003-avaliacao`)? A ficha reflete sempre a avaliação mais recente — histórico anterior fica só no banco.
- O que acontece com um repositório cuja licença ficou "desconhecida" (nunca bloqueada nem confirmada, ver `002-triagem`/`003-avaliacao`)? A ficha mostra a licença tal como registrada, mesmo que seja "desconhecida" — nunca omite o campo.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: O sistema DEVE identificar pares de repositórios com relação de fork confirmável (um é fork direto do outro, verificável via metadado da API do GitHub) entre os repositórios com avaliação registrada.
- **FR-002**: O sistema DEVE consolidar cada par de forks confirmados numa única entrada para publicação, mantendo o de maior sinal (estrelas; empate resolvido por atividade mais recente; empate remanescente resolvido pelo repositório coletado primeiro).
- **FR-003**: O sistema NÃO DEVE consolidar automaticamente repositórios que pareçam ser o mesmo software sem relação de fork confirmável — deve sinalizar a suspeita para revisão humana (User Story 4), nunca mesclar nem descartar silenciosamente.
- **FR-004**: O sistema DEVE gerar um arquivo de ficha (`docs/repos/<owner>__<name>.md`, com sufixo de capacidade quando o repositório tiver avaliações para mais de uma) para cada avaliação sobrevivente à deduplicação.
- **FR-005**: A ficha DEVE conter, no cabeçalho: repositório, URL, capacidade, decisão, licença, data da última coleta.
- **FR-006**: O corpo da ficha DEVE conter: o que o repositório faz, como se integra, o que custa operar, bloqueios e alertas, e um veredito em uma frase — extraídos de `evaluations.tech_notes`, `business_notes`, `blockers` e `reason`.
- **FR-007**: O sistema DEVE atualizar `docs/radar.md`, consolidando por capacidade os repositórios com decisão "adotar" vigente.
- **FR-008**: Regenerar fichas e o radar consolidado DEVE sobrescrever o conteúdo anterior desses arquivos, refletindo sempre o estado mais recente das avaliações.
- **FR-009**: O sistema DEVE permitir a um repositório com avaliações para mais de uma capacidade ter uma ficha por par repositório+capacidade, nunca uma ficha só que misture decisões diferentes.
- **FR-010**: O sistema NÃO DEVE modificar `evaluations` durante esta feature — deduplicação e publicação afetam o que é exibido, nunca o histórico de avaliação já registrado.

### Key Entities

- **Ficha**: representação em arquivo de uma avaliação (par repositório+capacidade) sobrevivente à deduplicação — não é uma nova tabela, é a materialização em `docs/repos/*.md` do que já está em `evaluations`.
- **Radar consolidado**: visão agregada em `docs/radar.md`, por capacidade, dos repositórios com decisão "adotar" vigente — também derivada, não persistida em tabela própria.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Para qualquer par de repositórios que são forks confirmados um do outro, apenas uma ficha é publicada.
- **SC-002**: Toda avaliação sobrevivente à deduplicação tem uma ficha correspondente, sem intervenção manual.
- **SC-003**: O mantenedor consegue ver, em um único arquivo, todos os repositórios atualmente marcados "adotar", agrupados por capacidade.
- **SC-004**: Nenhuma decisão de negócio (adotar/observar/rejeitar) é alterada pela deduplicação ou pela publicação — só o que é exibido muda.
- **SC-005**: Repositórios suspeitos de serem o mesmo software sem confirmação de fork aparecem sinalizados nas fichas de ambos, nunca silenciosamente descartados nem silenciosamente mesclados.

## Assumptions

- "Curadoria humana" nesta feature é a revisão do mantenedor sobre os arquivos gerados em `docs/repos/` e `docs/radar.md` — versionados em git, editáveis ou descartáveis por fora da ferramenta. O radar não implementa um fluxo de aprovação interativo (aceitar/rejeitar via prompt de CLI); a aprovação é o próprio ato do mantenedor de manter, editar ou descartar o arquivo antes de commitar (consistente com a constituição: "o radar propõe, o mantenedor aprova").
- Relação de fork verificável é obtida via metadado da API do GitHub (campos `fork`/`parent`, já usados em `002-triagem`) — não persistido de forma reutilizável pela triagem, então esta feature pode precisar reconsultar esse metadado.
- Nenhum mecanismo novo de detecção de "mesmo software renomeado" além de heurística simples de nome/descrição é construído nesta feature — casos sem relação de fork confirmável são sinalizados para julgamento humano (User Story 4), nunca mesclados automaticamente, para evitar fusão incorreta de dois projetos diferentes (Princípio I: não afirmar o que não foi verificado).
- Repositório "perdedor" de uma deduplicação mantém sua avaliação intacta no banco — a deduplicação é uma decisão de publicação, não uma alteração de dado histórico (FR-010).
- Os repositórios processados nesta feature já foram avaliados pela feature `003-avaliacao` e existem em `evaluations` — esta feature não classifica nem pontua repositórios novos.
