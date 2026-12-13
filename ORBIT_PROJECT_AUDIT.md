# ORBIT — Auditoria do projeto

**Data:** 2026-12-12 · **Base:** commit `3d7354e` + mudanças da Phase 6 (ainda não commitadas) · **Autor:** auditoria técnica assistida (Claude)

**Escala de estado:**

| Estado | Significado |
|---|---|
| COMPLETE | Entregue e coberto por testes; nada relevante falta para o escopo atual. |
| FUNCTIONAL | Funciona de ponta a ponta e tem testes; há lacunas conhecidas. |
| PARTIAL | Uma parte funciona e outra parte necessária falta. |
| MOCKED | Só existe com dados ou provedores simulados. |
| MISSING | Não existe. |
| BLOCKED | Depende de uma decisão ou de um recurso externo. |

**Evidência:** cada evidência é um arquivo, um teste ou um comando que pode ser reexecutado. Percentuais são **estimativas** e sempre trazem o critério usado.

---

## 1. Estado geral do projeto

ORBIT é um monólito modular, com uma API em FastAPI (async) e um frontend em React + Vite. O Postgres é a única fonte de verdade, inclusive para a fila de passos (`SKIP LOCKED` com lease).

O produto já orquestra workflows versionados com:
- agentes de IA;
- aprovação humana;
- ambientes com promoção;
- auditoria e quotas por plano.

Tudo isso é isolado por organização e coberto por 90 testes de backend contra um Postgres real.

Ainda não é um SaaS que se possa vender por conta própria. Faltam:
- login e cadastro de usuário;
- cobrança;
- envio de e-mail;
- gatilho agendado;
- um catálogo de integrações nomeadas;
- um site público.

Números do código, medidos em 2026-12-12:

| Item | Valor |
|---|---|
| Backend | 7.577 linhas Python em `apps/api/src` |
| Frontend | 6.788 linhas TS/TSX em `apps/web/src` |
| API | 53 operações HTTP no OpenAPI |
| Migrações | 7 (Alembic) |
| ADRs | 8 |

O grafo do Graphify (só AST) tem 1.512 nós, 4.852 arestas, 52 comunidades e **nenhum ciclo de import**.

## 2. Fases concluídas e evidências

| Fase | Entrega | Evidência |
|---|---|---|
| 0–1 Fundação | Monólito, organizações, workflows versionados, health, CI | `docs/DECISIONS/0001`–`0004`, `.github/workflows/ci.yml`, `tests/test_workflows_api.py` |
| 2 Engine | Fila Postgres com lease e heartbeat, retry e backoff, roteamento de erro, cancelamento, deadline, Idempotency-Key, webhook, data store | ADR-0005, `tests/test_execution_e2e.py`, `test_execution_paths.py`, `test_webhook_e2e.py` (commits `281875f`, `ee7d22c`) |
| 3 IA | Cofre AES-GCM, agentes, delegação (profundidade 2), budgets, aprovação humana | ADR-0006, `tests/test_agents_e2e.py` (commit `1b138b6`) |
| 4 Ecossistema | Membros, API keys, papéis, ambientes, deploys com promoção, rollback, auditoria | ADR-0007, `tests/test_access_deployments_e2e.py` (commit `cf588c7`) |
| 5 Produção | Fairness por organização, heartbeat de workers, `/metrics`, Operations Center, rate limit, retenção, wake-on-completion, code splitting | `docs/PRODUCTION_READINESS.md`, `docs/OPERATIONS.md`, `tests/test_reliability_e2e.py` (commit `3d7354e`) |
| 6 Comercial (esta) | Planos e quotas com lock, uso por organização, workflow e agente, alertas, templates, checklist de ativação, diagnóstico por regra | ADR-0008, `tests/test_plans_e2e.py`, migração `20261212_0007_organization_plans.py` |

## 3. Funcionalidades realmente operacionais

