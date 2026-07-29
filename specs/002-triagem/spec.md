# Feature Specification: Triagem — filtro heurístico e enriquecimento

**Feature Branch**: `002-triagem`

**Created**: 2026-07-29

**Status**: Draft

**Input**: User description: "002-triagem: filtros heurísticos baratos sobre os repositórios já coletados (repos arquivados, sem push há mais de 12 meses, licença bloqueada, sem README, fork sem commits próprios) rodam antes de qualquer chamada de LLM, e para os sobreviventes o sistema baixa README, LICENSE e o manifesto (pyproject.toml/package.json) via raw.githubusercontent.com — sem clonar o repositório. Cobre as etapas 3 e 4 do pipeline descrito em CLAUDE.md seção 4."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Filtro heurístico descarta candidatos óbvios (Priority: P1)

Como operador do radar, depois de coletar repositórios candidatos para uma capacidade (feature `001-coleta-github`), preciso que o sistema aplique critérios objetivos e baratos — arquivado, sem atividade recente, licença explicitamente incompatível, sem README, ou fork sem contribuição própria — para descartar o óbvio antes de gastar orçamento de LLM na classificação. Cada descarte carrega o motivo, para eu poder auditar a decisão sem reprocessar o repositório.

**Why this priority**: É o valor central da fatia — sem o filtro, todo repositório coletado (que pode chegar a centenas por capacidade) vira uma chamada de LLM, e o CLAUDE.md é explícito que o barato deve rodar antes do caro.

**Independent Test**: Rodar a triagem sobre um conjunto de repositórios já coletados que inclua pelo menos um caso de cada critério de descarte (arquivado, defasado, licença bloqueada, sem README, fork sem commits próprios) e um repositório limpo; confirmar que cada um recebe o resultado esperado (descartado com motivo específico, ou sobrevivente) sem nenhuma chamada de LLM ter sido feita.

**Acceptance Scenarios**:

1. **Given** um repositório coletado com `archived = true`, **When** a triagem roda, **Then** o repositório é marcado como descartado com motivo "arquivado".
2. **Given** um repositório coletado cujo último push foi há mais de 12 meses, **When** a triagem roda, **Then** o repositório é marcado como descartado com motivo "sem atividade recente".
3. **Given** um repositório cuja licença está na lista de licenças bloqueadas identificáveis por código SPDX (ex.: AGPL, BSL, segmento `NC` como em `CC-BY-NC-4.0`), **When** a triagem roda, **Then** o repositório é marcado como descartado com motivo "licença incompatível", citando a licença encontrada.
4. **Given** um repositório sem README, **When** a triagem roda, **Then** o repositório é marcado como descartado com motivo "sem README".
5. **Given** um fork que não tem nenhum commit próprio além do que já existia no repositório original, **When** a triagem roda, **Then** o repositório é marcado como descartado com motivo "fork sem contribuição própria".
6. **Given** um repositório que não se enquadra em nenhum critério de descarte, **When** a triagem roda, **Then** o repositório é marcado como sobrevivente e segue para o enriquecimento.

---

### User Story 2 - Enriquecimento dos sobreviventes (Priority: P2)

Como operador do radar, para cada repositório que sobrevive ao filtro heurístico, preciso que o sistema baixe o conteúdo do README, da licença e do manifesto do projeto (ex.: `pyproject.toml`, `package.json`), para que a etapa de classificação (feature futura) tenha o material necessário sem nunca precisar clonar o repositório.

**Why this priority**: Depende do filtro (US1) já ter reduzido o conjunto — sem isso, o enriquecimento gastaria banda e tempo em repositórios que já deveriam ter sido descartados. Mas é a segunda metade indispensável da fatia: sem o conteúdo baixado, a classificação da feature `003-avaliacao` não tem o que ler.

**Independent Test**: Rodar o enriquecimento sobre um repositório sobrevivente conhecido e confirmar que o conteúdo de README, LICENSE e manifesto (quando existentes) fica disponível para leitura, com a data da coleta registrada, e que em nenhum momento o repositório é clonado.

