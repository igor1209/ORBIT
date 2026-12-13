# ORBIT — API HTTP

Base: `http://127.0.0.1:8000`. OpenAPI interativo em `/docs`, schema em `/openapi.json` (gerado do código; é a referência exata).

> **Sem autenticação nesta fase.** O escopo de tenant vem do caminho (`/organizations/{org_id}/…`). A Fase 2 substitui isso por identidade do usuário + membership.

## Erros

Erros de domínio:

```json
{"error": {"code": "workflow_not_found", "message": "Workflow not found", "details": null}}
```

Erros de formato do corpo seguem o padrão FastAPI (`422`, `{"detail": [...]}`).

| Código | Status | Quando |
|---|---|---|
| `organization_not_found` | 404 | org inexistente |
| `organization_slug_taken` | 409 | slug duplicado |
| `workflow_not_found` | 404 | inexistente **ou de outra organização** |
| `workflow_version_not_found` | 404 | |
| `no_draft` | 422 | publicar sem rascunho aberto |
| `definition_invalid` | 422 | publicar rascunho com erros; `details` = lista de issues |

## Health

| Método | Caminho | Resposta |
|---|---|---|
| GET | `/health/live` | `200 {"status":"ok","version":…}` — processo ativo, não toca dependências |
| GET | `/health/ready` | `200` ou `503` com `components.database.status` |

## Organizações

| Método | Caminho | Corpo | Resposta |
|---|---|---|---|
| POST | `/api/v1/organizations` | `{name, slug}` (slug `^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$`) | `201 Organization` |
| GET | `/api/v1/organizations/{org_id}` | | `200 Organization` |

## Workflows

Prefixo: `/api/v1/organizations/{org_id}/workflows`

| Método | Caminho | Corpo | Resposta |
|---|---|---|---|
| POST | `` | `{name, description?, definition?}` | `201 WorkflowDetail` (rascunho v1) |
| GET | `` | | `200 WorkflowSummary[]` |
| GET | `/{id}` | | `200 WorkflowDetail` (inclui `draft` e `draft_issues`) |
| PUT | `/{id}/draft` | `WorkflowDefinition` | `200 WorkflowDetail` |
| POST | `/{id}/publish` | | `200 VersionDetail` |
| GET | `/{id}/versions/{n}` | | `200 VersionDetail` |

## Catálogo e validação

| Método | Caminho | Notas |
|---|---|---|
| GET | `/api/v1/node-types` | tipos aceitos pelo validador, com categoria e handles de saída |
| POST | `/api/v1/workflow-definitions/validate` | valida sem persistir: `{valid, issues[]}` |

## WorkflowDefinition (schema_version 1)

```json
{
  "schema_version": 1,
  "nodes": [{"id": "hook", "type": "trigger.webhook", "name": "Receive", "config": {}, "position": {"x": 0, "y": 0}}],
  "edges": [{"id": "e1", "source": "hook", "target": "check", "source_handle": "out"}]
}
```

- `id`: `^[A-Za-z0-9_-]{1,64}$`; máximo 500 nós e 2000 arestas; campos extras são rejeitados.
- Issues de validação: `duplicate_node_id`, `unknown_node_type`, `duplicate_edge_id`, `edge_unknown_node`, `self_loop`, `duplicate_edge`, `unknown_output_handle`, `trigger_has_input`, `multiple_inputs`, `no_trigger`, `cycle`, `unreachable_node`.
- `config` é validado por tipo (schemas em `orbit/workflows/node_configs.py`, expostos em `/node-types` como `config_schema`); erro `invalid_config` com `path`.

## Execuções

Prefixo: `/api/v1/organizations/{org_id}`

| Método | Caminho | Notas |
|---|---|---|
| POST | `/workflows/{id}/executions` | corpo `{input, version?, trigger_node_id?}`, header opcional `Idempotency-Key`. `201 ExecutionDetail`; `200` com a mesma execução em replay. Erros 422: `no_published_version`, `no_manual_trigger`, `workflow_not_executable` |
| GET | `/executions?workflow_id&status&limit&cursor` | `{items: ExecutionSummary[], next_cursor}`; `limit` 1–200 (50) |
| GET | `/executions/{id}` | `ExecutionDetail` com `steps[]` em ordem topológica, `nodes[]`, `edges[]` |
| GET | `/executions/{id}/events?after=` | `[{id, node_id, attempt, type, data, created_at}]` |
| POST | `/executions/{id}/cancel` | `200 ExecutionDetail` ou `409 execution_not_cancellable` |
| POST | `/executions/{id}/retry` | nova execução (mesma versão e input, `retry_of_id`): `201` ou `409 execution_not_retryable` |