| Módulo | Estado | Evidência |
|---|---|---|
| Organizações (multi-tenant, FKs compostas) | FUNCTIONAL | `organizations/`, isolamento testado em `test_reliability_e2e.py` e `test_access_deployments_e2e.py` |
| Workflows: rascunho, publicação imutável, versões, comparação | FUNCTIONAL | `workflows/service.py`, `test_workflows_api.py` |
| Builder visual (React Flow) com validação ao vivo | FUNCTIONAL | `features/builder/`, `convert.test.ts` |
| Engine: fila, retry, roteamento de erro, cancelamento, timeout, recuperação de crash | FUNCTIONAL | `execution/service.py`, `worker.py`; teste de chaos com `kill -9`: 150/150 runs, sem duplicidade (Phase 5) |
| Gatilho manual e webhook (token SHA-256, resposta síncrona opcional) | FUNCTIONAL | `test_webhook_e2e.py` |
| Nós: condition, delay, merge, validate, set_variable, transform, http_request, data.store, ai.agent, human.approval | FUNCTIONAL | `node_configs.py` `NODE_CONFIGS`, testes de unidade e e2e |
| Data store por coleção | FUNCTIONAL | `datastore/`, página Data |
| Cofre de credenciais (AES-256-GCM, chave fora do banco) | FUNCTIONAL | `ai/crypto.py`, `test_agents_e2e.py` |
| Agentes de IA com delegação, budgets e guardrail | FUNCTIONAL\* | `ai/runtime.py`; \*validado com provedor roteirizado nos testes. Nenhuma chamada real à Anthropic foi feita nesta auditoria. |
| Aprovação humana (passo WAITING, decisão por operator+) | FUNCTIONAL | `ApprovalsPage.tsx`, `test_agents_e2e.py` |
| Acesso: API keys, 5 papéis, autorização central no backend | FUNCTIONAL | ADR-0007, `access/auth.py` `PERMISSIONS` |
| Ambientes, variáveis por escopo, deploy com promoção, rollback | FUNCTIONAL | `deployments/`, testes e2e |
| Trilha de auditoria | FUNCTIONAL | `audit_events`, `AuditPage.tsx` |
| Operations Center, `/metrics` (Prometheus), logs JSON com request id | FUNCTIONAL | `ops/`, `test_reliability_e2e.py` |
| Retenção de execuções (CLI, dry run por padrão) | FUNCTIONAL | `execution/retention.py`, teste |
| Planos e quotas (workflows, execuções/mês, membros, agentes, tokens/mês, passos simultâneos) | FUNCTIONAL | `billing/plans.py`, `test_plans_e2e.py`: 12 criações concorrentes contra limite 5, exatamente 5 passam |
| Uso por organização, workflow e agente; alertas a partir de 80% | FUNCTIONAL | `GET /organizations/{org}/usage`; seção "Plan and usage" em Organization |
| Templates iniciais (4, todos publicáveis) | FUNCTIONAL | `workflows/templates.py`, `test_every_template_validates` |
| Checklist de ativação (lido do banco) | FUNCTIONAL | `ActivationChecklist.tsx` na Overview |
| Diagnóstico de falha por regra | FUNCTIONAL | `execution/diagnosis.py`; aparece no Execution Inspector; assert em `test_reliability_e2e.py` |
| Troca de plano por operador, auditada | FUNCTIONAL | `python -m orbit.billing.set_plan`, executado no banco de dev: evento `plan.change` gravado |

## 4. Funcionalidades parcialmente implementadas

| Módulo | Estado | O que falta |
|---|---|---|
| Autenticação | PARTIAL | Só existem API keys. Não há login, sessão, cadastro, SSO/OIDC ou MFA. No navegador, a chave fica em `localStorage`. |
| Onboarding | PARTIAL | Já existem checklist, templates e criação de organização. Faltam cadastro de usuário e convite por e-mail: hoje "membro" é um registro sem entrega. |
| Rate limiting | PARTIAL | O contador é por processo: N réplicas permitem N× o limite (`ops/http.py`, `shortcut:` documentado). |
| Catálogo de nós | PARTIAL | `trigger.schedule` e `data.database_query` aparecem no catálogo, mas não executam. |
| Retenção por plano | PARTIAL | `history_days` existe no plano. A retenção é manual e global. |
| Spend limits | PARTIAL | Já existem quota mensal de tokens por organização e budget por nó. Falta limite por workflow ou por agente. |
| Provedores de IA | PARTIAL | Só Anthropic. |
| Deploy e infraestrutura | PARTIAL | Há docker-compose e imagem não-root com healthcheck. Faltam IaC, Kubernetes e HA documentada. |
| Backup | PARTIAL | O runbook existe (`docs/OPERATIONS.md`). A execução não é automatizada. |
| Documentação de desenvolvedor | PARTIAL | Existem OpenAPI em `/docs`, `docs/API.md` e Node catalog. Faltam SDK, CLI de cliente e exemplos. |

## 5. Funcionalidades ainda ausentes

