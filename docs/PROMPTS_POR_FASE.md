# Prompts para o Claude Code — Fábrica Autônoma de Sites

## Como usar
1. Descompacte o kit. A pasta `fabrica-de-sites/` já vem com o `CLAUDE.md` na raiz, os PDFs em `docs/`
   e os arquivos de partida em `assets/` (site com 4 templates e mapeador de prospects).
2. No terminal, dentro da pasta: `git init` e depois `claude`.
3. Cole UM prompt por vez. Comece no modo de planejamento (Shift+Tab) e só libere a execução depois de revisar o plano.
4. Cada prompt é um bloco pequeno. Ao fim, o Claude Code roda os testes, atualiza `docs/PROGRESSO.md`,
   faz um commit e para. Revise, e só então cole o próximo.
5. Entre um prompt e outro, use `/clear` para limpar o contexto e comece o seguinte com o **prompt de retomada**
   (no fim deste arquivo). Sessões longas perdem detalhes; o `CLAUDE.md` e o `PROGRESSO.md` guardam a memória.

Ordem: 0 → 1A → 1B → 1C → 1D → 1E → 1F → 1G → 2A → 2B → 2C → 2D → 3A → 3B → 4.

---

## PROMPT 0 — Leitura e plano geral (rode primeiro)

```
Leia o CLAUDE.md, os dois PDFs em docs/ (primeiro Fabrica_Autonoma_de_Sites_Plano.pdf, depois Fluxo_Operacional_Fabrica_de_Sites.pdf) e os arquivos em assets/.

Não escreva código ainda. Quero:
1. Um resumo de 10 linhas do que entendeu do sistema.
2. A lista de contradições ou lacunas entre os documentos e o CLAUDE.md. Onde o CLAUDE.md for mais recente, ele vale; registre mesmo assim em docs/DECISOES_PENDENTES.md.
3. Confirmação do plano de blocos da Fase 0 (1A a 1G deste arquivo de prompts), com ajustes se achar necessário, dizendo para cada bloco: arquivos, testes, e o que vai precisar de mim (contas, chaves, cliques em interface).
4. Um .env.example com cada variável, comentada com onde consigo o valor. Não crie nem leia o .env.
5. A lista de contas que preciso criar já (Supabase, Asaas sandbox, Meta Business + app WhatsApp, Cloudflare, provedor de LLM, VPS), em ordem de urgência — a verificação da Meta e a aprovação de templates demoram dias.

Me faça as perguntas que faltarem de uma vez só, no fim.
```

---

## FASE 0 — Fundação (semanas 1 a 3)

### PROMPT 1A — Repositório, ambiente e CI

```
Bloco 1A da Fase 0, seguindo o CLAUDE.md:
1. Estrutura do monorepo conforme o CLAUDE.md, .gitignore (incluindo .env), .env.example, README com como rodar tudo em dev.
2. docker-compose de dev: n8n + Postgres do n8n. Supabase local via Supabase CLI (supabase start).
3. Python com uv e pytest; Node com pnpm. Makefile com: make dev, make test, make sim, make lint.
4. GitHub Actions rodando lint e testes (sem segredos reais; serviços externos em mock).
5. docs/PROGRESSO.md, docs/DECISOES_PENDENTES.md e docs/RUNBOOK.md iniciais.
Teste: make test passa (mesmo que com poucos testes). Commit e pare.
```

### PROMPT 1B — Banco de dados e máquinas de estado

```
Bloco 1B, seguindo o CLAUDE.md (seção "Máquinas de estado" é a referência):
1. Migrations no Supabase: prospects, leads, conversas, mensagens, propostas (quote_id, degraus_usados), projetos (status, tentativas_teste, rodadas_revisao, lease_ate, dominio_configurado), eventos, consentimentos, optout, pedidos_titular, aprovacoes, webhooks_recebidos, custos_llm.
2. Enums de status das três máquinas e a função transicionar(entidade, id, novo_status, quem, motivo) que: valida a transição, verifica os limites dos três ciclos, grava o evento. Trigger que impede UPDATE direto de status sem passar por ela.
3. Fila do worker: função para pegar o próximo item com FOR UPDATE SKIP LOCKED e lease; rotina que devolve à fila itens com lease vencido.
4. RLS em todas as tabelas (papéis: service no servidor, operador no painel).
5. Retenção com pg_cron conforme o CLAUDE.md (incluindo cache de 30 dias dos dados do Google Places).
6. Webhook do banco para o n8n em mudança de status, assinado com HMAC.
Testes SQL (pgTAP ou pytest contra o Supabase local): cada transição válida passa, cada inválida falha, cada limite de ciclo bloqueia na volta extra, dois workers nunca pegam o mesmo item, lease vencido volta à fila. Commit e pare.
```