- `ExecutionSummary`: `id, workflow_id, workflow_name, workflow_version, status, trigger_type, retry_of_id, created_at, started_at, finished_at, duration_ms, error`.
- `ExecutionDetail`: + `trigger_node_id, input, variables, output, deadline_at, steps, nodes, edges`.
- Step: `node_id, node_name, node_type, status, attempt, max_attempts, input, output, error, output_handle, started_at, finished_at, duration_ms`.

## Webhooks

| Método | Caminho | Notas |
|---|---|---|
| POST | `/api/v1/organizations/{org}/workflows/{id}/webhook` | emite (ou troca) o token: `201 {token, path}`. O token aparece só nesta resposta; o banco guarda o SHA-256 |
| DELETE | `/api/v1/organizations/{org}/workflows/{id}/webhook` | desativa (`204`) |
| POST | `/hooks/{token}` | público. Corpo: objeto JSON ≤ 256 KiB (vira `input`); `Idempotency-Key` opcional. Token desconhecido/trocado/workflow arquivado → `404` igual. Inicia o Webhook Trigger da última versão publicada |

Resposta conforme `config.respond` do Webhook Trigger:
- `immediately` (padrão): `202 {execution_id, status}`.
- `when_finished`: espera até `timeout_s` (1–30, padrão 10). `COMPLETED` → `200` com o `output` da execução; falha/timeout/cancelamento → `500 {execution_id, status, error: {code, message}}` (sem `details`); ainda rodando → `202`.

## Data Store

- Nó `data.store`: `operation` `upsert` (padrão) ou `get`, `collection` (identificador), `key` (template, 1–500 chars), `data` (template; obrigatório no upsert, ≤ 64 KiB). Registro único por `(organização, collection, key)`; upsert é idempotente. `get` sem registro → erro `record_not_found` (roteável pela saída `error`).
- `GET /api/v1/organizations/{org}/collections` → `[{name, records, updated_at}]`.
- `GET /api/v1/organizations/{org}/collections/{collection}/records?limit=` (1–200, 50) → `[{key, data, created_at, updated_at}]`.

## Linguagem de expressões (sem `eval`)

- Referência: `{"$ref": "nodes.fetch.output.body.items[0].id"}`. Raízes: `input`, `nodes`, `execution`, `vars`.
- Template de string: `"Olá {{ input.name }}"`.
- Condição: `{all: [...]}`, `{any: [...]}`, `{not: ...}` ou `{left, op, right?}` com `op` em `eq ne gt gte lt lte contains in exists is_empty starts_with ends_with`. Profundidade ≤ 5; comparar tipos diferentes é erro.

## Nós executáveis

`trigger.manual`, `logic.condition`, `logic.delay`, `logic.merge`, `data.validate`, `data.set_variable`, `data.transform`, `data.http_request` (com `retry`, proteção SSRF, `Idempotency-Key` por tentativa em métodos ≠ GET), `trigger.webhook`, `data.store`. Ainda não executam: `trigger.schedule`, `data.database_query`.

## IA: credenciais, agentes, aprovações (ADR-0006)

Prefixo `/api/v1/organizations/{org}` salvo indicação.

| Método | Caminho | Notas |
|---|---|---|
| GET | `/api/v1/ai/models` | catálogo: `provider, id, label, tools, max_output_tokens, input_price, output_price` (USD/1M, preço de tabela) |
| GET | `/api/v1/ai/tools` | ferramentas registradas (`name, description, input_schema`) |
| POST | `/credentials` | `{name, provider: "anthropic", secret}` → `201 {id, name, provider, created_at}`. O segredo nunca volta. `503 vault_unavailable` sem `ORBIT_SECRET_KEY` |
| GET / DELETE | `/credentials`, `/credentials/{id}` | `409 credential_in_use` se um agente usa |
| POST / GET | `/agents` | `{name, description, instructions, provider, model, credential_id, tools[], delegates[], max_iterations, max_tool_calls, max_output_tokens, status}`; resposta inclui `ready` e `problems`. Ferramenta, delegado ou credencial de outra organização → `422` |
| GET / PUT | `/agents/{id}` | PUT substitui a configuração (o nome é fixo) |
| POST | `/agents/{id}/test` | playground: `{task}` → `{answer, trace}`; chama o modelo de verdade e conta no uso |
| GET | `/ai/usage?days=30` | por agente e modelo: `calls, errors, input_tokens, output_tokens, avg_latency_ms, estimated_cost_usd` (estimativa; `null` se modelo desconhecido) |
| GET | `/approvals?status=pending\|approved\|rejected\|cancelled` | |
| POST | `/approvals/{id}/decision` | `{approve, comment?}`. Retoma a execução pela saída `approved`/`rejected`. Já decidida, cancelada ou execução encerrada → `409 approval_closed` |

