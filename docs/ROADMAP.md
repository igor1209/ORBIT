# ORBIT — Roadmap

Cada fase entrega funcionalidade verificável e não quebra a anterior.

## Fase 0 — Discovery & Architecture ✅
Arquitetura, ADRs, modelo de dados inicial, desenho do motor.

## Fase 1 — Foundation ✅ (esta entrega)
Monorepo, API FastAPI, PostgreSQL + Alembic, organizações, workflows com definição versionada e validação, rascunho/publicação, frontend inicial, Docker Compose, CI, lint/tipos/testes.

**Fora da Fase 1:** Redis e RabbitMQ estão no Compose mas sem uso em código.

## Fase 2 — Identity & Organization
- Usuários, sessões (cookie httpOnly + CSRF) e/ou OIDC.
- Memberships multi-organização, equipes, papéis, permissões por recurso.
- Resolução do tenant pela sessão (remove o `localStorage` do frontend e o escopo por caminho sem auth).
- RLS no PostgreSQL. AuditLog inicial.
- Remover o bloqueio de inicialização em produção.

## Fase 3 — Workflow Core
- Editor visual com React Flow (`@xyflow/react`) + Zustand sobre o contrato existente.
- Schemas de `config` por tipo de nó; variáveis e linguagem de expressões restrita.
- Duplicar, arquivar, histórico/diff entre versões, importação com validação.
- Nós: Loop (subgrafo), Switch, Filter, Parallel Branch, subworkflows.

## Fase 4 — Execution Engine
Ver `EXECUTION_ENGINE.md`. Execuções, passos, eventos, outbox + relay, workers, scheduler, retry/timeout/DLQ, cancelamento/pausa, recuperação, disparo manual. **Marco: cenário 1 rodando ponta a ponta** (webhook → validate → HTTP → transform → condition → registro) contra um serviço HTTP de teste controlado.

## Fase 5 — Integrations
Cliente HTTP com proteção SSRF, webhooks de entrada, credenciais cifradas, registro de conectores (plugins versionados), teste de conexão, histórico de chamadas, rate limits. Primeiros conectores: HTTP genérico, PostgreSQL, GitHub.

## Fase 6 — Intelligence
Abstração de provedores (Claude primeiro), nós LLM/classificação/extração/decisão, geração de workflow a partir de linguagem natural (proposta validada pelo mesmo validador, nunca publicada sem confirmação), controle de custo e fallback.

## Fase 7 — Governance & Observability
Aprovações humanas, auditoria completa, políticas de execução, alertas, métricas, Execution Inspector, monitoramento de filas.

## Fase 8 — Commercialization
Planos, billing, limites por organização, administração empresarial, documentação pública, SDK e CLI.