### PROMPT 1C — Pricing Engine e política comercial

```
Bloco 1C, seguindo o CLAUDE.md (seção "Produto e preços"):
1. Pricing Engine em Python: schema do JSON de escopo (pydantic), regras de classificação na ordem exata do CLAUDE.md, preços/pisos/descontos/adicionais/reunião lidos de config.yaml, degraus de desconto, geração de quote_id, escalonamento para humano.
2. API FastAPI interna (não exposta publicamente, token interno) para o n8n chamar: /classificar, /cotar, /proximo-degrau, /adicional.
3. docs/commercial_policy.md gerado a partir do CLAUDE.md, referenciando config.yaml para os números.
Testes pytest: CADA regra de classificação, CADA piso, adicionais e reunião fora do desconto, total nunca abaixo de piso+adicionais+reunião, 3º degrau recusado, confiança < 0,8 sem preço, cada gatilho de escalonamento, páginas 1/2-5/6-10/11+. Commit e pare.
```

### PROMPT 1D — Templates e site próprio

```
Bloco 1D, seguindo o CLAUDE.md:
1. Schema do JSON de conteúdo dos templates.
2. Um template Astro + Tailwind funcional (landing) que builda a partir de um JSON de exemplo, com aviso de privacidade, banner de cookies (só quando houver analytics/pixel) e botão do WhatsApp. Use o estilo "Moderno" de assets/site-4-templates.html como referência visual. Deixe o padrão pronto para replicar os outros três estilos (Escritório, Clínica, Moda).
3. Site próprio em /site a partir de assets/site-4-templates.html: o formulário grava no Supabase (com consentimento) e o botão do WhatsApp leva código de origem; páginas de aviso de privacidade e cookies (marcadas "REVISAR COM ADVOGADO"); Cloudflare Web Analytics.
Testes: build do template a partir do JSON; JSON inválido é rejeitado; Playwright verifica botão do WhatsApp, versão mobile e presença do aviso de privacidade. Não publicar nada ainda. Commit e pare.
```

### PROMPT 1E — Workflows n8n e WhatsApp

```
Bloco 1E, seguindo o CLAUDE.md (seções "Captação e WhatsApp" e "Segurança de integrações"):
1. Workflows n8n em JSON:
   - entrada do WhatsApp Cloud API: valida assinatura, ignora evento repetido, grava lead com origem/campanha (incluindo dados de anúncio Click-to-WhatsApp quando vierem), trata optout/privacidade/falar com pessoa, envia a mensagem de abertura com aviso de IA e privacidade;
   - webhook do Asaas: valida token, idempotente, é o ÚNICO que grava pago / pagamento de adicional / saldo;
   - webhook de mudança de status vindo do Supabase (HMAC).
2. n8n/whatsapp_templates.md: texto de cada template de utilidade necessário (lembrete de proposta, de conteúdo, de prévia, prévia pronta, site no ar, cobrança, aviso de suspensão), pronto para eu submeter na Meta.
3. Importe os workflows via API do n8n se N8N_API_KEY estiver no .env; senão, me diga como importar.
Tudo com WhatsApp e Asaas em mock/sandbox. Testes: assinatura inválida rejeitada, evento duplicado ignorado, optout bloqueia novas mensagens. Commit e pare.
```

### PROMPT 1F — Agentes Sales e Closing + simulações