**Acceptance Scenarios**:

1. **Given** um repositório sobrevivente com README, LICENSE e manifesto presentes, **When** o enriquecimento roda, **Then** os três conteúdos ficam disponíveis, cada um com a data em que foi obtido.
2. **Given** um repositório sobrevivente sem manifesto reconhecível (ex.: projeto em outra linguagem sem `pyproject.toml`/`package.json`), **When** o enriquecimento roda, **Then** o sistema registra explicitamente a ausência do manifesto, sem falhar o restante do enriquecimento.
3. **Given** um repositório sobrevivente, **When** o enriquecimento roda, **Then** nenhum comando de clonagem de repositório é executado — apenas leitura direta dos arquivos individuais.

---

### User Story 3 - Reexecução não repete trabalho já feito (Priority: P3)

Como operador do radar, quero poder rodar a triagem de novo sobre o mesmo lote de repositórios (por exemplo, depois de uma nova rodada de coleta) sem que o sistema baixe de novo o conteúdo já enriquecido de repositórios que não mudaram, para não desperdiçar chamadas de rede à toa.

**Why this priority**: É uma otimização de custo e tempo, não um requisito para o valor central da fatia — as duas primeiras histórias já entregam a triagem funcional sozinhas.

**Independent Test**: Rodar a triagem duas vezes seguidas sobre o mesmo conjunto de repositórios coletados e confirmar que a segunda execução não refaz o download de README/LICENSE/manifesto de repositórios cujo conteúdo já havia sido obtido e cujos metadados não mudaram.

**Acceptance Scenarios**:

1. **Given** um repositório já enriquecido em uma execução anterior e sem mudança de metadados desde então, **When** a triagem roda de novo, **Then** o conteúdo já obtido é reaproveitado, sem novo download.
2. **Given** um repositório descartado em uma execução anterior por "sem atividade recente" cujo `pushed_at` mudou desde então (o mantenedor voltou a commitar), **When** a triagem roda de novo, **Then** o repositório é reavaliado do zero contra todos os critérios, podendo agora sobreviver.

---

### Edge Cases

- O que acontece quando a licença não está identificada de forma alguma (nem no campo da API, nem em arquivo `LICENSE` encontrável)? O repositório **não** é descartado automaticamente por isso — ausência de licença não está na lista explícita de licenças bloqueadas (CLAUDE.md §3.2) e a decisão de negócio sobre esse caso fica para a etapa de scoring humano/LLM, não para o filtro heurístico.
- O que acontece com um fork cujo repositório original foi apagado ou renomeado, impedindo comparar commits? O sistema não descarta por suposição — sem conseguir confirmar "sem contribuição própria" com evidência, o repositório segue como sobrevivente.
- O que acontece com um README ou manifesto muito grande? O sistema deve lidar com o conteúdo sem travar ou consumir recursos desproporcionais, aplicando um limite de tamanho razoável quando necessário.
- O que acontece se a chamada para buscar README, LICENSE ou manifesto falhar por erro de rede (não por ausência do arquivo)? O repositório não é descartado por isso — a falha fica registrada e o repositório pode ser reprocessado numa execução seguinte, sem interromper o enriquecimento dos demais.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: O sistema DEVE aplicar o filtro heurístico a todo repositório já coletado antes de qualquer chamada de classificação por LLM.
- **FR-002**: O sistema DEVE descartar repositórios marcados como arquivados.
- **FR-003**: O sistema DEVE descartar repositórios sem push há mais de 12 meses.
- **FR-004**: O sistema DEVE descartar repositórios cuja licença esteja identificada por um código SPDX presente na lista de licenças bloqueadas definida em CLAUDE.md §3.2 (AGPL, BSL, SSPL, segmento `NC` entre hífens, ex. `CC-BY-NC-4.0`). Licenças sem código SPDX estável — como as tipicamente descritas como "research only" — não têm sinal automático confiável para descarte nesta feature; ficam para julgamento humano/LLM na etapa de scoring (ver Assumptions).
- **FR-005**: O sistema DEVE descartar repositórios sem README.
- **FR-006**: O sistema DEVE descartar forks que não tenham nenhum commit próprio além do conteúdo herdado do repositório original.
- **FR-007**: O sistema DEVE registrar, para todo repositório descartado, o motivo específico do descarte (um dos critérios de FR-002 a FR-006).
- **FR-008**: O sistema DEVE, para todo repositório que sobreviver ao filtro heurístico, obter o conteúdo de README, LICENSE e manifesto (`pyproject.toml` ou `package.json`, conforme aplicável) sem clonar o repositório.
- **FR-009**: O sistema DEVE registrar a ausência de qualquer um desses três arquivos (README, LICENSE, manifesto) de forma explícita, sem tratar a ausência como erro.
- **FR-010**: O sistema NÃO DEVE, em nenhuma etapa desta feature, executar clonagem de repositório (`git clone` ou equivalente) — apenas leitura de arquivos individuais e metadados já coletados.
- **FR-011**: O sistema DEVE permitir reexecutar a triagem sobre o mesmo conjunto de repositórios sem interromper por causa de repositórios já processados anteriormente.
- **FR-012**: O sistema DEVE reaproveitar conteúdo já enriquecido de um repositório cujos metadados relevantes (`pushed_at`, `archived`, licença) não mudaram desde a última execução, evitando novo download.
- **FR-013**: O sistema DEVE reavaliar do zero, contra todos os critérios do filtro heurístico, qualquer repositório cujos metadados relevantes tenham mudado desde a última execução.
- **FR-014**: Uma falha de rede ao buscar README, LICENSE ou manifesto de um repositório NÃO DEVE interromper o processamento dos demais repositórios da mesma execução.

