# ORBIT — Execution Engine

> **Estado (MVP, ADR-0005):** implementado em `orbit.execution`: tabelas `workflow_executions`/`execution_steps`/`execution_events` (migração 0002), disparo manual com `Idempotency-Key`, máquina de estados CAS, DAG (`graph.advance`), worker `python -m orbit.execution.worker` com claim `SKIP LOCKED` no PostgreSQL, lease+heartbeat, retry com backoff, sweeper (leases expirados, `worker_lost`, `deadline_at` → `TIMED_OUT`), cancelamento e retry, executores (condition, delay, merge, validate, set_variable, transform, http_request com proteção SSRF).
> **Planejado (ainda não existe):** outbox + RabbitMQ (só como aviso de latência), gatilhos webhook/schedule executáveis, `WAITING`/`PAUSED`, aprovação humana, `execution_logs`, limites de concorrência por organização, `data.database_query` (precisa do cofre de credenciais, Fase 5), DLQ. O texto abaixo é o desenho original; onde diverge, vale o ADR-0005.

## Princípios

1. **PostgreSQL é a verdade.** Toda transição de estado é uma escrita transacional. Fila e cache são substituíveis sem perda.
2. **At-least-once + idempotência = efeito exatamente uma vez** para operações que suportam chave de idempotência; para as que não suportam, o resultado é registrado antes de avançar e o retry é explicitado na política do nó.
3. **Versão imutável.** Uma execução referencia uma `workflow_version` publicada e nunca muda de definição no meio.
4. **O motor não conhece UI nem IA.** Nós de IA são executores registrados como qualquer outro.

## Entidades

| Tabela | Papel |
|---|---|
| `workflow_executions` | uma execução: versão, estado, contexto de entrada, resultado, `idempotency_key`, `deadline_at`, `heartbeat_at` |
| `execution_steps` | um nó em uma tentativa: estado, input, output, erro, `attempt`, `idempotency_key`, durações |
| `execution_events` | log append-only de transições (fonte para timeline e auditoria) |
| `execution_logs` | logs estruturados emitidos pelos executores |
| `outbox` | eventos a publicar no RabbitMQ, gravados na mesma transação |

## Máquina de estados (execução)

```
CREATED ─▶ QUEUED ─▶ RUNNING ─┬─▶ COMPLETED
                      ▲  │    ├─▶ FAILED
                      │  ▼    ├─▶ TIMED_OUT
                 WAITING/PAUSED└─▶ CANCELLED (de qualquer estado não-terminal)
```

Transições permitidas são uma tabela explícita no código; qualquer outra é erro. Estados terminais: `COMPLETED`, `FAILED`, `CANCELLED`, `TIMED_OUT`.

## Ciclo de vida

1. **Disparo** (manual, schedule, webhook): `INSERT workflow_executions` com `UNIQUE (organization_id, idempotency_key)` — um webhook reentregue não cria segunda execução — e `INSERT outbox` na mesma transação.
2. **Relay** publica o evento `execution.ready` em `orbit.execution`.
3. **Worker de execução** consome, faz `SELECT … FOR UPDATE SKIP LOCKED` na execução, calcula os nós prontos (todas as entradas satisfeitas; `logic.merge` espera todas as ramificações ativas) e cria `execution_steps` + eventos de outbox para cada um.
4. **Worker do perfil do nó** (execution/integration/ai) executa o passo com `idempotency_key = {execution_id}:{node_id}:{attempt}`, grava output e transição em uma transação, publica `step.completed`.
5. Ramificação: só a saída (handle) produzida pelo nó propaga; ramos não tomados são marcados `SKIPPED` para que `merge` saiba o que esperar.
6. **Fim**: sem passos pendentes → estado terminal, resultado agregado.

## Retry, timeout, DLQ

- Política por nó: `max_attempts`, `backoff` (exponencial com jitter), `retry_on` (classes de erro: timeout, 5xx, 429). Erros de validação não são repetidos.
- Retry agendado via `next_attempt_at` (o scheduler reenfileira) — não por `sleep` no worker.
- Timeout por passo (aplicado pelo executor) e por execução (`deadline_at`, aplicado pelo scheduler).
- Mensagens que falham além do limite de entrega vão para `orbit.execution.dlq`; o estado no banco registra a falha. DLQ é diagnóstico, não estado.

## Pausa, retomada, aprovação humana

- `WAITING`: passo humano cria `approval` e para. A resposta (API) grava a decisão e publica `step.completed`.
- `PAUSED`: pedido do operador; workers não iniciam novos passos; passos em andamento terminam.
- Cancelamento: marca a execução; executores verificam um token de cancelamento entre operações.

## Recuperação

- Workers atualizam `heartbeat_at`. O scheduler varre `RUNNING` com heartbeat expirado e reenfileira.
- Um passo `RUNNING` órfão é reexecutado com o **mesmo** `attempt` → mesma chave de idempotência → o serviço externo (quando suporta) deduplica.
- Perda de RabbitMQ: o relay republica a outbox não confirmada. Perda de Redis: nenhum estado perdido.

## Concorrência

- Limites por organização e por workflow (`max_concurrent_executions`) verificados ao mover `CREATED → QUEUED`.
- Prefetch do consumidor limita trabalho em voo por worker.

## Isolamento de código

Nenhum código de usuário roda no processo da API ou do worker. Um futuro nó "Code" usará sandbox separado (container efêmero/gVisor ou WASM) com CPU, memória, tempo e rede limitados.
