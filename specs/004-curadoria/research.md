# Research: Curadoria — deduplicação, fichas e radar consolidado

**Feature**: `004-curadoria` | **Date**: 2026-07-29

---

## 1. Relação de fork verificável: reconsultar a API, não estender schema retroativo

O checklist da spec (`specs/004-curadoria/checklists/requirements.md`) sinalizou o risco: `fork`/
`parent` da API do GitHub já é consultado por `002-triagem` (`filters._is_fork_without_own_commits`,
via `github.get_repo`), mas nunca persistido — `screening_results` guarda só o resultado do
critério de descarte, não o dado bruto.

**Decision**: esta feature chama `github.get_repo(client, owner, name)` de novo para cada
repositório com pelo menos uma avaliação, em vez de alterar o schema de `screening_results`
retroativamente. `get_repo` já existe (`src/radar/github.py`, `002-triagem`), já é testado, e já
usa cache condicional por `ETag` (`http_cache`) — quando o repositório não mudou desde a última
triagem, a resposta é `304` e não conta cota do rate limit primário (confirmado empiricamente em
`002-triagem`, research.md §5 daquela feature: este é justamente o endpoint que "deixou de ser
inerte").

**Rationale**: alterar `screening_results` para guardar `is_fork`/`parent_full_name` exigiria (a)
migração do schema já em produção, (b) backfill dos dados existentes coletados antes desta feature
existir (que nunca guardaram esse campo), e (c) tocar em código de `002-triagem` já testado e
commitado sem uma necessidade concreta que justifique o risco de regressão. Reconsultar é mais
barato do que parece: o `ETag` já cacheado torna a maioria das chamadas um `304` — o mesmo padrão
que já vale a pena para `filters.py`.

**Alternatives considered**:
- Adicionar `is_fork`/`parent_full_name` a `screening_results` — rejeitado por reabrir uma feature
  já entregue sem necessidade concreta (YAGNI); a informação é obtível sob demanda a custo baixo.
- Assumir "sem relação de fork" quando o dado não está disponível — rejeitado: geraria falso
  negativo sistemático (nunca deduplicaria nada), o oposto do que a feature existe para fazer.

---

## 2. Agrupamento de forks: O(n) chamadas, não O(n²) comparações

**Decision**: para todo repositório com avaliação, chamar `get_repo` uma vez para obter `fork` e,
quando `true`, `parent.full_name`. Agrupar os repositórios avaliados por `parent.full_name` — dois
repositórios cujo `parent.full_name` resolve para o mesmo `owner/name` (ou um deles É o
`parent.full_name` do outro) formam um par confirmado. Isso é `O(n)` chamadas de API (uma por
repositório), seguido de agrupamento em memória — nunca uma comparação par-a-par entre todos os
repositórios avaliados.

**Rationale**: comparar cada par de repositórios exigiria `O(n²)` chamadas (ou verificações), caro
e desnecessário — a API já devolve exatamente a relação de parentesco de que se precisa numa única
chamada por repositório.

**Correção registrada durante o `/speckit-analyze`**: relação de fork é propriedade do
**repositório**, não da capacidade — o agrupamento MUST rodar sobre o universo completo de
repositórios avaliados (todas as capacidades), nunca só sobre o subconjunto de `--capability`
pedido nesta execução. Um par onde o original foi avaliado só para `video` e o fork só para
`audio` precisa ser detectado mesmo rodando `--capability audio` — `--capability` filtra só quais
pares **pós-dedup** geram ficha nesta execução, não o universo usado para descobrir os pares em
si (`tasks.md` T007).

---

## 3. Suspeita de duplicidade não verificável: heurística de nome, sem chamada nova

**Decision**: para repositórios sem relação de fork confirmada entre si (Decisão 2), comparar o
nome do repositório normalizado (minúsculo, sem separadores `-`/`_`/`.`) — dois repositórios com o
mesmo nome normalizado e owners diferentes são sinalizados como possível duplicidade (FR-003, US4).
Não dispara nenhuma chamada de API nova — usa só `repos.name`, já coletado.

**Rationale**: uma correspondência de nome exata (normalizada) é o sinal mais barato e menos
propenso a falso positivo grosseiro sem precisar de julgamento por LLM (fora de escopo desta
feature, que não faz nenhuma chamada de LLM — Constitution Check, Princípio VI). Não é perfeito
(não pega renomeações reais), mas é honesto sobre sua própria limitação — sinaliza para revisão
humana em vez de fingir certeza.

**Alternatives considered**:
- Comparação de similaridade textual de descrição (embeddings, distância de edição) — rejeitado
  por complexidade desproporcional ao valor nesta primeira versão (YAGNI); heurística de nome exato
  normalizado já cobre o caso mais comum (mesmo software, nome idêntico, dono diferente).
- Chamar um LLM para julgar similaridade — rejeitado: introduziria a primeira superfície de
  prompt-injection desta feature (nomes/descrições são conteúdo de terceiros) sem necessidade,
  quando o Constitution Check já estabeleceu que esta feature não precisa de LLM nenhum.

---

## 4. Formato de arquivo: Markdown gerado por template simples, sem motor de templates

**Decision**: gerar `docs/repos/*.md` e `docs/radar.md` com f-strings/concatenação simples em
Python — sem introduzir Jinja2 ou outro motor de templates.

**Rationale**: o formato já está integralmente especificado em `CLAUDE.md` §7 ("Cabeçalho fixo... 
Corpo...") e no `spec.md` desta feature (FR-005/FR-006) — é um documento curto e fixo, não uma
composição de múltiplos templates reutilizáveis. Adicionar uma dependência de templating para um
formato fixo de poucas seções seria complexidade sem necessidade concreta (YAGNI, mesmo raciocínio
já aplicado a `requests` vs. `httpx` em `001-coleta-github`).

---

## Sumário das decisões

| Área | Decisão | Verificado em |
|---|---|---|
| Dado de fork/parent | Reconsultar `github.get_repo` (já existe, já testado, ETag-cacheado) | `002-triagem` (código já commitado) |
| Agrupamento de forks | `O(n)` chamadas + agrupamento em memória por `parent.full_name` | julgamento de complexidade |
| Duplicidade não verificável | Heurística de nome normalizado, sem chamada nova | spec.md FR-003/US4, Constitution Check (sem LLM) |
| Geração de arquivo | f-strings, sem motor de templates | CLAUDE.md §7 (formato já fixo) |

Nenhum `NEEDS CLARIFICATION` remanescente.
