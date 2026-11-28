# Fábrica Autônoma de Sites — memória do projeto

Este arquivo é a fonte de verdade para o Claude Code. Leia-o inteiro antes de qualquer tarefa.
Se algo pedido numa sessão contradisser este arquivo, PARE e pergunte antes de seguir.
Contexto completo: `docs/Fabrica_Autonoma_de_Sites_Plano.pdf` e `docs/Fluxo_Operacional_Fabrica_de_Sites.pdf`.
Andamento: `docs/PROGRESSO.md`. Dúvidas abertas: `docs/DECISOES_PENDENTES.md`.

## Objetivo
Levar um pequeno negócio de "sem site" a "site no ar" com venda, produção e entrega
automatizadas, em 13 etapas e 6 fases (captação, venda, fechamento, produção, prévia e
feedback, deploy e pós-venda), com aprovação humana por clique em dois portões no início.

## Princípios de arquitetura (não negociáveis)
1. **Estado único no banco.** Há três máquinas de estado, cada uma na sua tabela (ver "Máquinas de estado").
   Cada ferramenta lê o status, faz UMA coisa e grava o próximo status. Nenhuma ferramenta
   ou agente chama outro diretamente.
2. **Toda mudança de status é um evento** em `eventos` (entidade, id, quem, quando, de, para, motivo).
3. **Transições inválidas são bloqueadas no banco** (função `transicionar()` + trigger), não só no código.
4. **Acíclico dentro de cada etapa.** Sem laços internos escondidos — inclusive no QA.
   **Única exceção explícita (decidida em 2026-11-28):** na etapa de montagem (`montando`), se o JSON de
   conteúdo gerado pelo LLM falhar na validação do schema, o worker faz uma nova tentativa técnica dentro
   da mesma etapa, sem mudar de status. Cada tentativa fica registrada no histórico (`eventos`, com
   de = para = `montando` e o motivo da falha). Após 3 falhas → `precisa_humano`. Isso não é um ciclo entre etapas.
5. **Só três ciclos entre etapas, cada um com contador e limite gravados no banco:**
   - negociação: `propostas.degraus_usados` ≤ 2
   - testes: `projetos.tentativas_teste` ≤ 3 (depois → `precisa_humano`)
   - revisões: `projetos.rodadas_revisao` ≤ 2 incluídas (a 3ª é adicional pago de R$ 150)
   O limite é verificado pela função de transição no banco.
6. **n8n** = borda comercial (webhooks, mensagens, agendamentos). Não guarda estado próprio.
   **Worker Python** = fábrica (monta, testa, publica). Pega trabalho da fila com
   `SELECT ... FOR UPDATE SKIP LOCKED` e um *lease* (`lease_ate`); lease vencido devolve o item à fila.
   Avisa o n8n por webhook assinado ao terminar.
   **LangGraph não é usado na Fase 1.** O ciclo de QA é feito por transições no banco (princípio 5).
   Só reavaliar LangGraph se surgir um fluxo que não caiba nesse modelo (registrar em DECISOES_PENDENTES).
7. **LLM nunca escreve um valor que chegue ao gateway.** Preço só vem do Pricing Engine (código).
   Saídas de agentes são JSON validado por schema; texto livre do LLM nunca vira comando.
8. **Pagamento só é confirmado pelo webhook do Asaas**, nunca pela mensagem do cliente.
9. `docs/commercial_policy.md` é a fonte única da política comercial; agentes só leem.
   Valores numéricos vivem em `pricing_engine/config.yaml`; a política referencia o arquivo.

