# ADR-0004 — Stack Python assíncrona (FastAPI, SQLAlchemy 2 async, psycopg 3, Python 3.14)

- Status: aceito
- Data: 2026-12-12

## Decisão
- Python 3.14: `uuid.uuid7()` nativo (IDs ordenáveis sem dependência extra) e é a versão estável do ambiente.
- psycopg 3 como único driver: suporta sync (Alembic) e async (aplicação) com a mesma URL `postgresql+psycopg://`.
- SQLAlchemy 2 async + FastAPI: workers e API compartilham a mesma camada de dados; I/O externo concorrente sem threads.
- uv para gerenciar ambiente e lockfile (rápido, reprodutível).
- ruff (lint+format) e mypy strict.
