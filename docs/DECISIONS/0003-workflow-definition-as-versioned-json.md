# ADR-0003 — Definição de workflow como documento JSON versionado

- Status: aceito
- Data: 2026-12-12

## Contexto
O prompt inicial lista `WorkflowNode` e `WorkflowConnection` como entidades. Modelá-las como tabelas exige versionar cada linha, reconstruir o grafo por joins e manter imutabilidade de versões publicadas linha a linha.

## Decisão
Nós e conexões são parte do documento `definition` (JSONB) de cada `workflow_version`, com `schema_version` explícito e validação estrutural em código puro (`orbit.workflows.definition`). Versões publicadas são imutáveis; editar cria um novo rascunho.

## Consequências
- Uma versão é um snapshot atômico: o motor executa exatamente o que foi publicado.
- Importação/exportação é trivial (o documento é o formato).
- Consultas analíticas por tipo de nó usam índices GIN/expressões JSONB quando necessárias.
- Migração de formato é feita por upgraders de `schema_version`, não por migrações de banco.
