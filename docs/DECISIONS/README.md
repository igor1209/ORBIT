# Architecture Decision Records

| # | Decisão |
|---|---|
| [0001](0001-modular-monolith.md) | Monólito modular com processos por perfil |
| [0002](0002-postgres-source-of-truth.md) | PostgreSQL como fonte de verdade; RabbitMQ entrega; Redis efêmero |
| [0003](0003-workflow-definition-as-versioned-json.md) | Definição de workflow como JSON versionado |
| [0004](0004-python-async-stack.md) | Stack Python assíncrona |
| [0005](0005-postgres-claimed-work-queue.md) | Fila de trabalho reivindicada no PostgreSQL para o MVP (refina 0002) |
| [0006](0006-agents-as-workflow-nodes.md) | Agentes, delegação e aprovação humana como nós do motor existente |
| [0007](0007-access-environments-deployments.md) | API keys, papéis, ambientes, deploys e auditoria |
| [0008](0008-plans-and-quotas.md) | Planos e quotas sem cobrança |

Novo ADR: copie o formato, numere em sequência, nunca reescreva um ADR aceito — substitua-o por outro.