**Nó `ai.agent`**: `{agent (nome), task (template), timeout_s ≤ 600, max_model_calls, max_tool_calls}`. Saída `{agent, answer, trace}`; erros (`agent_iteration_limit`, `ai_budget_exhausted`, `missing_credential`, `model_refusal`, `provider_*`) vão para a saída `error` se ligada.

**Nó `human.approval`**: `{title (template), details (template)}`. Saídas `approved` e `rejected`; a saída do step é `{decision, comment, title}`.

**Ferramentas de agente**: `http_get` (com a proteção SSRF), `record_get`, `record_put` (Data Store da organização) e `delegate_to_agent`, que só aparece quando o agente tem delegados. Uma ferramenta não autorizada volta ao modelo como `tool_result` de erro e não é executada.

## Acesso, ambientes e deploys (ADR-0007)

**Autenticação:** `Authorization: Bearer orbit_…`. `401 unauthenticated` para chave ausente (com `ORBIT_AUTH_REQUIRED`), inválida, expirada ou revogada. `403 forbidden` para papel insuficiente. Uma chave usada em outra organização recebe `404`. Sem `ORBIT_AUTH_REQUIRED`, uma requisição sem chave age como owner anônimo (só em development).

| Método | Caminho (`/api/v1/organizations/{org}`) | Papel | Notas |
|---|---|---|---|
| GET / POST | `/members` | admin | `{email, name, role}`. Não se concede papel acima do próprio |
| PUT | `/members/{id}` | admin | `{role, status: active\|removed}`. `409 last_owner` |
| GET / POST | `/api-keys` | admin | POST `{name, member_id, role, expires_in_days}` devolve `token` uma única vez |
| DELETE | `/api-keys/{id}` | admin | revoga; a linha é mantida |
| GET | `/audit?resource_id&before&limit` | admin | mais novos primeiro; paginação por `before=<created_at>` |
| GET | `/environments/variables` | viewer | `{global, development, staging, production}` |
| PUT | `/environments/{scope}/variables` | admin | objeto JSON; substitui o escopo inteiro |
| GET / POST | `/workflows/{id}/deployments` | viewer / developer | POST `{environment, version, note}`. Produção: admin e `422 promotion_required` se a versão não passou por staging |
| GET | `/workflows/{id}/compare?base=&target=` | viewer | `nodes_added/removed/changed`, `edges_added/removed` |
| POST | `/workflows/{id}/executions` | operator | novo campo `environment`: roda a versão implantada (`422 not_deployed`) com `vars` = global + ambiente |

Papéis padrão: GET exige viewer; escrita exige developer; executar, cancelar, reexecutar e decidir aprovação exigem operator; credenciais, membros, chaves, variáveis, auditoria e deploy em produção exigem admin.

## Operações (Phase 5)

| Método | Caminho | Papel | Notas |
|---|---|---|---|
| GET | `/api/v1/organizations/{org}/operations?hours=24` | admin | execuções por status (média e p95), fila da organização, latência e retries por tipo de nó, erros, falhas recentes, IA, aprovações pendentes e mudanças de acesso; mais o estado da plataforma (workers, fila global, conexões do banco) |
| GET | `/metrics` | — | Prometheus, apenas agregados sem organização; não passa pelo nginx |

Todas as respostas trazem `X-Request-ID`: o valor recebido, ou um gerado na hora. Quando o limite é excedido, a resposta é `429 rate_limited` com `Retry-After`.

## Planos, uso, templates e diagnóstico (Phase 6, ADR-0008)

| Método | Caminho | Papel | Notas |
|---|---|---|---|
| GET | `/api/v1/plans` | viewer | limites provisórios de cada plano; sem preço (cobrança não conectada) |
| GET | `/api/v1/organizations/{org}/usage` | viewer | plano, uso do mês por métrica (`used`, `limit`, `ratio`), `alerts` (≥ 80%), uso por workflow e por agente, `activation` (checklist lido do banco) |
| GET | `/api/v1/templates` | viewer | templates iniciais, só com nós executáveis, e o que cada um precisa |
| POST | `/api/v1/organizations/{org}/workflows/from-template/{id}` | developer | cria um rascunho independente (conta na quota de workflows) |

Uma quota excedida responde `402 quota_exceeded` com `details: {metric, limit, used, plan}`. Métricas: `workflows`, `executions_per_month`, `members`, `agents` e `ai_tokens_per_month`. Um nó de IA acima da quota falha com `ai_quota_exceeded`.

`GET …/executions/{id}` traz `diagnosis: {cause, action} | null`. O texto vem de uma tabela de regras por código de erro (`execution/diagnosis.py`): nenhum modelo é chamado e um código desconhecido não recebe diagnóstico.
