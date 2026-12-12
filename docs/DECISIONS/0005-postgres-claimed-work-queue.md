# ADR-0005 — Fila de trabalho reivindicada no PostgreSQL para o MVP

- Status: aceito
- Data: 2026-12-12 · Refina ADR-0002 (não o substitui)

## Decisão
- Todo estado de trabalho vive em `execution_steps` (um passo por nó, criado no disparo). Não há tabela outbox ainda.
- Workers reivindicam passos com uma única função `claim()` (`UPDATE … WHERE id IN (SELECT … FOR UPDATE OF s SKIP LOCKED)` com guarda `status = 'QUEUED'`), usada pelo poller hoje e por um consumidor amanhã.
- Todo enfileiramento passa por `_enqueue(step)` dentro da transação; no futuro ele também gravará `step.ready` na outbox.
- RabbitMQ entra depois apenas como aviso de latência; perder mensagens nunca perde trabalho.

## Consequências
- Latência de polling (0,5–2 s). Lease + heartbeat + sweeper cobrem a queda de workers; reentrega usa o mesmo `attempt` (mesma chave de idempotência).