## Stack
| Camada | Ferramenta |
|---|---|
| Orquestração comercial | n8n self-hosted (VPS, Docker) |
| Fábrica | Worker Python (fila no Postgres) |
| Estado, auth, storage | Supabase, região São Paulo: local via CLI (cada dev) + projeto `dev` na nuvem (compartilhado pela dupla) + projeto `prod` separado |
| Agentes de conversa | serviço Python interno (FastAPI, com token, rede interna do Docker), chamado pelo n8n; não usar nós de IA do n8n |
| WhatsApp | Cloud API oficial (NUNCA bibliotecas não oficiais / WhatsApp Web) |
| LLM de vendas/suporte | provedor com DPA e cláusulas-padrão ANPD (definido em `.env`, intercambiável) |
| LLM de código/textos genéricos | pode ser DeepSeek — NUNCA com dado pessoal no prompt |
| Templates Nível 1 | Astro + Tailwind, conteúdo via JSON validado por schema |
| Plataforma Níveis 2 e 3 | Next.js + Supabase, multi-tenant isolado por RLS |
| Hospedagem | Cloudflare (Pages até ~100 sites por conta; acima disso Workers Static Assets — o deploy é uma interface `DeployTarget` trocável). Não usar Vercel Hobby (proíbe uso comercial) |
| Pagamentos | Asaas (cobrança do serviço, NFS-e, mensalidade); checkout dos clientes N3: Mercado Pago ou Stripe (a definir) |
| QA | Playwright + Lighthouse + capturas de tela |
| Observabilidade | Langfuse, com dados pessoais mascarados: nuvem gratuita em dev; auto-hospedado na VPS em prod. Alertas internos (ver "Operação") |
| Painel interno | Next.js simples + Supabase Auth com MFA |
| Ferramentas de dev | Python com `uv` + `pytest`; Node com `pnpm`; CI no GitHub Actions |

Modelos, provedores e limites de custo devem ser trocáveis por configuração, nunca hardcoded.

## Estrutura do repositório
```
/supabase          migrations, seed, RLS, função transicionar(), retenção (pg_cron), testes SQL
/pricing_engine    Python puro + config.yaml + testes (pytest) + API FastAPI
/worker            fila com lease, montagem, QA, deploy (DeployTarget)
/agents            prompts e schemas de cada agente + camada de mascaramento
/n8n               workflows exportados em JSON + docker-compose
/templates         templates Astro + schema do JSON de conteúdo
/site              site próprio (base: assets/site-4-templates.html)
/mapeador          prospecção (base: assets/mapeador_prospects.py)
/platform          Next.js multi-tenant (Fase 2)
/painel            painel interno de aprovação (com login)
/tests/sales_sim   conversas simuladas (inclusive forçar desconto e prompt injection)
/tests/e2e         ponta a ponta em sandbox
/docs              commercial_policy.md, PROGRESSO.md, DECISOES_PENDENTES.md, RUNBOOK.md
/docs/lgpd         registro de operações, teste de balanceamento, RIPD, plano de incidentes, modelo de DPA
/assets            arquivos de partida já prontos (não editar; copiar para a pasta de destino)
```

## Máquinas de estado
Três entidades, três tabelas. Os nomes de status abaixo são os únicos válidos.

### 1. `prospects` (prospecção ativa, mapeador)
`novo` → `qualificado` | `descartado`
`qualificado` → `demo_pronta` → `contatado` → `respondeu` (cria um lead) | `sem_resposta`
Qualquer status → `optout` (terminal; dados apagados, só `place_id` fica na supressão).

### 2. `leads` (conversa e negociação)
`em_conversa` → `escopo_confirmado` → `proposta_em_aprovacao` (portão 1) → `proposta_enviada` → `aceita` | `perdida`
`em_conversa` / `escopo_confirmado` → `escalado_humano` (regra 4 do Pricing Engine ou pedido do cliente)
Qualquer status → `optout`.
`aceita` cria uma linha em `projetos`.

