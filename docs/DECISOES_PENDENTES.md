# Decisões pendentes e registro de contradições

Origem: leitura do Prompt 0 (2026-11-28) do CLAUDE.md, de `Fabrica_Autonoma_de_Sites_Plano.pdf` (22/11/2026),
de `Fluxo_Operacional_Fabrica_de_Sites.pdf` (25/11/2026) e de `assets/`.
Quando o CLAUDE.md é mais recente, ele vale; o item fica registrado aqui mesmo assim.

Legenda: ✅ resolvido · ⏳ pendente (aguardando o Eric) · 🔜 pendente para um bloco futuro

---

## A. Contradições resolvidas pelo CLAUDE.md

| # | Documento de origem | O que vale (CLAUDE.md) | Status |
|---|---|---|---|
| A1 | Plano e Fluxo: LangGraph com checkpointer Postgres para os ciclos de QA | Sem LangGraph na Fase 1; o ciclo de QA é feito por transições no banco | ✅ |
| A2 | Plano: regras de classificação na ordem N3 → N2 → N1 → escalonamento → confiança | Ordem: confiança < 0,8 → escalonamento → N3 → N2 → N1 | ✅ |
| A3 | Plano: JSON de escopo sem `publico_infantil_ou_dados_sensiveis` | Campo obrigatório; quando verdadeiro → `escalado_humano` | ✅ |
| A4 | Plano: não fala de "> 10 páginas" nem de página extra só da 6ª à 10ª | > 10 páginas → humano; página extra R$ 120 da 6ª à 10ª (N1) | ✅ |
| A5 | Fluxo: lista única de status, misturando prospect, lead e projeto, e faltando vários (`aguardando_pagamento`, `falhou_teste`, `corrigindo`, `previa_em_aprovacao`, `aguardando_saldo`, `publicando`, `proposta_em_aprovacao`) | Três máquinas de estado separadas, com a lista completa | ✅ |
| A6 | Plano: painel "Supabase + painel simples (ou Appsmith)" | Next.js + Supabase Auth com MFA | ✅ |
| A7 | Fluxo, etapa 13: "garantia de 30 dias" para todos | N1 30 dias; N2/N3 60 dias + suporte na mensalidade | ✅ |
| A8 | Fluxo, etapa 9: "o agente de código corrige e testa de novo" | `corrigindo` por worker ou humano; na Fase 1, o agente de código fica atrás de uma flag desligada (prompt 2B) | ✅ |
| A9 | Plano, Fase 0: "10 templates Astro" | Bloco 1D: 1 template (Moderno) + padrão para replicar; os demais ficam para blocos posteriores | ✅ |
| A10 | `assets/mapeador_prospects.py`: status `aprovado` e `cliente`; `purgar` volta `qualificado`/`descartado` → `novo`; opt-out vira `descartado` e mantém a linha | Status do CLAUDE.md; `optout` é terminal e só o `place_id` fica na supressão. Adaptar na integração (Fase 3, prompt 4) | 🔜 |
| A11 | Prompt 4: trocar para Workers Static Assets acima de 80 sites; CLAUDE.md: "Pages até ~100" | 80 sites é a margem de segurança abaixo do limite da conta | ✅ |

## B. Decisões tomadas pelo Eric em 2026-11-28 (já incorporadas ao CLAUDE.md)

| # | Questão | Decisão | Status |
|---|---|---|---|
| B1 | Fluxo, etapa 8: "valida o JSON até 3 tentativas" era um laço interno escondido | Nova tentativa técnica dentro da etapa `montando`, sem mudar de status; cada tentativa é registrada em `eventos`; após 3 falhas → `precisa_humano`. Exceção explícita ao princípio 4 no CLAUDE.md | ✅ |
| B2 | Pedidos de mudança após `no_ar` não tinham transição | Tabela `solicitacoes` ligada ao projeto; o projeto continua em `cliente_ativo`. Status da tabela: ver C9 | ✅ (parcial) |
| B3 | Arrependimento de 7 dias com o N1 já `no_ar` | `no_ar`/`cliente_ativo` → `cancelado` dentro de 7 dias do aceite, só por humano no painel; o site sai do ar; reembolso manual no Asaas | ✅ |
| B4 | 2º degrau no N2/N3 × sinal de 50% | O 2º degrau exige pagar 100% no aceite em até 24 h; nesse caso não há `aguardando_saldo` | ✅ |
| B5 | Conteúdo gerado por IA no dia 10 | Regras no CLAUDE.md: só fatos do cliente, sem depoimentos, regras do CFM/CFO, trechos marcados; trocas contam como correção simples dentro das 2 rodadas; cláusula no contrato | ✅ |
| B6 | QA testa o build local ou a URL de prévia? | QA sobre o build local; a prévia é publicada depois de `testado`, com uma checagem rápida da URL | ✅ |
| B7 | Canal dos alertas internos | Telegram | ✅ |
| B8 | Langfuse | Nuvem gratuita com dados mascarados em dev; auto-hospedado na VPS em prod | ✅ |
| B9 | Ajustes ao plano de blocos | Aprovados: dividir 1B em 1B-1/1B-2; `n8n/whatsapp_templates.md` já no 1A; agentes como serviço Python interno; novo bloco 1H (documentos LGPD) | ✅ |
| B10 | Supabase dev | Local via CLI + projeto `dev` na nuvem, compartilhado pela dupla | ✅ |