### Key Entities

- **Repositório** (já existente, da feature `001-coleta-github`): ganha um resultado de triagem — sobrevivente ou descartado — e, quando descartado, o motivo específico.
- **Conteúdo Enriquecido**: o texto de README, LICENSE e manifesto obtido para um repositório sobrevivente, junto com a data em que cada um foi obtido; ausência de qualquer um dos três é um estado válido e distinto de falha.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Para qualquer repositório já coletado, o operador consegue determinar se ele sobreviveu ou foi descartado pela triagem, e se descartado, por qual motivo específico, sem precisar inspecionar código ou logs.
- **SC-002**: 100% dos repositórios arquivados, sem atividade há mais de 12 meses, ou sob licença bloqueada são descartados antes de qualquer chamada de LLM.
- **SC-003**: Para 100% dos repositórios sobreviventes, o operador tem acesso ao conteúdo de README, LICENSE e manifesto (ou à confirmação explícita de que um desses arquivos não existe), sem que o sistema jamais tenha clonado o repositório.
- **SC-004**: Reexecutar a triagem sobre um conjunto de repositórios sem mudanças não gera novo download de conteúdo já enriquecido anteriormente.

## Assumptions

- A licença bloqueada é definida por uma lista explícita de códigos SPDX (CLAUDE.md §3.2), não por uma lista de permissão — uma licença fora da lista de bloqueio (incluindo licença desconhecida, ambígua, ou do tipo "research only", que tipicamente não tem código SPDX estável) segue para julgamento humano/LLM na etapa de scoring, não é descartada aqui.
- "Fork sem commits próprios" é determinado por evidência (comparação com o repositório original) — na ausência dessa evidência, o repositório não é descartado por suposição.
- Um manifesto reconhecível se limita, nesta feature, a `pyproject.toml` e `package.json` — outros formatos de manifesto (`Cargo.toml`, `go.mod`, etc.) ficam fora de escopo desta fatia e podem ser adicionados depois sem quebrar o que já existe.
- Os repositórios processados nesta feature já foram coletados pela feature `001-coleta-github` e existem na base local — esta feature não faz descoberta nova.
- "Mudança de metadados relevantes" (para fins de reprocessamento, FR-013) considera `pushed_at`, `archived` e a licença — os três sinais que alimentam os critérios de descarte desta feature.
