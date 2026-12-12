# ADR-0002 — PostgreSQL como fonte de verdade; RabbitMQ para entrega; Redis efêmero

- Status: aceito
- Data: 2026-12-12

## Contexto
Execuções precisam sobreviver a reinícios sem duplicar efeitos externos. Filas em memória e Redis não garantem durabilidade transacional junto ao estado.

## Decisão
- Estado de execução, passos e eventos vivem no PostgreSQL.
- Publicação em fila via transactional outbox (mesma transação do estado).
- RabbitMQ entrega trabalho (at-least-once, DLQ, TTL de retry). Escolhido sobre Redis Streams por ack/nack, DLX e roteamento maduros.
- Redis só para cache, rate limiting, locks curtos e fan-out de eventos de UI.

## Consequências
- Consumidores precisam ser idempotentes (chaves de idempotência por passo).
- Varredura periódica de recuperação no scheduler.
- Três serviços de infraestrutura no ambiente local (aceitável via Docker Compose).