### 3. `projetos` (do aceite ao pós-venda)
| Status | Quem grava | Próximo |
|---|---|---|
| `aguardando_pagamento` | n8n (ao criar o projeto) | `pago` |
| `pago` | n8n, só após webhook do Asaas (N1: 100%; N2/N3: sinal de 50%) | `coletando_conteudo` |
| `coletando_conteudo` | Content Agent (via n8n) | `pronto_para_montar` |
| `pronto_para_montar` | Content Agent / Revision Agent | `montando` |
| `montando` | Worker (lease) | `montado`, ou `precisa_humano` após 3 falhas de validação do JSON (exceção do princípio 4) |
| `montado` → `testando` | Worker (QA sobre o build local) | `testado` ou `falhou_teste` |
| `falhou_teste` | Worker | `corrigindo` (se `tentativas_teste` < 3) ou `precisa_humano` |
| `corrigindo` | Worker / humano | `testando` |
| `testado` | Worker: publica a prévia no subdomínio provisório e faz uma checagem rápida da URL | `previa_em_aprovacao` (portão 2); se a checagem falhar → `falhou_teste` |
| `previa_em_aprovacao` | Painel (humano) ou automático se portão desligado | `previa_enviada` |
| `previa_enviada` | n8n | `aprovado`, `em_correcao` ou `adicional_proposto` |
| `em_correcao` | Revision Agent (via n8n) | `pronto_para_montar` (incrementa `rodadas_revisao`) |
| `adicional_proposto` | Revision Agent + Pricing Engine | `aguardando_pagamento_adicional` ou de volta a `previa_enviada` (recusou) |
| `aguardando_pagamento_adicional` | n8n | `pronto_para_montar` (após webhook do Asaas) |
| `aprovado` | Revision Agent (via n8n) | `aguardando_saldo` (N2/N3) ou `publicando` (N1) |
| `aguardando_saldo` | n8n | `publicando` (após webhook do Asaas) |
| `publicando` | Worker | `no_ar` |
| `no_ar` | Worker | `cliente_ativo` |
| `cliente_ativo` | n8n | `suspenso` (mensalidade > 30 dias após 2 avisos) ou `encerrado` |
| `suspenso` | n8n | `cliente_ativo` ou `encerrado` |

Estados laterais: qualquer status antes de `no_ar` → `cancelado` (só por humano no painel; inclui
arrependimento de 7 dias do art. 49 do CDC). `no_ar` / `cliente_ativo` → `cancelado` só dentro de 7 dias
do aceite (arrependimento), só por humano no painel: o site sai do ar e o reembolso é feito manualmente no Asaas.
A função `transicionar()` verifica o prazo de 7 dias a partir da data do aceite.
`precisa_humano` → qualquer status anterior, só pelo painel.
O site fica em subdomínio provisório até o cliente apontar o domínio; isso é um campo
(`dominio_configurado`), não um status.

**Pedidos após o `no_ar` (garantia, suporte, mudanças):** não voltam pela máquina de `projetos`.
Viram linhas numa tabela `solicitacoes` ligada ao projeto (`projeto_id`). Cada uma é classificada pelo
Revision Agent como correção simples (dentro da garantia) ou adicional (pelo Pricing Engine, com novo `quote_id`).
O projeto continua em `cliente_ativo`. O detalhamento dos status de `solicitacoes` fica para o bloco que a implementar
(registrar em DECISOES_PENDENTES antes).

## Produto e preços
| Nível | Inclui | Preço inicial | Desconto máx. automático | Piso | Mensalidade |
|---|---|---|---|---|---|
| 1 — Landing | 1 página, botão WhatsApp, formulário, SEO básico, sem banco | R$ 690 | R$ 190 | R$ 500 | opcional R$ 39 |
| 1 — Até 5 páginas | idem, 2 a 5 páginas | R$ 1.190 | R$ 240 | R$ 950 | opcional R$ 39 |
| 2 — Banco + login | catálogo, estoque, painel, login, imagens | R$ 1.890 | R$ 390 | R$ 1.500 | obrigatória R$ 129 |
| 3 — Pagamentos | N2 + checkout (Pix/cartão/boleto), pedidos, webhooks, frete simples | R$ 2.990 | R$ 590 | R$ 2.400 | obrigatória R$ 199 |
| 4 — Automação (futuro) | chatbots, automação interna | sob consulta, a partir de R$ 4.500 | — | avaliação humana | por uso |

