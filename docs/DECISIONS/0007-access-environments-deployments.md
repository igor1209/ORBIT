# ADR-0007 — API keys, papéis, ambientes e deploys

**Status:** aceito · 2026-12-12

## Contexto
A fase 4 pede equipes, permissões checadas no backend, ambientes (development, staging, production), publicação rastreável, rollback e trilha de auditoria. Ainda não há login de usuário.

## Decisão
- **Identidade = API key de um membro.** `members` (email, nome, papel, status) e `api_keys` (só o SHA-256 do token; prefixo visível; papel; expiração; revogação; último uso). O papel efetivo é o menor entre o da chave e o do membro. Assim, rebaixar o membro reduz na hora todas as chaves dele.
- **Papéis ordenados:** viewer < operator < developer < admin < owner. A autorização é uma dependência global do FastAPI. Ela autentica, isola o tenant (uma chave de outra organização recebe 404) e aplica a tabela `PERMISSIONS` por método e rota. O padrão é viewer para GET e developer para escrita. Ninguém concede papel acima do próprio, e a organização sempre mantém ao menos um owner.
- **Sem chave:** em development, com `ORBIT_AUTH_REQUIRED` desligado, a requisição age como owner anônimo, como antes. Staging e production não sobem com ele desligado. O primeiro owner nasce por `python -m orbit.access.bootstrap`, no servidor.
- **Ambientes são fixos** (development, staging, production) e não viram tabela. `environment_variables` guarda variáveis **não secretas** por escopo (`global` + ambiente). Elas são copiadas para `execution.variables` (`vars.*`) e por isso não podem ser secretas. Segredos continuam em `credentials`.
- **Deploy é linha append-only** em `deployments`, apontando um ambiente para uma versão publicada. O deploy atual é a última linha. Rollback é um novo deploy de versão anterior, e o histórico nunca é apagado. Produção exige papel admin e uma versão que já passou por staging, ou por produção quando é rollback. Execuções em andamento mantêm a versão com que começaram.
- **Execução por ambiente:** `POST .../executions {environment}` roda a versão implantada ali com as variáveis daquele ambiente. Sem `environment`, o comportamento anterior é mantido (última publicada, sem variáveis).
- **Auditoria:** `audit_events` é append-only. Rotas de acesso e de deploy gravam eventos ricos na mesma transação da mudança. As demais escritas bem-sucedidas (POST/PUT/DELETE com status abaixo de 400) são registradas por um middleware: ator, `tag.rota` e o último id do caminho.

## Consequências
- Sem login: pessoas entram por chave. SSO e OAuth ficam para depois e reaproveitam `members`.
- O middleware de auditoria grava depois da resposta. Se essa escrita falhar, isso vai para o log, mas a mudança já foi feita. Em criações, o recurso registrado é o pai (a organização).
- Sem times (grupos de membros), sem rate limit e sem credenciais por ambiente nesta entrega.
