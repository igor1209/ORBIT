# ORBIT — Estratégia de testes

## Pirâmide

| Camada | Ferramenta | Escopo | Estado |
|---|---|---|---|
| Unidade (puro) | pytest | `workflows.definition`: grafo, ciclos, handles, formato | ✅ 11 testes |
| Integração API + banco real | pytest + httpx (ASGI) + PostgreSQL | rotas, serviços, constraints, isolamento de tenant, migrações | ✅ 9 testes |
| Unidade frontend | Vitest + jsdom | cliente da API, formatação | ✅ 4 testes |
| E2E | Playwright | onboarding → workflow → publicação no navegador | planejado (Fase 3) |
| Motor | pytest | máquina de estados, recuperação após kill, idempotência, concorrência | planejado (Fase 4) |

## Banco nos testes

- Testes de integração usam **PostgreSQL real**, nunca SQLite: constraints, índices parciais, JSONB e locks são parte do comportamento.
- `ORBIT_TEST_DATABASE_URL` é obrigatório; sem ele os testes falham (não são pulados).
- No início da sessão o schema `public` do banco de teste é **apagado e recriado via `alembic upgrade head`** — isso também prova que as migrações aplicam em banco vazio. Use um banco descartável.
- Cada teste começa com `TRUNCATE` das tabelas.

```bash
cd apps/api
export ORBIT_TEST_DATABASE_URL=postgresql+psycopg://orbit:<senha>@127.0.0.1:5432/orbit_test
uv run pytest
```

## Regras

- Todo endpoint de tenant tem teste de acesso a partir de outra organização (espera 404).
- Todo caminho de erro relevante tem teste (validação, conflito, dependência indisponível — ex.: `/health/ready` → 503).
- Sem mocks do banco. Serviços externos (Fase 5) serão testados contra um servidor HTTP de teste controlado.
- CI (`.github/workflows/ci.yml`) roda format, lint, tipos, testes, `alembic check`, build do frontend e build das imagens.