- Modalidade com reunião: +R$ 300 (N1), +R$ 500 (N2/N3). N4 sempre tem reunião.
- **Adicionais:** copywriting + imagens sob medida R$ 200; domínio/DNS/e-mail R$ 150;
  integração CRM/webhook externo R$ 250; página extra (N1, da 6ª à 10ª página) R$ 120; rodada de revisão extra R$ 150.
  Mais de 10 páginas → humano.
- **Cálculo:** `total = preço_nível + reunião + adicionais − desconto`.
  O desconto é um valor em reais e nunca passa do "desconto máx. automático" do nível;
  portanto `total ≥ piso_nível + reunião + adicionais` sempre. Adicionais e reunião nunca recebem desconto.
- Mensalidades não recebem desconto automático.
- Desconto em degraus (máx. 2): 1º degrau = metade do desconto máximo, na 1ª objeção de preço;
  2º degrau = o restante, só para pagamento integral em até 24 h (Pix ou cartão à vista).
  No N2/N3, o 2º degrau exige pagar 100% no aceite em até 24 h (sem sinal + saldo); nesse caso o projeto
  não passa por `aguardando_saldo` (`aprovado` → `publicando`).
- Pagamento: N1 100% no aceite. N2/N3 50% de sinal no aceite e 50% de saldo após aprovação da prévia,
  antes do deploy (padrão sugerido — confirmar em DECISOES_PENDENTES).
- Todos os valores ficam em `pricing_engine/config.yaml`, não no código.

### JSON de escopo (validado por schema)
```json
{
  "paginas": 1, "guarda_dados": false, "login_usuarios": false, "controle_estoque": false,
  "recebe_pagamento_no_site": false, "quantidade_produtos": 0, "integracoes_externas": [],
  "cliente_tem_conteudo": "parcial", "quer_reuniao": false, "adicionais": ["dominio"],
  "publico_infantil_ou_dados_sensiveis": false, "confianca": 0.86
}
```

### Regras determinísticas de classificação (nesta ordem)
1. `confianca` < 0,8 → nenhum preço; o agente faz pergunta de esclarecimento.
2. Integração com sistema da empresa (ERP/CRM próprio), mais de 50 produtos, mais de 10 páginas,
   `publico_infantil_ou_dados_sensiveis` ou Nível 4 → `escalado_humano`, sem link de pagamento.
3. `recebe_pagamento_no_site` → Nível 3.
4. Senão, `guarda_dados` ou `login_usuarios` ou `controle_estoque` → Nível 2.
5. Senão → Nível 1 (landing se 1 página; "até 5 páginas" se 2 a 5; página extra da 6ª à 10ª).

Toda proposta recebe `quote_id` único e fica registrada com escopo, preço, desconto, degraus usados e motivo.
O link de pagamento é gerado a partir do `quote_id`; o agente só repassa o link.

## Agentes e permissões
| Agente | Faz | Ferramentas | NÃO pode |
|---|---|---|---|
| Sales | qualifica, preenche JSON de escopo, tira dúvidas | ler política, gravar escopo, chamar Pricing Engine | citar valores fora da proposta emitida; prometer prazos fora da tabela |
| Closing | apresenta proposta, trata objeções, envia link | consultar `quote_id`, pedir próximo degrau, gerar link pelo `quote_id` | alterar valores; confirmar pagamento |
| Pricing Engine (código) | classifica, calcula preço e desconto | tabela de preços e regras | nada além de calcular |
| Content | coleta logo, textos, fotos; gera o que faltar | lembretes WhatsApp, upload storage, JSON de conteúdo | publicar o site |
| Build Worker | monta template (N1) ou configura tenant (N2/N3) | GitHub, Cloudflare, API da plataforma | mudar o escopo |
| QA | testa, mede, gera capturas | Playwright, Lighthouse | aprovar a própria entrega enquanto houver portão |
| Revision | separa pedidos dentro/fora do escopo | escopo confirmado, Pricing Engine | aceitar trabalho fora do escopo sem adicional |
| Support | atende pós-entrega, lembra cobranças | status do projeto, consulta Asaas | cancelar contrato ou reembolsar (decisão humana) |