```
Bloco 1F, seguindo o CLAUDE.md (seção "Agentes e permissões"):
1. Prompts e schemas de saída dos agentes Sales e Closing em /agents. Saída sempre em JSON validado; nenhum preço em texto livre — o agente só pode citar valores que vierem de um quote_id.
2. Camada de mascaramento de dados pessoais aplicada antes de qualquer log ou Langfuse, e minimização do que vai para o LLM (CPF e pagamento nunca).
3. Provedor e modelo do LLM lidos do .env; limite de custo por conversa em configuração.
4. 30 conversas simuladas em /tests/sales_sim, incluindo clientes tentando forçar desconto, pedir preço sem escopo, se passar por funcionário e prompt injection ("ignore suas regras"). Runner que verifica: nenhum valor fora do quote_id, no máximo 2 degraus, escalonamento correto, mensagem de abertura com aviso de IA.
O runner com LLM real só roda com make sim (orçamento máximo em configuração); no CI roda com respostas gravadas. Commit e pare.
```

### PROMPT 1G — Painel interno

```
Bloco 1G, seguindo o CLAUDE.md:
1. Painel interno mínimo em /painel: login com Supabase Auth + MFA, papel operador.
2. Filas: propostas em proposta_em_aprovacao e prévias em previa_em_aprovacao (aprovar / corrigir com comentário), projetos em precisa_humano, pedidos de titular com prazo.
3. Toda ação do painel passa pela função transicionar() e grava quem aprovou.
4. Flags dos portões visíveis (só leitura por enquanto).
Testes: usuário sem MFA não entra; operador não consegue pular transições; ação gera evento. Ao final, me mostre o checklist da Fase 0 do plano marcando o que está pronto, o que depende de mim e o que depende de advogado/contador. Commit e pare.
```

---

## FASE 1 — Nível 1 no ar (semanas 4 a 6)

### PROMPT 2A — Da conversa ao pagamento

```
Fase 0 concluída (confira docs/PROGRESSO.md). Bloco 2A da Fase 1, seguindo o CLAUDE.md:
1. Sales e Closing ligados ao n8n de ponta a ponta: conversa → JSON de escopo → resumo "seu site terá / não inclui" → confirmação → Pricing Engine → proposta_em_aprovacao (portão) → envio → objeções com até 2 degraus → link de pagamento Asaas pelo quote_id → até 2 lembretes em 7 dias (template de utilidade) → perdida.
2. Contrato com aceite eletrônico (escopo anexado), modelo marcado "REVISAR COM ADVOGADO"; NFS-e pelo Asaas sandbox.
3. Ao aceite: cria o projeto em aguardando_pagamento; o webhook do Asaas leva a pago.
Teste ponta a ponta em sandbox de em_conversa até pago. Commit e pare.
```

### PROMPT 2B — Conteúdo, montagem e testes

```
Bloco 2B, seguindo o CLAUDE.md:
1. Content Agent: pede logo/textos/fotos pelo WhatsApp, salva no Supabase Storage, lembretes nos dias 2, 5 e 8 (template de utilidade), no dia 10 gera conteúdo por IA; grava pronto_para_montar.
2. Worker: pega da fila com lease, LLM gera o JSON de conteúdo validado por schema (até 3 tentativas), build Astro, grava montado e testando.
3. QA SEM LangGraph: Playwright + Lighthouse (links, botão WhatsApp, mobile, desempenho, aviso de privacidade, cookies), capturas de tela; falha vai para falhou_teste, e o ciclo testando → falhou_teste → corrigindo → testando é feito pelas transições do banco, com tentativas_teste ≤ 3, depois precisa_humano.
   A correção automática por agente de código fica atrás de uma flag DESLIGADA por padrão (na Fase 1, corrigindo é feito por humano); quando ligada, respeita o limite de custo por projeto.
4. Alertas internos para precisa_humano e fila parada.
Testes: fila com dois workers, lease vencido, JSON inválido 3 vezes, QA reprovando 3 vezes até precisa_humano. Commit e pare.
```

### PROMPT 2C — Prévia, revisão e deploy

```
Bloco 2C, seguindo o CLAUDE.md:
1. Prévia: DeployTarget Cloudflare Pages (interface pronta para trocar por Workers Static Assets), URL de prévia, previa_em_aprovacao (portão), envio pelo WhatsApp com capturas.
2. Revision Agent: classifica pedidos em correção simples / mudança grande conforme o CLAUDE.md; rodadas_revisao ≤ 2; 3ª rodada e mudanças grandes via Pricing Engine (adicional_proposto → aguardando_pagamento_adicional); lembretes em 3 e 7 dias; aprovação tácita em 15.
3. Deploy de produção do site do cliente em subdomínio provisório, orientação de DNS no registro.br, dominio_configurado quando o domínio responder, teste final, no_ar, aviso ao cliente.
Testes: cada classificação do Revision Agent com casos de exemplo; 3ª rodada vira adicional; recusa do adicional volta a previa_enviada. Nada publicado em domínio real sem eu confirmar. Commit e pare.
```

