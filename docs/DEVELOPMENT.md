# ORBIT — Desenvolvimento

## Requisitos

- Docker + Docker Compose (caminho principal), **ou** PostgreSQL 18 local
- Python 3.14 e [uv](https://docs.astral.sh/uv/)
- Node.js 24 e npm

## Opção A — tudo em Docker

```bash
cp .env.example .env        # ajuste as senhas
docker compose up --build
```

Sobe `postgres`, `redis`, `rabbitmq`, roda `migrate` (Alembic) e então `api` (`:8000`) e `web` (`:8080`). Todas as portas ficam em `127.0.0.1`.

Se o daemon não estiver rodando: `sudo systemctl start docker`.

## Opção B — API e web locais (hot reload)

Só a infraestrutura em Docker:

```bash
docker compose up -d postgres
```

API:

```bash
cd apps/api
uv sync
export ORBIT_DATABASE_URL=postgresql+psycopg://orbit:<senha>@127.0.0.1:5432/orbit
export ORBIT_LOG_JSON=false
uv run alembic upgrade head
uv run uvicorn orbit.main:create_app --factory --reload --port 8000
```

Web (proxy de `/api` e `/health` para `:8000`; outra origem via `ORBIT_API_URL`):

```bash
cd apps/web
npm install
npm run dev        # http://localhost:5173
```

## Comandos de qualidade

API (`apps/api`):

```bash
uv run ruff format .        # formatar
uv run ruff check .         # lint
uv run mypy src tests       # tipos (strict)
uv run pytest               # requer ORBIT_TEST_DATABASE_URL
uv run alembic check        # modelos x migrações
```

Web (`apps/web`):

```bash
npm run format && npm run lint && npm run typecheck && npm test && npm run build
```

## Migrações

```bash
cd apps/api
uv run alembic revision --autogenerate -m "descrição"
# revise o arquivo gerado em migrations/versions/ antes de aplicar
uv run alembic upgrade head
```

## Estrutura do backend

```
apps/api/src/orbit/
  main.py              app factory (create_app)
  core/                config, logging JSON, banco, erros
  health/              /health/live, /health/ready
  organizations/       models · schemas · service · router
  workflows/
    definition.py      contrato puro + validador de grafo (sem I/O)
    models.py          workflows, workflow_versions
    service.py         regras de rascunho/publicação
    router.py          HTTP
```

Padrão por domínio: `models` (ORM) → `service` (regras, transações) → `router` (HTTP fino). Routers não acessam ORM diretamente.