| Item | Estado |
|---|---|
| Login, cadastro e recuperação de conta | MISSING |
| Cobrança (Stripe ou outro provedor) | BLOCKED (por decisão; ADR-0008 diz como ligar) |
| Envio de e-mail (convites, alertas) e notificações (Slack, e-mail) | MISSING |
| Gatilho agendado (cron) | MISSING. É a maior lacuna funcional para um produto de automação. |
| Conectores nomeados (Slack, Google, CRM…) e OAuth de terceiros | MISSING. Hoje só existe o nó HTTP genérico. |
| Loop, switch, parallel branch, subworkflow | MISSING |
| Assistente contextual de IA no produto | MISSING. O diagnóstico por regra cobre falhas e não conversa. |
| Site público, página de preços, FAQ | MISSING. Não foi criado de propósito: um CTA sem cadastro prometeria algo que não existe. |
| SDK e CLI de cliente | MISSING |
| Marketplace e compartilhamento de templates entre organizações | MISSING |
| Tempo real (SSE/WebSocket) | MISSING. As telas fazem polling de 5 s. |
| Tracing distribuído (OpenTelemetry) | MISSING |
| Exclusão e exportação de dados da organização (LGPD) | MISSING |
| Termos, privacidade, DPA | MISSING (fora do código) |

## 6. Problemas críticos

São críticos para um lançamento comercial. Nenhum quebra o uso em piloto assistido.

1. **Sem identidade de usuário.** Sem login, não há autoatendimento. Uma API key em `localStorage` também é o alvo de qualquer XSS futuro.
2. **Sem gatilho agendado.** Boa parte das automações reais é periódica, e o produto não cobre esse caso.
3. **Sem e-mail.** Convites, alertas de quota e falhas não chegam a ninguém fora da tela.
4. **Integrações mínimas.** Só HTTP genérico. O comprador compara pelo catálogo de conectores.
5. **Rate limit por processo.** Com réplicas, o limite real se multiplica.

## 7. Dívidas técnicas

| Dívida | Onde |
|---|---|
| `load_step_context` lê todas as saídas anteriores a cada passo, um custo O(n²) por run. Já é visível em 30 nós. | `execution/service.py`; PRODUCTION_READINESS #10 |
| Workers ociosos fazem polling a cada 2 s, sem `LISTEN/NOTIFY`. | #11 |
| Quotas contam com `count(*)` a cada criação. É barato hoje; com volume alto, vira um contador mensal. | ADR-0008 |
| A quota de tokens é checada antes da chamada: uma chamada pode ultrapassar o limite. | `ai/runtime.py` `_check_token_quota` |
| O middleware de auditoria grava depois da resposta e não tenta de novo. | #14 |
| Tipos de nó não executáveis aparecem na paleta. | `definition.py` |
| `docs/ROADMAP.md` usa uma numeração de fases diferente da entregue. | docs |
| Não há scan de dependências (`pip-audit`, `npm audit`) no CI. | `ci.yml` |

## 8. Problemas de segurança

| Problema | Severidade | Estado |
|---|---|---|
| A API key do navegador fica em `localStorage`. Um XSS a exfiltraria. Mitigação: React escapa a saída e não há `dangerouslySetInnerHTML`. | Média | Aberto. A solução é sessão com cookie httpOnly. |
| Não há MFA nem política de rotação e expiração padrão de chaves. A expiração é opcional. | Média | Aberto |
| O owner anônimo existe com `ORBIT_AUTH_REQUIRED` desligado. Staging e production recusam subir assim. | Baixa | Controlado |
| `/metrics` não tem autenticação. Expõe só agregados, sem organização, e o nginx não o proxia. | Baixa | Aceito |
| Não há exclusão nem exportação de dados por organização (LGPD). | Média (legal) | Aberto |
| Não há scan automático de CVEs. | Média | Aberto |

Controles verificados: isolamento por tenant (FK composta, 404 entre organizações), autorização central, SSRF bloqueado (testado), SQL com bind, nenhum `eval`, cofre AES-GCM, tokens em SHA-256, headers redigidos em log, budgets e limites de delegação de agente, quotas com lock.

## 9. Gargalos de performance

1. **O(n²) no contexto do passo.** Medido na Phase 5: cerca de 61 passos/s com 3 nós contra cerca de 90/s com 30 nós. A latência por run sobe com o tamanho do grafo.
2. **Polling de claim** quando o worker está ocioso.
3. **`GET /usage`** faz cerca de 14 consultas sequenciais. Basta para uma tela de configurações. Não serve para polling frequente.
4. **A checagem de quota de IA** abre uma sessão por chamada ao modelo: uma consulta a mais por iteração do agente.
5. **Frontend:** bundle inicial de 422 KB (131 KB gzip). O builder (276 KB) é carregado sob demanda.

