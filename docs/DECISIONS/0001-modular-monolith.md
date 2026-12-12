# ADR-0001 — Monólito modular com processos por perfil

- Status: aceito
- Data: 2026-12-12

## Contexto
ORBIT tem componentes com perfis operacionais distintos (API síncrona, execução longa, I/O externo, IA cara e lenta), mas uma equipe pequena e um domínio ainda em descoberta.

## Decisão
Um único pacote Python (`orbit`) com módulos por domínio e fronteiras explícitas. O mesmo artefato roda como `api`, `scheduler` e workers distintos. Sem microsserviços.

## Consequências
- Um deploy, um modelo de dados, refactors baratos.
- Escala e isolamento de falha por processo.
- Exige disciplina de fronteiras (revisão + testes); extração futura de um domínio continua possível porque a comunicação entre processos já passa por fila/outbox.
