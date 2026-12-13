# ORBIT — Modelo de dados

PostgreSQL 18. Migrações em `apps/api/migrations/versions/` (Alembic). Toda mudança de schema exige migração; o CI roda `alembic check` para detectar divergência entre modelos e migrações.

## Convenções

- **IDs**: UUID v7 gerados na aplicação (`uuid.uuid7()`), ordenáveis no tempo.
- **Timestamps**: `created_at`, `updated_at` (`timestamptz`, default `now()`).
- **Tenant**: toda tabela de tenant tem `organization_id NOT NULL`; índices compostos começam por ele.
- **Consistência de tenant por FK composta**: tabelas filhas referenciam `(parent_id, organization_id)`, impedindo que uma linha aponte para um pai de outra organização mesmo com bug na aplicação.
- **Nomes de constraints** determinísticos (`orbit.core.db.NAMING_CONVENTION`).
- **JSONB** para documentos (definições, payloads); colunas relacionais para o que é filtrado.

## Implementado (migração `0001`)

### `organizations`
| Coluna | Tipo | Notas |
|---|---|---|
| id | uuid PK | |
| name | varchar(200) | |
| slug | varchar(63) | `UNIQUE` |
| plan | varchar(16) | `free` por padrão; CHECK `plan_valid` (free, starter, pro, business, enterprise). Muda só por `python -m orbit.billing.set_plan` (ADR-0008). Na migração 0007, organizações existentes foram para `pro`. |
| created_at, updated_at | timestamptz | |

### `workflows`
| Coluna | Tipo | Notas |
|---|---|---|
| id | uuid PK | |
| organization_id | uuid | FK `organizations` `ON DELETE RESTRICT` |
| name | varchar(200) | |
| description | text | default `''` |
| archived_at | timestamptz null | arquivamento lógico (API ainda não expõe) |

Índices: `(organization_id, created_at)`; `UNIQUE (id, organization_id)` (alvo da FK composta).

### `workflow_versions`
| Coluna | Tipo | Notas |
|---|---|---|
| id | uuid PK | |
| organization_id, workflow_id | uuid | FK composta → `workflows(id, organization_id)` `ON DELETE CASCADE` |
| version | int | `>= 1`, `UNIQUE (workflow_id, version)` |
| state | varchar(16) | `draft` \| `published` (CHECK) |
| definition | jsonb | documento `schema_version` 1 (ADR-0003) |
| published_at | timestamptz null | CHECK: preenchido ⇔ `state = 'published'` |

Índice único parcial `uq_workflow_versions_one_draft (workflow_id) WHERE state = 'draft'`: no máximo um rascunho por workflow.

**Regras de versionamento** (em `orbit.workflows.service`):
- Criar workflow cria o rascunho v1.
- Salvar rascunho atualiza o rascunho aberto ou cria `max(version) + 1`.
- Publicar exige validação estrutural sem erros; o rascunho vira `published` e nunca mais é alterado.
- Salvar e publicar travam a linha do workflow (`SELECT … FOR UPDATE`) para serializar operações concorrentes.

## Implementado (migração `0002`, motor de execução — ADR-0005)

### `workflow_executions`
Uma execução de uma versão publicada. `status` (CHECK nos 9 estados), `trigger_type` (`manual|webhook|schedule`), `trigger_node_id`, `idempotency_key`, `retry_of_id`, `input`, `variables`, `output`, `error` (jsonb), `deadline_at`, `started_at`, `finished_at`.
- FK composta `(workflow_version_id, workflow_id, organization_id)` → `workflow_versions` `RESTRICT` (versão pertence ao workflow e à org; histórico protegido). `workflow_versions` ganhou `UNIQUE (id, workflow_id, organization_id)` como alvo.
- CHECK: `finished_at` preenchido ⇔ status terminal.
- Índices: único parcial `(organization_id, idempotency_key)`; `(organization_id, created_at)`; `(organization_id, workflow_id, created_at)`; parcial `(deadline_at) WHERE status = 'RUNNING'`.

