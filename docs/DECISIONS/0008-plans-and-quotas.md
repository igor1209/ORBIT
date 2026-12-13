# ADR-0008 — Planos e quotas sem cobrança

**Status:** aceito · 2026-12-12

## Contexto
A fase 6 pede planos (Free, Starter, Pro, Business, Enterprise), limites aplicados no backend e seguros sob concorrência, uso por organização, workflow e agente, e alertas. A cobrança real precisa continuar desligada até um provedor de pagamento ser configurado e validado. Também não devemos inventar preços.

## Decisão
- **O plano é uma coluna** (`organizations.plan`, com CHECK). Os limites ficam em código (`orbit/billing/plans.py`), não em tabela. Mudar um limite é uma decisão de produto revisada em PR, não um dado editável.
- **Os limites são provisórios e sem preço.** Foram dimensionados pelo custo de engenharia (linhas por passo, slots de worker, tokens). `GET /plans` não devolve preço.
- **A troca de plano é ação de operador** (`python -m orbit.billing.set_plan`), registrada em `audit_events`. Não existe endpoint de autoatendimento enquanto não houver pagamento.
- **A contagem é feita sob lock.** `plans.require()` faz `SELECT … FOR UPDATE` na linha da organização antes de contar, na mesma transação do INSERT. Criações concorrentes da mesma organização ficam serializadas e não passam do limite. O teste dispara 12 criações paralelas contra o limite de 5, e exatamente 5 passam.
- **O que é limitado e onde:**
  - workflows: na criação, inclusive a partir de template;
  - execuções do mês: em `trigger`, `retry` e webhook, antes de enfileirar;
  - membros e agentes: na criação;
  - tokens de IA do mês: antes de cada chamada ao modelo;
  - passos simultâneos: no claim, com `least(cap do plano, ORBIT_WORKER_ORG_MAX_RUNNING)`.
- **Quota excedida responde `402 quota_exceeded`** com `{metric, limit, used, plan}`. Um replay com Idempotency-Key devolve a execução existente antes de checar a quota.
- **O uso vem de linhas reais** (`GET /organizations/{org}/usage`). Mostra o uso por métrica no mês, por workflow e por agente, alertas a partir de 80% e o checklist de ativação. Não existe contador separado que possa divergir.

## Consequências
- A contagem com `count(*)` é barata nos volumes atuais. Com milhões de execuções por organização no mês, ela vira um contador mensal materializado.
- A quota de tokens é checada antes da chamada: uma única chamada pode ultrapassar o limite.
- `history_days` é informativo. A retenção continua manual (CLI) e ainda não usa o plano.
- Para ligar cobrança: provedor (ex.: Stripe) → webhook muda `plan` → ADR nova. Nenhum código de pagamento existe hoje.