Medições anteriores, da Phase 5 (não refeitas agora): wake-on-completion reduziu um run de 30 nós de 156 s para 69 s; o teste de chaos completou 150/150 runs.

## 10. Estado das integrações

| Integração | Estado |
|---|---|
| HTTP genérico de saída (retries, SSRF, limites de tamanho) | FUNCTIONAL |
| Webhook de entrada | FUNCTIONAL |
| Anthropic (agentes) | FUNCTIONAL\*, testado com provedor roteirizado; depende da credencial do cliente |
| Prometheus (scrape) | FUNCTIONAL |
| Stripe / pagamento | BLOCKED (desligado por decisão) |
| E-mail / SMTP, Slack, Google, CRMs, bancos externos | MISSING |
| OAuth de terceiros | MISSING |

## 11. Qualidade da arquitetura

- **Monólito modular** com fronteiras claras. O Graphify encontrou 52 comunidades alinhadas aos pacotes (`execution`, `workflows`, `access`, `ai`, `deployments`, `ops`, `billing`) e **zero ciclos de import**.
- **Nós centrais:** `Settings` (48 arestas), `Worker` (41) e `WorkflowDefinition` (34). No frontend: `Button`, `ErrorNotice` e `useRequiredOrganization`. É o esperado: configuração, motor e contrato do workflow.
- **Postgres como única peça de estado,** inclusive para a fila. É simples de operar e de fazer backup, e transacional com o domínio. O limite de escala está documentado (ADR-0005).
- **Contratos fortes:** definição de workflow em JSON versionado, configs de nó em Pydantic e transições de estado por CAS.
- **Decisões registradas:** 8 ADRs. Cada atalho conhecido está marcado com `shortcut:` no código.
- **Ressalva do grafo:** 408 arestas apontam para fora do corpus (imports de bibliotecas). O health check do Graphify as conta como "dangling". Não indicam defeito.

## 12. Estado do produto SaaS

**Posicionamento** (só com o que existe): ORBIT é uma plataforma de automação para equipes técnicas que precisam colocar **agentes de IA em processos com governança**. Ela oferece:
- workflows versionados e imutáveis;
- promoção development → staging → production, com prova em staging antes de produção;
- aprovação humana como nó nativo;
- budgets e limites de delegação para agentes;
- auditoria e quotas por organização;
- implantação self-hosted.

Não é um clone do n8n, do Zapier ou do Make. O diferencial está na governança (deploy, aprovação, auditoria, isolamento) e não no número de conectores, onde o ORBIT hoje perde.

**Cliente ideal provável** (hipótese, não validada com mercado): times de operações e engenharia em empresas médias reguladas (finanças, saúde, serviços) que querem IA em processos com human-in-the-loop e trilha de auditoria.

| Pilar | Estado |
|---|---|
| Planos (Free, Starter, Pro, Business, Enterprise) | FUNCTIONAL. Limites provisórios, **sem preço** (ADR-0008). |
| Quotas no backend, seguras sob concorrência | FUNCTIONAL |
| Rastreamento de uso e alertas | FUNCTIONAL. Mostrado na UI. Não há alerta por e-mail. |
| Custo estimado de IA | PARTIAL. Os tokens são reais (tabela `ai_calls`). O valor em moeda não é calculado porque faltam preços validados. |
| Cobrança | BLOCKED |
| Cadastro e autoatendimento | MISSING |
| Onboarding / ativação | PARTIAL (checklist e templates) |
| PLG (templates, convites, compartilhamento) | PARTIAL. Os templates existem. Convite sem e-mail. Sem compartilhamento. |
| Site público | MISSING |

## 13. Resultado dos testes executados

Todos foram executados em 2026-12-12, nesta auditoria.

| Verificação | Resultado |
|---|---|
| `uv run pytest` (Postgres real) | **90 passed**; antes da Phase 6 eram 88 |
| `uv run ruff check` / `ruff format --check` | limpo |
| `uv run mypy src tests` | limpo (84 arquivos) |
| `alembic upgrade head`, `downgrade 0006`, `upgrade head`, `alembic check` | ok; nenhuma divergência entre modelo e migração |
| `npx vitest run` | **13 passed** |
| `npx tsc -b`, `npx eslint src` | limpo |
| `npx vite build` | ok; inicial 422 KB (131 KB gzip) |
| Navegador (dev local) | Overview com checklist (3 de 6), template gallery em Workflows, "Plan and usage" em Organization; dados reais do banco de dev |
| CLI `orbit.billing.set_plan` | ok; evento `plan.change` auditado |

