# ORBIT — Segurança e modelo de ameaças

## Estado atual (honesto)

| Controle | Estado |
|---|---|
| Autenticação | **Não existe.** API recusa iniciar em `staging`/`production`; Compose publica só em `127.0.0.1` |
| Isolamento de tenant | Implementado na aplicação (todo acesso filtra `organization_id`) e no banco (FK composta `workflow_versions → workflows(id, organization_id)`). Testado |
| RLS | Planejado (Fase 2) |
| Segredos | Nenhum segredo no código; `.env` ignorado pelo git; `.env.example` só com valores locais |
| Validação de entrada | Pydantic com `extra="forbid"`, limites de tamanho (nós, arestas, strings), padrões de ID |
| Contêineres | API roda como usuário não-root; Nginx com headers `nosniff`, `DENY`, sem `server_tokens` |
| CI | `permissions: contents: read` |
| SSRF | Implementado em `orbit/core/http.py`: resolve DNS e bloqueia qualquer IP não global (privado, loopback, link-local, metadata, ranges IPv6 de transição), conecta no IP resolvido (anti DNS rebinding) mantendo SNI/TLS, revalida cada redirect, limita request a 256 KiB e resposta a 1 MiB. `ORBIT_HTTP_ALLOW_PRIVATE` só para testes; recusado em staging/production |
| Webhooks | Token de 256 bits (`secrets.token_urlsafe(32)`), guardado só como SHA-256, exibido uma vez; troca invalida o anterior; 404 uniforme; corpo ≤ 256 KiB lido em stream; resposta síncrona expõe só `code`/`message` do erro. **Falta rate limit** (Redis) e assinatura HMAC |
| Expressões | Linguagem própria sem `eval`: referências percorrem apenas dict/list, sem acesso a atributos Python; sem regex |
| Autenticação e autorização | API keys com hash SHA-256, expiração e revogação; papel efetivo = menor entre o da chave e o do membro; checagem central no backend para toda rota; isolamento de tenant com 404; staging e production não sobem sem `ORBIT_AUTH_REQUIRED` |
| Rate limit | Janela de 1 min por chave ou IP e por token de webhook, com `429` e `Retry-After`. Contadores por processo (ver PRODUCTION_READINESS #5) |
| Auditoria | `audit_events` append-only para toda escrita; acessos e deploys gravam na mesma transação |
| Credenciais | Cofre AES-256-GCM com chave `ORBIT_SECRET_KEY` fora do banco; AAD amarra a cifra à organização e à credencial; segredo só sai decifrado no worker, na chamada ao provedor; API devolve só metadados |
| Agentes | Ferramentas só se listadas no agente (checado no código, não no prompt); delegação só para agentes listados, mesma organização, profundidade ≤ 2; orçamento de chamadas de modelo e ferramenta por nó; limite de iterações; resultados de ferramentas entram como dados, com instrução de sistema para não segui-los |
| Aprovação humana | Step em `WAITING` só sai por decisão na API (`approval_closed` se já decidida); agente não tem ferramenta de decisão; decidir exige o papel operator |
| Segredos em workflows | **Ainda em texto puro** dentro da definição (ex.: header `Authorization` no nó HTTP) até o cofre de credenciais (Fase 5). Headers sensíveis são redigidos nos eventos e erros persistidos |

## Ativos

Credenciais de integrações, dados trafegando em execuções, definições de workflow (propriedade intelectual do cliente), logs de execução, chaves de provedores de IA.

## Ameaças e controles planejados

| Ameaça | Controle | Fase |
|---|---|---|
| Acesso entre tenants | Filtro obrigatório por `organization_id` + FK compostas + RLS (`SET LOCAL orbit.organization_id`) + testes de isolamento por endpoint | 1 ✅ / 2 |
| Credenciais expostas | Envelope encryption (DEK por credencial, KEK fora do banco — KMS ou chave de ambiente), nunca retornadas pela API, mascaradas em logs, decifradas só no worker que as usa | 5 |
| SSRF (HTTP Request, webhooks de saída) ✅ | Resolver DNS antes de conectar e bloquear faixas privadas/link-local/metadata (`169.254.169.254`), revalidar a cada redirect, allowlist opcional por organização, timeouts e limite de tamanho de resposta | 5 |
| Injeção de comandos / código arbitrário | Nenhum `eval`/shell em executores; expressões com linguagem própria restrita (sem acesso a builtins); nó Code só em sandbox isolado | 3 / futuro |
| Abuso de webhooks | URL com token aleatório ✅, assinatura HMAC opcional, rate limit por webhook (Redis), limite de payload, respostas uniformes | 5 |
| Replay / duplicidade | `idempotency_key` única por execução; janela de timestamp em webhooks assinados | 4 / 5 |
| Prompt injection | Saída de LLM tratada como dado não confiável; ferramentas disponíveis a agentes são declaradas no workflow; ações externas sensíveis exigem aprovação humana; IA nunca publica workflow sem confirmação | 6 |
| Escalada de privilégio | RBAC por recurso, negação por padrão, verificação no serviço (não só na rota) | 2 |
| Repúdio | AuditLog append-only para mudanças de configuração, publicação, credenciais, aprovações | 2 / 7 |
| DoS | Limites de tamanho de definição (implementado), rate limit por organização, cotas de execução | 1 ✅ / 7 |

## Regras para contribuições

- Toda query de dados de tenant recebe `organization_id` explicitamente.
- Todo novo endpoint de tenant ganha um teste de acesso cruzado.
- Nenhuma chamada de rede de saída fora do cliente HTTP central (que aplicará a proteção SSRF).
- Segredos só via variáveis de ambiente ou armazenamento cifrado.