## C. Pendentes

| # | Questão | Padrão até decidir | Status |
|---|---|---|---|
| C1 | Provedor do LLM de vendas/suporte (com DPA + cláusulas-padrão ANPD) e modelo reserva | Interface intercambiável; testes com respostas gravadas. Bloqueia `make sim` (1F) | ⏳ |
| C2 | Momento do saldo de 50% no N2/N3 | Após a aprovação da prévia e antes do deploy (padrão do CLAUDE.md) — falta confirmar | ⏳ |
| C3 | Quem aprova os portões e o prazo de resposta | Alerta quando o portão espera > 4 h úteis | ⏳ |
| C4 | CNPJ, nome da empresa, domínio | Placeholders `[Nome da empresa]` | ⏳ |
| C5 | Número dedicado da API do WhatsApp (é o número do site) + número reserva | Placeholder em `SITE_WHATSAPP_NUMERO`; o número fixo no asset (`5521995430581`) **não** é usado | ⏳ |
| C6 | Provedor da VPS (região São Paulo) | — | ⏳ |
| C7 | Gateway do checkout N3: Mercado Pago ou Stripe | Perguntar no bloco 3B | 🔜 |
| C8 | Ferramenta de aceite eletrônico do contrato | Decidir antes do bloco 2A | ⏳ |
| C9 | Status da tabela `solicitacoes` (pós-`no_ar`) | Propor no bloco que a implementar | 🔜 |
| C10 | Portão por nível: o plano tem o indicador "escopo no nível correto ≥ 95% → envio automático N2/N3"; o CLAUDE.md tem só 2 portões | Manter os 2 portões; tratar o indicador no dashboard (prompt 4) | ⏳ |
| C11 | Agente de código de produção (Cursor Cloud Agents API, Claude Agent SDK ou DeepSeek + agente aberto) | Flag desligada na Fase 1 | 🔜 |
| C12 | Reunião (`quer_reuniao`): não há etapa nem status de agendamento | Decidir antes do bloco 2A | ⏳ |
| C13 | Renovação de domínio (o plano aponta como etapa ausente) | Lembrete de renovação no pós-venda (Support) | ⏳ |
| C14 | `optout` de cliente com projeto pago: as mensagens transacionais (cobrança, prévia, aviso de site no ar) param? | Sugerido: o opt-out para as mensagens de marketing, mas as transacionais continuam (execução de contrato) — validar com advogado | ⏳ |
| C15 | Backups diários: o plano Free do Supabase não tem; o `prod` precisa do plano Pro | Contratar o Pro antes do primeiro cliente | ⏳ |
| C16 | Página extra no N2/N3 (o adicional de página extra só existe no N1) | — | ⏳ |
| C17 | Contrato, termos e política de privacidade (advogado); enquadramento tributário (contador) | Modelos marcados "REVISAR COM ADVOGADO" | ⏳ |

## D. Problemas no asset `site-4-templates.html` (corrigir no bloco 1D, sem editar `assets/`)
- Falta o formulário curto com consentimento (exigido pelo CLAUDE.md e pelo Fluxo).
- `#privacidade` e `#cookies` apontam para âncoras inexistentes.
- Número de WhatsApp fixo no script; deve vir de configuração (C5).
- A mensagem do WhatsApp não leva o código de origem (`[site]`, `[anuncio-<nicho>]`).
- Google Fonts carregado de servidor externo (transfere o IP do visitante); hospedar as fontes no próprio site.
- O preço "a partir de R$ 690" está fixo no HTML; deve ser gerado a partir de `pricing_engine/config.yaml`.
