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
- `config` por tipo ainda não é validado (chega com os executores, Fase 4).
