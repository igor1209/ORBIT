# ORBIT — Especificação funcional

**Categoria:** Automation & Execution Platform. **Proposta:** Design. Connect. Automate. Execute.

ORBIT transforma processos manuais e fragmentados em operações automatizadas, rastreáveis e reproduzíveis: o usuário desenha uma operação, conecta sistemas, define regras, executa e acompanha cada etapa em um ambiente único. Diferencial: integração profunda entre construção visual, execução confiável, inteligência, governança e extensibilidade — com um núcleo que não depende de IA nem de UI.

Legenda: ✅ implementado · 🟡 parcial · ⬜ planejado (fase)

## 1. Workflow Studio
| Funcionalidade | Estado |
|---|---|
| Definição estruturada independente da UI (`schema_version`) | ✅ |
| Validação estrutural (tipos, handles, ciclos, alcançabilidade, gatilhos) | ✅ |
| Rascunhos, publicação de versões imutáveis, histórico de versões | ✅ |
| Importação/exportação JSON | 🟡 import substitui rascunho; export do rascunho |
| Editor visual (canvas, zoom, drag & drop, conexões, painel de config) | ⬜ F3 |
| Variáveis, expressões, condições, loops, paralelismo, subworkflows | ⬜ F3–F4 |
| Duplicação, arquivamento, diff de versões | ⬜ F3 |

Catálogo atual de tipos (validação estrutural apenas; executores na F4): `trigger.manual`, `trigger.webhook`, `trigger.schedule`, `logic.condition`, `logic.delay`, `logic.merge`, `data.validate`, `data.set_variable`, `data.transform`, `data.http_request`, `data.database_query`. Planejados: Event Trigger, Switch, Loop, Filter, Parallel Branch, JSON Parser, File Operation, Email, nós de IA, nós humanos.

## 2. Execution Engine — ⬜ F4
Execução assíncrona e persistente, dependências, paralelismo, filas, concorrência, retry, timeout, cancelamento, pausa/retomada, checkpoints, recuperação, idempotência. Estados: CREATED, QUEUED, RUNNING, WAITING, PAUSED, COMPLETED, FAILED, CANCELLED, TIMED_OUT. Ver `EXECUTION_ENGINE.md`.

## 3. Integration Hub — ⬜ F5
Conexões, OAuth 2.0, API keys, webhooks, credenciais cifradas, teste de conexão, histórico de chamadas, rate limits, conectores versionados via plugins. Integração sem credencial aparece como "não configurada" — nunca simulada.

## 4. AI Intelligence — ⬜ F6
Geração de workflow por linguagem natural (interpretar → componentes → definição → validar → apontar configuração ausente → mostrar → confirmar antes de publicar), agentes, classificação, extração, decisão, seleção de modelo, custo, fallback. IA nunca executa ação externa por ter sido mencionada.

## 5. Control Center
| Funcionalidade | Estado |
|---|---|
| Overview com estado real de API e banco, contagem de workflows | ✅ |
| Execuções, taxas, falhas, tempos, consumo, alertas, Execution Inspector | ⬜ F4/F7 |

## 6. Developer Platform — ⬜ F5/F8
API pública (OpenAPI já gerado em `/docs`), SDK, CLI, plugins, nós personalizados com contratos de I/O.

## 7. Governance & Security
| Funcionalidade | Estado |
|---|---|
| Organizações e isolamento de tenant | ✅ (sem autenticação) |
| Usuários, equipes, RBAC, auditoria | ⬜ F2 |
| Segredos cifrados, políticas, limites, aprovação humana | ⬜ F5/F7 |

## Primeiro cenário funcional
"Receber um webhook, validar os dados, consultar uma API externa, transformar o resultado, avaliar uma condição e registrar o resultado."

Hoje: o cenário pode ser **definido, validado, salvo e publicado** (coberto por `test_first_scenario_is_valid` e verificado na interface). Disparo, execução, logs e inspeção dependem da Fase 4–5.

## Interface
Navegação lateral mostra apenas módulos existentes (Overview, Workflows). Páginas implementadas: Onboarding, Overview, Workflow Library, Workflow Detail. Login, Editor, Execution Inspector, Integrations, AI, Templates, Analytics, Team e Security chegam com suas fases.
