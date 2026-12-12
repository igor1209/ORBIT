# ORBIT — Arquitetura

> Estado: fundação (Fase 1). Seções marcadas **[planejado]** ainda não existem no código.

## 1. Visão geral

ORBIT é um **monólito modular** com **processos separados por perfil operacional**. Um único pacote Python (`orbit`) contém todos os domínios; o mesmo código é iniciado em papéis diferentes:

| Processo | Papel | Estado |
|---|---|---|
| `api` | HTTP (FastAPI): contratos públicos, autenticação, CRUD, webhooks de entrada | implementado (parcial) |
| `scheduler` | Converte schedules em execuções; varre execuções vencidas (timeouts, retries, retomadas) | [planejado — Fase 4] |
| `worker-execution` | Avança execuções: resolve o grafo, despacha passos | [planejado — Fase 4] |
| `worker-integration` | Executa passos com I/O externo (HTTP, e-mail, conectores) | [planejado — Fase 5] |
| `worker-ai` | Chamadas a provedores de IA, com controle de custo | [planejado — Fase 6] |
| `outbox-relay` | Publica eventos da tabela outbox no RabbitMQ | [planejado — Fase 4] |
| `web` | SPA React servida por Nginx em produção | implementado (parcial) |

Separar processos permite escalar e isolar falhas (uma integração lenta não bloqueia a API) sem a complexidade de microsserviços: um repositório, um modelo de dados, um deploy versionado.

```
              ┌──────────────┐
  Browser ──▶ │  web (React) │
              └──────┬───────┘
                     │ REST / SSE
              ┌──────▼───────┐      ┌───────────────┐
  Webhooks ─▶ │     api      │─────▶│  PostgreSQL   │◀─────────────┐
              └──────┬───────┘      │ (verdade)     │              │
                     │              │  + outbox     │              │
                     │              └──────┬────────┘              │
                     │                     │ relay                 │
                     │              ┌──────▼────────┐              │
                     │              │   RabbitMQ    │ (entrega)    │
                     │              └──┬─────┬──────┘              │
                     │                 │     │                     │
              ┌──────▼──────┐   ┌──────▼─┐ ┌─▼──────────┐ ┌────────┴──┐
              │    Redis    │◀──│ exec   │ │ integration│ │ scheduler │
              │ (cache,     │   │ worker │ │ / ai worker│ └───────────┘
              │ rate limit) │   └────────┘ └────────────┘
              └─────────────┘
```

## 2. Domínios (módulos em `apps/api/src/orbit/`)

| Módulo | Responsabilidade | Fase |
|---|---|---|
| `core` | Configuração, logging, banco, erros, tipos compartilhados | 1 ✅ |
| `health` | Liveness/readiness | 1 ✅ |
| `organizations` | Tenant raiz | 1 ✅ (sem auth) |
| `workflows` | Definição versionada, validação estrutural, rascunho/publicação | 1–3 ✅ (núcleo) |
| `identity` | Usuários, equipes, papéis, permissões, sessões | 2 |
| `execution` | Máquina de estados, grafo de dependências, checkpoints, outbox | 4 |
| `integrations` | Credenciais, conectores, plugins, webhooks | 5 |
| `intelligence` | Provedores de IA, nós de IA, geração de workflows | 6 |
| `governance` | Auditoria, aprovações, políticas, limites | 7 |

Regras de dependência:

- `workflows.definition` é **puro** (sem banco, sem HTTP). Editor, API, motor e IA consomem o mesmo contrato.
- `execution` depende de `workflows.definition`, nunca da UI nem de provedores de IA. Nós de IA são executores registrados como qualquer outro.
- Domínios não importam modelos ORM uns dos outros fora de suas fronteiras de serviço, exceto `organizations` (chave de tenant).

## 3. Definição de workflow

O canvas é uma **representação** de um documento JSON versionado (`schema_version`), validado no backend:

```json
{
  "schema_version": 1,
  "nodes": [{"id": "n1", "type": "trigger.manual", "name": "Start", "config": {}, "position": {"x": 0, "y": 0}}],
  "edges": [{"id": "e1", "source": "n1", "target": "n2", "source_handle": "out"}]
}
```

- Nós e conexões ficam **dentro** do JSON da versão, não em tabelas próprias (ver ADR-0003). Uma versão publicada é imutável e executada exatamente como foi publicada.
- Validação estrutural: IDs únicos, tipos conhecidos no registro de nós, arestas válidas, handles existentes, grafo acíclico, pelo menos um gatilho, gatilhos sem entrada, nós alcançáveis a partir de um gatilho. Repetições serão modeladas por nós `logic.loop` com subgrafo, não por ciclos.
- Rascunhos podem estar inválidos (o usuário está editando); **publicação exige validação sem erros**.

## 4. Fluxo de execução [planejado — Fase 4]

1. Disparo (manual, schedule, webhook) cria `workflow_execution` (estado `CREATED`) apontando para uma `workflow_version` publicada, com `idempotency_key` única por organização+gatilho.
2. Na mesma transação, grava evento em `outbox`. O relay publica no RabbitMQ.
3. O worker de execução consome, trava a execução (`SELECT … FOR UPDATE SKIP LOCKED`), calcula os nós prontos (dependências satisfeitas) e cria `execution_step`s.
4. Cada passo tem `idempotency_key = execution_id:node_id:attempt`. Executores externos recebem essa chave; respostas são persistidas antes de o passo ser marcado `COMPLETED` (checkpoint).
5. Falhas aplicam a política de retry do nó (backoff exponencial com jitter); esgotadas, o passo vai a `FAILED` e a mensagem à DLQ.
6. Passos humanos (aprovação) levam a execução a `WAITING`; a retomada é um novo evento.
7. Recuperação: o scheduler varre execuções `RUNNING` com heartbeat expirado e as recoloca na fila. Como o estado está no PostgreSQL, perder o RabbitMQ ou o Redis não perde execuções.

Estados: `CREATED → QUEUED → RUNNING → (WAITING | PAUSED) → COMPLETED | FAILED | CANCELLED | TIMED_OUT`.

## 5. Filas

- **PostgreSQL é a fonte de verdade**; RabbitMQ é mecanismo de entrega (at-least-once). Consumidores são idempotentes.
- Transactional outbox evita "gravou mas não publicou".
- Filas por perfil: `orbit.execution`, `orbit.integration`, `orbit.ai`, cada uma com DLQ (`*.dlq`) e TTL de retry.
- Redis apenas para dados efêmeros: rate limiting, cache, locks de curta duração, pub/sub para SSE. Nunca para estado que precise sobreviver a reinício.

## 6. Persistência

- PostgreSQL 18, SQLAlchemy 2 (async, driver psycopg 3), Alembic.
- IDs UUID v7 (ordenáveis no tempo; bom para índices B-tree), gerados na aplicação.
- Toda tabela de tenant tem `organization_id NOT NULL` e índices compostos começando por ele.
- Timestamps `timestamptz` (`created_at`, `updated_at`).
- JSONB para definições e payloads; colunas relacionais para tudo que é filtrado/agrupado.
- Row-Level Security como segunda barreira [planejado — Fase 2] (ver `SECURITY.md`).

## 7. Segurança

Resumo; detalhes em `SECURITY.md`. Isolamento de tenant por construção, segredos cifrados (envelope encryption), proteção SSRF no executor HTTP, nenhum código arbitrário no processo da API, IA sem permissão implícita para ações externas.

## 8. Frontend

- React 19 + TypeScript + Vite, Tailwind CSS 4, TanStack Query (estado do servidor), Zustand quando houver estado de cliente compartilhado (editor), React Flow (`@xyflow/react`) para o canvas [Fase 3].
- Componentes próprios em `apps/web/src/components/ui`.
- O frontend nunca contém regra de negócio duplicada da validação: exibe os erros retornados pela API.
