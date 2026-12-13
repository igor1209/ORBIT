# ADR-0006 — Agentes rodam como nós do motor de workflows

**Status:** aceito · 2026-12-12

## Contexto
A fase 3 pede agentes, delegação entre agentes e aprovação humana com pausa real, sem criar um segundo runtime.

## Decisão
- Um agente é configuração persistida (`agents`): instruções, modelo, credencial, ferramentas autorizadas, agentes para os quais pode delegar e limites.
- Ele executa dentro do nó `ai.agent`, no worker existente: mesma fila, lease, deadline, cancelamento, eventos e histórico das execuções.
- Delegação é a ferramenta `delegate_to_agent`, executada no mesmo loop com um orçamento compartilhado: chamadas de modelo e de ferramenta por nó, iterações por agente e profundidade máxima 2.
- Aprovação humana é o nó `human.approval`. O step passa para `WAITING` (sem claim, sem lease) e uma linha em `approvals` é aberta. A decisão, via API e só por ela, completa o step pela saída `approved` ou `rejected` e chama `advance()`.
- Provedores ficam atrás de `Provider.complete`. Anthropic usa o SDK oficial; o formato interno das mensagens é o de blocos de conteúdo da Anthropic.
- Segredos ficam em `credentials`, cifrados com AES-256-GCM e chave em `ORBIT_SECRET_KEY`. O dado associado amarra cada cifra à organização e ao id da credencial. O segredo é decifrado só no worker, na hora da chamada.
- Toda chamada de modelo grava uma linha em `ai_calls` com tokens informados pelo provedor, latência, ferramentas pedidas e erro. O custo é uma estimativa por preço de tabela, rotulada como tal.

## Consequências
- Execuções com aprovação ficam `RUNNING` enquanto esperam e continuam sujeitas ao deadline da execução (padrão 1 h). Quando ele vence, a aprovação vira `cancelled`.
- Retentativa de um step de agente repete as chamadas de modelo. O padrão é uma tentativa só.
- Ainda não existem memória, conhecimento (RAG), versões de agente nem provedores além da Anthropic.