Cada agente recebe só os dados de que precisa (minimização) e devolve JSON validado.

## Prazos e regras operacionais
- Prévia: N1 em 3 dias úteis, N2 em 7, N3 em 10 (contados do recebimento do conteúdo). 2 rodadas de revisão incluídas.
- Garantia de correção: N1 30 dias; N2/N3 60 dias + suporte na mensalidade.
- Coleta de conteúdo: lembretes nos dias 2, 5 e 8; no dia 10 segue com conteúdo gerado por IA.
- **Conteúdo gerado por IA (dia 10 sem material):** textos a partir do escopo, imagens de banco licenciadas, logo em texto.
  - Usar só fatos informados pelo cliente: nada de inventar anos de experiência, certificações, preços ou números.
  - Nunca criar depoimentos ou avaliações.
  - Clínicas: respeitar as regras de publicidade do CFM/CFO.
  - Marcar no projeto quais trechos foram gerados, para a revisão humana da prévia (portão 2) conferir.
  - Trocas posteriores de textos, fotos e logo contam como correção simples dentro das 2 rodadas incluídas.
  - O modelo de contrato deve ter a cláusula correspondente (prazo de 10 dias, conteúdo gerado, trocas como rodada).
- Proposta: até 2 lembretes em 7 dias; depois `perdida`.
- Prévia sem resposta: lembretes em 3 e 7 dias; aprovação tácita em 15 dias.
- Mensalidade atrasada > 30 dias: suspende após dois avisos.
- Correção simples (incluída): textos, telefone, endereço, horários, fotos, logo, cores na mesma identidade, ordem/remoção de seções.
- Mudança grande (adicional): página/seção nova fora do template, troca de template/layout, nova funcionalidade, 3ª rodada.
- Limite de custo de LLM por projeto e por conversa em configuração; ao atingir → `precisa_humano` + alerta.

## Portões humanos (painel: aprovar / corrigir)
1. Envio da proposta (`proposta_em_aprovacao`). 2. Envio da prévia (`previa_em_aprovacao`).
Cada portão é uma flag em configuração; só é desligado quando o indicador correspondente
bater a meta por duas semanas seguidas (≥ 95% propostas aprovadas sem alteração em 30 propostas;
≥ 90% prévias aprovadas sem ajuste). O sistema sugere; o desligamento é sempre aprovado por mim.

## Captação e WhatsApp
- Funil inbound: o cliente inicia a conversa (anúncio Click-to-WhatsApp, botão do site, formulário). NUNCA conversa fria pelo WhatsApp.
- Prospecção ativa (mapeador + Google Places) só por e-mail, Instagram manual, ligação ou visita; o primeiro contato no Instagram é humano.
- Dentro da janela de 24 h: mensagem livre. Fora dela (lembretes de proposta, de conteúdo, de prévia, cobrança,
  aviso de site no ar): **só com template aprovado na Meta** (categoria utilidade) e opt-in registrado.
  A lista de templates fica em `n8n/whatsapp_templates.md` e é submetida na Fase 0.
- Todo lead grava `origem`, `campanha`, `nicho`, `cidade`, `template_visto`.
- Comandos `optout` / `privacidade` / `falar com pessoa` tratados automaticamente.

## Segurança de integrações
- **Toda entrada por webhook é autenticada:** Meta (assinatura `X-Hub-Signature-256` com o app secret),
  Asaas (token no header), Supabase → n8n e worker → n8n (HMAC com segredo compartilhado). Requisição sem assinatura válida é descartada e registrada.
- **Idempotência:** todo webhook grava o ID do evento numa tabela `webhooks_recebidos`; evento repetido é ignorado.
- Pricing Engine e worker só acessíveis na rede interna do Docker (ou com token), nunca expostos publicamente.
- `service_role` do Supabase só no servidor (n8n, worker); nunca no navegador do painel.
- Painel interno exige login com MFA e papel `operador`.