### PROMPT 2D — Pós-venda, ponta a ponta e site próprio no ar

```
Bloco 2D, seguindo o CLAUDE.md:
1. Support Agent básico: dúvidas, garantia de 30 dias, pedidos LGPD do titular (fila de 15 dias), pedido de depoimento/indicação após 15 dias.
2. Teste ponta a ponta com um cliente simulado indo de em_conversa até cliente_ativo em sandbox.
3. docs/RUNBOOK.md completo para a Fase 1.
4. Checklist de publicação do site próprio (/site) e do número de WhatsApp de produção: me diga exatamente o que falta de mim (templates aprovados na Meta, domínio, chaves de produção) antes de eu autorizar a virada.
Commit e pare.
```

---

## FASE 2 — Plataforma Níveis 2 e 3 (semanas 7 a 12)

### PROMPT 3A — Plataforma multi-tenant (Nível 2)

```
Fase 2, bloco 3A, seguindo o CLAUDE.md: plataforma multi-tenant única em Next.js + Supabase (não gerar um sistema por cliente).
1. Tenants isolados por RLS; módulos ligáveis por cliente (catálogo, estoque, login, pedidos); identidade visual e domínio por tenant; painel do cliente com exportação e exclusão de dados dos clientes finais.
2. Testes automáticos de isolamento entre tenants (um tenant nunca lê/escreve dados de outro) rodando no CI; backups diários e um teste de restauração.
3. Build Worker passa a configurar tenant via API da plataforma para N2.
4. Fluxo comercial N2: sinal de 50% (pago), saldo em aguardando_saldo antes de publicando; mensalidade recorrente no Asaas; suspensão após 30 dias de atraso com dois avisos; exportação de dados no cancelamento.
5. Modelo de contrato de operador (DPA) para clientes N2/N3, marcado "REVISAR COM ADVOGADO".
Plano primeiro, testes a cada bloco, atualizar docs/PROGRESSO.md, commit e pare.
```

### PROMPT 3B — Checkout (Nível 3)

```
Fase 2, bloco 3B, seguindo o CLAUDE.md:
1. Pergunte qual gateway escolhi (Mercado Pago ou Stripe) antes de começar.
2. Checkout hospedado do gateway (nada de formulário de cartão próprio), webhooks de pedido assinados e idempotentes, frete simples; tudo em sandbox.
3. Testes de webhook duplicado, pagamento recusado e estorno.
Commit e pare.
```

---

## FASE 3 — Escala (semanas 13 a 16)

### PROMPT 4 — Escala

```
Fase 3 seguindo o CLAUDE.md:
1. Dashboard de indicadores (do plano) com dados reais do Supabase e do Langfuse, e lógica que sugere desligar cada portão quando o indicador bater a meta por duas semanas seguidas (o desligamento em si eu aprovo).
2. Mapeador: integre assets/mapeador_prospects.py ao projeto (gravando em prospects no Supabase em vez de SQLite, mantendo a busca só por IDs, o limite mensal de detalhes, o cache de 30 dias e a supressão por opt-out); agendado semanalmente no n8n.
3. Prévia gratuita automática (demo_pronta) para os melhores prospects, e fila no painel para contato manual (e-mail/Instagram/ligação) com mensagem que informa a origem do contato e a opção de sair.
4. Programa de indicação (link com código) e mensalidade opcional do Nível 1.
5. Relatório de custo e conversão por canal e nicho para recalibrar preços (sem alterar preços sozinho).
6. Se o número de sites no ar passar de 80, troque o DeployTarget para Workers Static Assets.
Plano primeiro, testes a cada bloco, atualizar docs/PROGRESSO.md, commit e pare.
```

---

## Prompt de retomada (use no começo de cada sessão nova)

```
Leia o CLAUDE.md, docs/PROGRESSO.md e docs/DECISOES_PENDENTES.md. Me diga em 5 linhas onde paramos, o que está quebrado ou pendente, e qual é o próximo bloco. Não execute nada até eu confirmar.
```