Não executados nesta auditoria: teste de carga, chaos e chamada real à Anthropic. Os números da Phase 5 estão em `docs/OPERATIONS.md`. `pip-audit` e `npm audit` não estão no CI e não foram rodados.

## 14. Recomendações prioritárias

1. **Identidade.** Login por e-mail com sessão em cookie httpOnly (ou OIDC). A organização é criada no cadastro, no plano Free. Isso remove a API key do `localStorage`.
2. **Gatilho agendado** (`trigger.schedule`). Um agendador no worker usando a própria fila do Postgres, com lock para não disparar duas vezes.
3. **E-mail transacional** para convites, alertas de quota e falhas. O provedor fica configurável e desligado por padrão.
4. **Rate limit compartilhado** (Postgres ou Redis) e **scan de dependências no CI**.
5. **Corrigir o O(n²)** em `load_step_context`: carregar só as saídas referenciadas pelas expressões do nó.

Depois desses cinco: 3 a 5 conectores nomeados sobre o cofre, cobrança em modo teste atrás de flag e exportação/exclusão de organização.

## 15. Próximas fases sugeridas

- **Fase 7 — Identidade e ativação real:** login e sessão, cadastro → organização Free, convites por e-mail, gatilho agendado, rate limit compartilhado, scan de CVE no CI.
- **Fase 8 — Integrações:** framework de conector sobre o cofre (OAuth2 quando preciso), primeiros conectores (Slack, SMTP, Google Sheets), nós loop e switch.
- **Fase 9 — Go-to-market:** cobrança em modo teste e depois produção (ADR nova), preços validados com custo real, site público sem promessas, LGPD (exportar e excluir), termos.

---

## Diagnóstico final

**1. Estágio de maturidade.** MVP técnico avançado, pronto para **piloto assistido** com parceiros de design (self-hosted ou operado pela equipe). Não está pronto para venda em autoatendimento.

**2. Percentual por área.** São estimativas. Critério: fração das capacidades necessárias para um SaaS pago em autoatendimento, nessa área, que existem e têm teste.

| Área | Estimativa |
|---|---|
| Motor de execução | ~85% |
| Workflows e builder | ~75% |
| Operação e observabilidade | ~65% |
| IA e agentes | ~60% |
| Segurança e acesso | ~55% (sem login) |
| Developer experience | ~35% |
| SaaS comercial (cadastro, cobrança, site) | ~25% |
| Integrações | ~15% |
| **Produto como um todo** | **~50%** |

**3. Pronto para uso real.** Pronto para uma organização operada por alguém técnico:
- criar, versionar e publicar workflows;
- dispará-los por API ou webhook;
- usar retries, erros, aprovações e agentes com budget;
- promover staging → production;
- auditar, observar e limitar por plano.

**4. O que bloqueia o lançamento comercial.** Login e cadastro, gatilho agendado, e-mail, conectores, cobrança, site e termos/LGPD.

**5. Cinco problemas principais.**
1. Sem identidade de usuário: API key no navegador.
2. Sem gatilho agendado.
3. Sem e-mail ou notificações.
4. Catálogo de integrações mínimo.
5. Rate limit por processo e contexto O(n²) no motor.

**6. Próxima fase.** Fase 7: identidade e ativação real (seção 15). **Ela não foi iniciada**; aguarda decisão.

**7. Eliminar, simplificar, consolidar.**
- Tirar da paleta os nós não executáveis (`trigger.schedule`, `data.database_query`) até que funcionem.
- Atualizar o `docs/ROADMAP.md` (numeração antiga) ou fundi-lo com a seção 15 deste documento.
- Quando houver login, remover o fluxo de "browser key".
- O bloco "System" da Overview repete a página Operations: reduzir a um indicador.

**8. Contribuição das skills.**
- **Caveman:** respostas curtas no chat, com menos tokens de saída. Docs e commits seguem em prosa completa.
- **Ponytail:** guiou a menor mudança completa:
  - o uso é lido das tabelas existentes, sem contador novo;
  - os templates ficam em código, sem tabela;
  - o diagnóstico é por regra, sem chamada a LLM;
  - não há código de cobrança;
  - não há site com promessas.
- **Graphify:** construiu o grafo por AST (158 arquivos de código, 0 tokens de LLM). Ele confirmou as fronteiras de módulo e a ausência de ciclos de import, e indicou os nós centrais. A extração semântica dos 21 docs foi pulada: exigiria subagentes e custo de tokens. As buscas pontuais foram feitas com `grep`. O grafo está em `graphify-out/`, que foi adicionado ao `.gitignore`.
