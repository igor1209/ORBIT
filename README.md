# ORBIT

**Design. Connect. Automate. Execute.**

ORBIT é uma plataforma de automação e execução de processos: workflows desenhados visualmente, executados por um motor próprio, conectados a sistemas externos e com IA como capacidade integrada — não como chatbot.

> **Estado atual: fundação (Fase 1).** Existe uma fatia vertical funcional — organizações, workflows com definição versionada, validação estrutural, rascunho/publicação, health checks e uma interface inicial. **O motor de execução, autenticação, integrações e IA ainda não existem.** Veja [docs/ROADMAP.md](docs/ROADMAP.md).

## O que funciona hoje

- API FastAPI com health checks (`/health/live`, `/health/ready`).
- Organizações (tenant raiz) e workflows isolados por organização.
- Definição de workflow JSON versionada (`schema_version: 1`) com validação de grafo: tipos de nó, handles, ciclos, alcançabilidade, gatilhos.
- Ciclo rascunho → publicação: versões publicadas são imutáveis; editar abre a próxima versão.
- Interface web: onboarding, overview com estado real do sistema, biblioteca de workflows, detalhe com validação, importação/exportação de JSON e publicação.
- PostgreSQL + migrações Alembic, Docker Compose, CI (GitHub Actions).

## Início rápido

```bash
cp .env.example .env
docker compose up --build
```

- Web: http://127.0.0.1:8080
- API: http://127.0.0.1:8000/docs

Desenvolvimento sem Docker e execução de testes: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Estrutura

```
apps/
  api/        Python 3.14 · FastAPI · SQLAlchemy 2 · Alembic   (pacote `orbit`)
  web/        React 19 · TypeScript · Vite · Tailwind 4 · TanStack Query
docs/         Especificação, arquitetura, ADRs
docker-compose.yml
```

## Documentação

| Documento | Conteúdo |
|---|---|
| [PRODUCT_SPEC](docs/PRODUCT_SPEC.md) | Visão funcional e domínios |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | Componentes, processos, fluxos |
| [DATABASE](docs/DATABASE.md) | Modelo de dados atual e planejado |
| [EXECUTION_ENGINE](docs/EXECUTION_ENGINE.md) | Desenho do motor (planejado) |
| [SECURITY](docs/SECURITY.md) | Modelo de ameaças e controles |
| [API](docs/API.md) | Contratos HTTP |
| [ROADMAP](docs/ROADMAP.md) | Fases |
| [DECISIONS](docs/DECISIONS/) | ADRs |
| [DEVELOPMENT](docs/DEVELOPMENT.md) | Ambiente local |
| [TESTING](docs/TESTING.md) | Estratégia de testes |

## Aviso de segurança

A API **não tem autenticação** nesta fase. O Compose publica portas apenas em `127.0.0.1` e a aplicação se recusa a iniciar com `ORBIT_ENVIRONMENT=staging|production`. Não exponha esta versão em rede.