### `execution_steps`
Uma linha por nó por execução, criadas no disparo. `status` (`PENDING|QUEUED|RUNNING|COMPLETED|FAILED|SKIPPED|CANCELLED`), `attempt`, `max_attempts`, `available_at`, `claimed_by`, `claimed_until`, `lease_expirations`, `input`, `output`, `error`, `output_handle`.
- FK `(execution_id, organization_id)` `CASCADE`; `UNIQUE (execution_id, node_id)`.
- CHECK: `RUNNING` ⇔ claim presente; `QUEUED` exige `available_at`.
- Índices parciais: `(available_at) WHERE status='QUEUED'` (fila), `(claimed_until) WHERE status='RUNNING'` (sweeper).

### `execution_events`
Append-only (sem `updated_at`): `type`, `node_id`, `attempt`, `data`. Índice `(execution_id, id)`. Histórico de tentativas vive aqui.

## Implementado (migração `0003`)

- `workflows.webhook_token_hash` (`bytea(32)`, único, nulo = webhook desligado): SHA-256 do token público.
- `data_records`: `organization_id` (FK `RESTRICT`), `collection` (64), `key` (500), `data` jsonb. `UNIQUE (organization_id, collection, key)`; índice `(organization_id, collection, updated_at)`. Escrito pelo nó Data Store via upsert.

## Implementado (migração `0004`, ADR-0006)

- `credentials`: `name` único por organização, `provider` (`anthropic`), `ciphertext` (nonce + AES-256-GCM; AAD = org id + credential id).
- `agents`: configuração do agente; `UNIQUE (organization_id, name)`; FK composta `(credential_id, organization_id)` → `credentials` `RESTRICT`.
- `ai_calls`: ledger append-only por chamada de modelo (tokens, latência, status, ferramentas pedidas, `execution_id`/`node_id`).
- `approvals`: uma por step; FK `(execution_id, organization_id)` `CASCADE`; status `pending|approved|rejected|cancelled`.
- `execution_steps.status` aceita `WAITING`.

## Implementado (migração `0005`, ADR-0007)

- `members`: `UNIQUE (organization_id, email)`, papel e status (`removed` mantém o histórico).
- `api_keys`: `token_hash` SHA-256 único, prefixo, papel, `expires_at`, `last_used_at`, `revoked_at`; FK composta para `members` (mesmo tenant).
- `audit_events`: append-only, índice `(organization_id, created_at)`.
- `environment_variables`: uma linha por `(organization_id, scope)`.
- `deployments`: append-only; FK composta `(workflow_version_id, workflow_id, organization_id)`; índice `(workflow_id, environment, created_at)`.
- `workflow_executions.environment` (nulo = execução sem ambiente).

## Implementado (migração `0006`, Phase 5)

- `workers`: heartbeat por processo (`last_seen_at`, `active_steps`, `rss_bytes`, `cpu_seconds`, `stopped_at`).
- `ix_execution_steps_running_org`: índice parcial `(organization_id) WHERE status = 'RUNNING'`, usado pelo limite por organização no claim.
- Retenção: `python -m orbit.execution.retention` (ver OPERATIONS.md).

## Planejado

| Entidade | Fase | Notas |
|---|---|---|
| User, Team, Role, Permission, Membership | 2 | RBAC por recurso; usuário pode pertencer a várias organizações |
| AuditLog | 2/7 | append-only; sem UPDATE/DELETE via role da aplicação |
| ExecutionLog, particionamento de eventos | 4+ | |
| Outbox | 4+ | criado junto com o relay RabbitMQ (ADR-0005) |
| Schedule | 4 | cron + timezone; `next_run_at` indexado |
| Webhook | 5 | segredo de assinatura cifrado, rate limit |
| Credential, Integration, Connector | 5 | segredos com envelope encryption; conector versionado |
| Approval | 7 | vinculada a `ExecutionStep` em `WAITING` |
| Variable | 3 | escopo organização/workflow; valores secretos referenciam Credential |
| AIProvider, AIModel, AIExecution, UsageRecord | 6 | custo e tokens por chamada |

**WorkflowNode / WorkflowConnection** não serão tabelas: vivem no documento da versão (ADR-0003).

## Row-Level Security

Planejado para a Fase 2 como segunda barreira: a aplicação define `SET LOCAL orbit.organization_id = …` por transação e políticas `USING (organization_id = current_setting('orbit.organization_id')::uuid)` em todas as tabelas de tenant. Migrações e jobs administrativos usam uma role separada com `BYPASSRLS`. A primeira barreira continua sendo o filtro explícito por `organization_id` em todo serviço (testado em `test_tenant_isolation`).