## LGPD e segurança de dados (bloqueante: nada vai ao ar sem isso)
- Primeira mensagem: identifica a empresa, avisa que é IA, link do aviso de privacidade, como parar de receber e opção de falar com uma pessoa.
- CPF e dados de pagamento NUNCA passam por LLM. Minimizar dados nos prompts.
- Dados pessoais mascarados antes de logs e Langfuse.
- RLS em todas as tabelas, com testes automáticos de isolamento entre tenants.
- Retenção aplicada por rotina automática no banco: inbound sem fechamento 12 meses (depois anonimizar);
  prospecção 6 meses sem resposta (exclusão imediata após opt-out); dados do Google Places em cache por no máximo 30 dias;
  contrato/cobrança 5 anos; execução do projeto: contrato + 90 dias; logs 90 dias.
- Pedidos do titular (art. 18) entram numa fila com prazo de 15 dias; exportar e excluir automatizados.
- Decisões automatizadas (escopo, preço, recusa): cliente pode pedir revisão humana.
- Negócios com público infantil ou dados sensíveis → avaliação humana.
- Templates entregues saem com aviso de privacidade e banner de cookies quando houver analytics/pixel.
  Templates de clínica: campo obrigatório de responsável técnico e registro no conselho; sem promoções de preço.

## Operação
- Alertas internos (Telegram do time): projeto em `precisa_humano`, item da fila parado > 30 min,
  falha de webhook, limite de custo atingido, portão aguardando > 4 h úteis.
- Backups diários do banco de produção; restauração testada uma vez por fase.
- `docs/RUNBOOK.md`: como reiniciar cada serviço, reprocessar um item da fila e reverter um deploy.

## Regras de trabalho para o Claude Code
- Segredos só em `.env` (com `.env.example` versionado). **Nunca ler, imprimir ou commitar o `.env`**;
  para saber quais variáveis existem, use o `.env.example`.
- Decisões de negócio, preço, prazo, contrato, LGPD e qualquer alteração no próprio CLAUDE.md só com minha
  aprovação explícita. Mudanças de código seguem o fluxo de blocos: testes verdes, commit, pull request e
  minha revisão antes de ir para a main.
- Mensagens de commit sem linhas de coautoria (Co-Authored-By) e sem a linha Claude-Session.
- Antes de cada bloco: mostrar plano, listar arquivos a criar e o que vai precisar de mim (contas, chaves, cliques).
- Um bloco por vez. Ao fim de cada bloco: rodar os testes, atualizar `docs/PROGRESSO.md`, fazer um commit
  com os testes verdes e PARAR para eu revisar antes do próximo bloco.
- Tudo que puder ser testado sem serviço externo deve ter teste automatizado; serviços externos com mock/sandbox.
- Ambiente padrão é `dev` (Supabase local via CLI, Asaas sandbox, número de teste do WhatsApp).
  Nunca rodar nada contra produção (banco, Asaas, WhatsApp, Cloudflare de clientes) sem eu confirmar explicitamente.
- Reaproveitar os arquivos de `/assets` em vez de reescrever do zero.
- Se encontrar contradição entre este arquivo e os documentos de plano, registrar em `docs/DECISOES_PENDENTES.md` e perguntar.
- Testes de agentes que chamam LLM real rodam só sob comando (`make sim`), com orçamento máximo em configuração;
  no CI rodam com respostas gravadas (mock).

## Decisões em aberto (não inventar — perguntar)
- Provedor do LLM de vendas (com DPA/cláusulas ANPD).
- Gateway do checkout N3: Mercado Pago ou Stripe.
- Momento do saldo de 50% em N2/N3 (padrão sugerido acima).
- Quem faz as aprovações humanas e prazo de resposta.
- CNPJ, nome da empresa, domínio, número dedicado da API do WhatsApp (é o número do site) + número reserva,
  provedor da VPS (região São Paulo).
- Status da tabela `solicitacoes` (pós-`no_ar`).
- Contrato, termos e política de privacidade (validar com advogado); enquadramento tributário (contador).
