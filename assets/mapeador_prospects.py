#!/usr/bin/env python3
"""
Mapeador de empresas sem site — Fábrica Autônoma de Sites
==========================================================

Encontra negócios sem site próprio (ou só com Instagram/Facebook/link do
WhatsApp), cidade por cidade, começando pelas cidades menores e expandindo
por faixas de população até grandes centros e, depois, outros países.

Fonte de dados: Google Places API (New), a API oficial do Google.
NÃO faz scraping do Google Maps (proibido pelos termos da Google).

Como reduz custo
----------------
1. Busca por texto pedindo SÓ o ID dos lugares (SKU "Text Search Essentials
   IDs Only", gratuito e sem limite mensal no momento da escrita).
2. Detalhes (site, avaliações) só para IDs novos, com limite por mês
   (padrão 900, abaixo da cota gratuita de 1.000 do SKU Enterprise).
   Confira os preços atuais em https://developers.google.com/maps/billing-and-pricing/pricing

Como respeita os termos da Google e a LGPD (desenho conservador)
----------------------------------------------------------------
- Guarda por tempo indeterminado apenas o place_id (permitido pela Google)
  e os campos de controle de vocês (status, opt-out, datas).
- Nome, endereço, site e avaliações ficam num cache que expira em 30 dias
  e é apagado pelo comando `purgar`.
- Telefone NÃO é buscado no mapeamento. Só o comando `contato` busca o
  telefone de UM lead aprovado por uma pessoa, também com validade de 30 dias.
- Lista de supressão (opt-out): quem pediu para não ser contatado nunca volta.
- A base legal da prospecção é o legítimo interesse, com teste de
  balanceamento documentado (ver seção LGPD do plano). Revise com advogado,
  e confira os termos atuais da Google Maps Platform antes de operar.

Uso
---
    pip install requests
    export GOOGLE_PLACES_API_KEY="sua-chave"

    python mapeador_prospects.py init --cidades cidades_exemplo.csv
    python mapeador_prospects.py mapear --max-buscas 50 --max-detalhes 300
    python mapeador_prospects.py status
    python mapeador_prospects.py exportar --saida leads.csv --min-score 60
    python mapeador_prospects.py contato --place-id <ID>     # 1 lead aprovado
    python mapeador_prospects.py optout --place-id <ID>
    python mapeador_prospects.py purgar                      # rodar todo dia

    # Testar tudo sem chave e sem custo:
    python mapeador_prospects.py --simular init --cidades cidades_exemplo.csv
    python mapeador_prospects.py --simular mapear

Agendamento sugerido (n8n ou cron): `mapear` 1x por semana, `purgar` 1x por dia.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import sqlite3
import sys
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

# ---------------------------------------------------------------------------
# Configuração
# ---------------------------------------------------------------------------

DB_PADRAO = "prospects.db"
VALIDADE_CACHE_DIAS = 30
LIMITE_DETALHES_MES_PADRAO = 900  # abaixo da cota gratuita do SKU Enterprise

# Faixas de expansão: menor população primeiro, exterior por último.
FAIXAS = [
    ("1-pequenas", 0, 50_000),
    ("2-medias", 50_000, 200_000),
    ("3-grandes", 200_000, 1_000_000),
    ("4-metropoles", 1_000_000, 10**12),
]
FAIXA_EXTERIOR = "5-exterior"

# Categorias com alta chance de precisar de site de apresentação + WhatsApp.
# peso = prioridade comercial (0 a 20) somada ao score.
CATEGORIAS = {
    "pt": [
        ("barbearia", 15), ("salão de beleza", 15), ("estética", 12),
        ("restaurante", 12), ("lanchonete", 10), ("pizzaria", 12),
        ("hamburgueria", 12), ("açaí", 8), ("padaria", 8), ("pet shop", 14),
        ("clínica veterinária", 14), ("oficina mecânica", 14),
        ("autopeças", 10), ("academia", 12), ("estúdio de pilates", 12),
        ("loja de roupas", 10), ("ótica", 12), ("floricultura", 10),
        ("imobiliária", 16), ("escritório de contabilidade", 16),
        ("escritório de advocacia", 16), ("dentista", 14),
        ("fisioterapia", 12), ("material de construção", 12),
        ("vidraçaria", 12), ("serralheria", 12), ("marcenaria", 12),
        ("buffet de festas", 14), ("fotógrafo", 14), ("auto escola", 14),
    ],
    "es": [
        ("barbería", 15), ("salón de belleza", 15), ("restaurante", 12),
        ("taller mecánico", 14), ("veterinaria", 14), ("inmobiliaria", 16),
        ("contador", 16), ("abogado", 16), ("dentista", 14), ("gimnasio", 12),
    ],
    "en": [
        ("barber shop", 15), ("beauty salon", 15), ("restaurant", 12),
        ("auto repair", 14), ("veterinarian", 14), ("real estate agency", 16),
        ("accountant", 16), ("law firm", 16), ("dentist", 14), ("gym", 12),
    ],
}

# Links que NÃO contam como site próprio (o negócio ainda é um bom prospect).
DOMINIOS_SO_REDE_SOCIAL = (
    "instagram.com", "facebook.com", "fb.com", "wa.me", "whatsapp.com",
    "linktr.ee", "linktree.com", "tiktok.com", "ifood.com.br", "goo.gl",
    "maps.app.goo.gl", "beacons.ai", "bio.site", "linkr.bio", "taplink.cc",
)

CAMPOS_DETALHE = ",".join([
    "id", "displayName", "formattedAddress", "websiteUri", "businessStatus",
    "rating", "userRatingCount", "primaryType", "googleMapsUri",
])

API_BUSCA = "https://places.googleapis.com/v1/places:searchText"
API_DETALHE = "https://places.googleapis.com/v1/places/{place_id}"


def agora() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def sem_acento(txt: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", txt)
                   if unicodedata.category(c) != "Mn").lower()


# ---------------------------------------------------------------------------
# Clientes da API (real e simulado)
# ---------------------------------------------------------------------------

class ErroAPI(Exception):
    pass


class ClientePlaces:
    """Cliente mínimo da Places API (New) com novas tentativas e espera."""

    def __init__(self, chave: str, pausa: float = 0.2):
        import requests  # importado aqui para o modo simulado não exigir

        self.requests = requests
        self.chave = chave
        self.pausa = pausa

    def _chamar(self, metodo: str, url: str, campos: str, **kw) -> dict:
        cab = {"X-Goog-Api-Key": self.chave, "X-Goog-FieldMask": campos}
        for tentativa in range(5):
            time.sleep(self.pausa)
            r = self.requests.request(metodo, url, headers=cab, timeout=30, **kw)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(2 ** tentativa + random.random())
                continue
            raise ErroAPI(f"{r.status_code}: {r.text[:300]}")
        raise ErroAPI("muitas falhas seguidas; tente mais tarde")

    def buscar_ids(self, consulta: str, idioma: str, regiao: str,
                   token: str | None = None) -> tuple[list[str], str | None]:
        corpo = {"textQuery": consulta, "languageCode": idioma,
                 "regionCode": regiao, "pageSize": 20}
        if token:
            corpo["pageToken"] = token
        dados = self._chamar("POST", API_BUSCA, "places.id,nextPageToken", json=corpo)
        ids = [p["id"] for p in dados.get("places", [])]
        return ids, dados.get("nextPageToken")

    def detalhar(self, place_id: str, idioma: str, campos: str = CAMPOS_DETALHE) -> dict:
        url = API_DETALHE.format(place_id=place_id)
        return self._chamar("GET", url, campos, params={"languageCode": idioma})


class ClienteSimulado:
    """Gera respostas falsas e determinísticas para testar sem custo."""

    def buscar_ids(self, consulta, idioma, regiao, token=None):
        pagina = int(token or 0)
        semente = hashlib.md5(f"{consulta}{pagina}".encode()).hexdigest()
        rnd = random.Random(semente)
        n = rnd.randint(5, 20)
        ids = [f"SIM_{hashlib.md5(f'{consulta}{pagina}{i}'.encode()).hexdigest()[:16]}"
               for i in range(n)]
        proximo = str(pagina + 1) if pagina < 2 and n == 20 else None
        return ids, proximo

    def detalhar(self, place_id, idioma, campos=CAMPOS_DETALHE):
        rnd = random.Random(place_id)
        site = rnd.choice([None, None, "https://instagram.com/negocio",
                           "https://www.negocio-exemplo.com.br", None])
        dados = {
            "id": place_id,
            "displayName": {"text": f"Negócio {place_id[-5:]}"},
            "formattedAddress": "Rua Exemplo, 100 - Centro, CIDADE_SIMULADA",
            "businessStatus": rnd.choice(["OPERATIONAL"] * 9 + ["CLOSED_PERMANENTLY"]),
            "rating": round(rnd.uniform(3.2, 5.0), 1),
            "userRatingCount": rnd.randint(0, 300),
            "primaryType": "simulado",
            "googleMapsUri": f"https://maps.google.com/?cid={place_id}",
        }
        if site:
            dados["websiteUri"] = site
        if "nationalPhoneNumber" in campos:
            dados["nationalPhoneNumber"] = "(00) 00000-0000"
        return dados


# ---------------------------------------------------------------------------
# Banco de dados
# ---------------------------------------------------------------------------

ESQUEMA = """
CREATE TABLE IF NOT EXISTS cidades (
    id INTEGER PRIMARY KEY,
    cidade TEXT NOT NULL,
    regiao TEXT NOT NULL,          -- UF no Brasil, estado/província no exterior
    pais TEXT NOT NULL,            -- código ISO: BR, PT, US...
    populacao INTEGER NOT NULL,
    idioma TEXT NOT NULL,          -- pt-BR, es, en...
    faixa TEXT NOT NULL,
    UNIQUE (cidade, regiao, pais)
);
CREATE TABLE IF NOT EXISTS buscas (
    cidade_id INTEGER NOT NULL,
    categoria TEXT NOT NULL,
    feita_em TEXT NOT NULL,
    ids_encontrados INTEGER NOT NULL,
    PRIMARY KEY (cidade_id, categoria)
);
-- Guardado por tempo indeterminado: só place_id + controle interno.
CREATE TABLE IF NOT EXISTS prospects (
    place_id TEXT PRIMARY KEY,
    cidade_id INTEGER NOT NULL,
    categoria TEXT NOT NULL,
    peso_categoria INTEGER NOT NULL,
    primeira_vez TEXT NOT NULL,
    detalhado_em TEXT,
    status TEXT NOT NULL DEFAULT 'novo'
    -- novo | qualificado | descartado | aprovado | contatado | cliente
);
-- Cache temporário de conteúdo do Google: apagado após 30 dias.
CREATE TABLE IF NOT EXISTS cache_detalhes (
    place_id TEXT PRIMARY KEY,
    nome TEXT, endereco TEXT, site TEXT, so_rede_social INTEGER,
    status_negocio TEXT, nota REAL, avaliacoes INTEGER, tipo TEXT,
    link_maps TEXT, telefone TEXT, score INTEGER,
    expira_em TEXT NOT NULL
);
-- Supressão permanente (LGPD): nunca recontatar.
CREATE TABLE IF NOT EXISTS optout (
    place_id TEXT PRIMARY KEY,
    registrado_em TEXT NOT NULL,
    motivo TEXT
);
CREATE TABLE IF NOT EXISTS uso_api (
    mes TEXT PRIMARY KEY,           -- AAAA-MM
    buscas INTEGER NOT NULL DEFAULT 0,
    detalhes INTEGER NOT NULL DEFAULT 0
);
"""


def conectar(caminho: str) -> sqlite3.Connection:
    con = sqlite3.connect(caminho)
    con.row_factory = sqlite3.Row
    con.executescript(ESQUEMA)
    return con


def faixa_de(pais: str, populacao: int) -> str:
    if pais.upper() != "BR":
        return FAIXA_EXTERIOR
    for nome, minimo, maximo in FAIXAS:
        if minimo <= populacao < maximo:
            return nome
    return FAIXAS[-1][0]


def registrar_uso(con, buscas=0, detalhes=0):
    mes = agora().strftime("%Y-%m")
    con.execute("INSERT OR IGNORE INTO uso_api (mes) VALUES (?)", (mes,))
    con.execute("UPDATE uso_api SET buscas = buscas + ?, detalhes = detalhes + ? WHERE mes = ?",
                (buscas, detalhes, mes))


def detalhes_no_mes(con) -> int:
    mes = agora().strftime("%Y-%m")
    row = con.execute("SELECT detalhes FROM uso_api WHERE mes = ?", (mes,)).fetchone()
    return row["detalhes"] if row else 0


# ---------------------------------------------------------------------------
# Regras de negócio
# ---------------------------------------------------------------------------

def classificar_site(site: str | None) -> tuple[bool, bool]:
    """Retorna (tem_site_proprio, so_rede_social)."""
    if not site:
        return False, False
    host = (urlparse(site).hostname or "").lower().removeprefix("www.")
    if any(host == d or host.endswith("." + d) for d in DOMINIOS_SO_REDE_SOCIAL):
        return False, True
    return True, False


def calcular_score(det: dict, peso_categoria: int) -> int:
    """0 a 100. Quanto maior, melhor o prospect para site de apresentação."""
    if det.get("businessStatus") != "OPERATIONAL":
        return 0
    tem_site, so_social = classificar_site(det.get("websiteUri"))
    if tem_site:
        return 0
    score = 40 if so_social else 35          # sem site próprio
    if so_social:
        score += 5                           # já investe em presença online
    avaliacoes = det.get("userRatingCount") or 0
    nota = det.get("rating") or 0
    score += 20 if avaliacoes >= 50 else 12 if avaliacoes >= 15 else 5 if avaliacoes >= 5 else 0
    score += 15 if nota >= 4.5 else 10 if nota >= 4.0 else 0
    score += peso_categoria
    return min(score, 100)


def endereco_confere(endereco: str, cidade: str) -> bool:
    """A busca por texto às vezes traz lugares de cidades vizinhas."""
    if "CIDADE_SIMULADA" in endereco:
        return True
    return sem_acento(cidade) in sem_acento(endereco)


# ---------------------------------------------------------------------------
# Comandos
# ---------------------------------------------------------------------------

def cmd_init(con, args):
    obrigatorias = {"cidade", "regiao", "pais", "populacao", "idioma"}
    with open(args.cidades, newline="", encoding="utf-8") as f:
        leitor = csv.DictReader(f)
        faltando = obrigatorias - set(leitor.fieldnames or [])
        if faltando:
            sys.exit(f"Colunas faltando no CSV: {', '.join(sorted(faltando))}")
        n = 0
        for linha in leitor:
            pop = int(str(linha["populacao"]).replace(".", "").replace(",", ""))
            con.execute(
                """INSERT INTO cidades (cidade, regiao, pais, populacao, idioma, faixa)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT (cidade, regiao, pais) DO UPDATE SET
                     populacao = excluded.populacao, idioma = excluded.idioma,
                     faixa = excluded.faixa""",
                (linha["cidade"].strip(), linha["regiao"].strip(), linha["pais"].strip().upper(),
                 pop, linha["idioma"].strip(), faixa_de(linha["pais"], pop)))
            n += 1
    con.commit()
    print(f"{n} cidades carregadas.")


def proximas_buscas(con, apenas_faixa: str | None):
    """Pares (cidade, categoria) pendentes, da menor faixa/população para a maior."""
    cidades = con.execute(
        "SELECT * FROM cidades ORDER BY faixa, populacao, cidade").fetchall()
    feitas = {(r["cidade_id"], r["categoria"])
              for r in con.execute("SELECT cidade_id, categoria FROM buscas")}
    for c in cidades:
        if apenas_faixa and c["faixa"] != apenas_faixa:
            continue
        lingua = c["idioma"].split("-")[0].lower()
        for categoria, peso in CATEGORIAS.get(lingua, CATEGORIAS["en"]):
            if (c["id"], categoria) not in feitas:
                yield c, categoria, peso


def montar_consulta(categoria: str, c: sqlite3.Row) -> str:
    lingua = c["idioma"].split("-")[0].lower()
    conector = {"pt": "em", "es": "en"}.get(lingua, "in")
    return f"{categoria} {conector} {c['cidade']}, {c['regiao']}"


def cmd_mapear(con, cliente, args):
    limite_mes = args.limite_mes
    buscas_feitas = detalhados = qualificados = 0

    # Etapa 1: buscas por texto (só IDs).
    for c, categoria, peso in proximas_buscas(con, args.faixa):
        if buscas_feitas >= args.max_buscas:
            break
        consulta = montar_consulta(categoria, c)
        ids, token, paginas = [], None, 0
        while True:
            novos, token = cliente.buscar_ids(consulta, c["idioma"], c["pais"], token)
            ids += novos
            paginas += 1
            registrar_uso(con, buscas=1)
            if not token or paginas >= 3:
                break
        for pid in ids:
            con.execute(
                """INSERT OR IGNORE INTO prospects
                   (place_id, cidade_id, categoria, peso_categoria, primeira_vez)
                   VALUES (?, ?, ?, ?, ?)""",
                (pid, c["id"], categoria, peso, iso(agora())))
        con.execute("INSERT OR REPLACE INTO buscas VALUES (?, ?, ?, ?)",
                    (c["id"], categoria, iso(agora()), len(ids)))
        con.commit()
        buscas_feitas += 1
        print(f"[busca] {consulta}: {len(ids)} lugares")

    # Etapa 2: detalhes só para IDs ainda não detalhados, respeitando o limite.
    pendentes = con.execute(
        """SELECT p.*, c.cidade, c.idioma FROM prospects p
           JOIN cidades c ON c.id = p.cidade_id
           WHERE p.detalhado_em IS NULL
             AND p.place_id NOT IN (SELECT place_id FROM optout)
           ORDER BY c.faixa, c.populacao, p.peso_categoria DESC""").fetchall()
    for p in pendentes:
        if detalhados >= args.max_detalhes or detalhes_no_mes(con) >= limite_mes:
            print("Limite de detalhes atingido; o restante fica para a próxima rodada.")
            break
        try:
            det = cliente.detalhar(p["place_id"], p["idioma"])
        except ErroAPI as e:
            print(f"[erro] {p['place_id']}: {e}")
            continue
        registrar_uso(con, detalhes=1)
        detalhados += 1
        endereco = det.get("formattedAddress", "")
        if not endereco_confere(endereco, p["cidade"]):
            score, status = 0, "descartado"
        else:
            score = calcular_score(det, p["peso_categoria"])
            status = "qualificado" if score >= args.min_score else "descartado"
        tem_site, so_social = classificar_site(det.get("websiteUri"))
        con.execute(
            """INSERT OR REPLACE INTO cache_detalhes
               (place_id, nome, endereco, site, so_rede_social, status_negocio,
                nota, avaliacoes, tipo, link_maps, telefone, score, expira_em)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)""",
            (p["place_id"], (det.get("displayName") or {}).get("text"), endereco,
             det.get("websiteUri"), int(so_social), det.get("businessStatus"),
             det.get("rating"), det.get("userRatingCount"), det.get("primaryType"),
             det.get("googleMapsUri"), score,
             iso(agora() + timedelta(days=VALIDADE_CACHE_DIAS))))
        con.execute("UPDATE prospects SET detalhado_em = ?, status = ? WHERE place_id = ?",
                    (iso(agora()), status, p["place_id"]))
        qualificados += status == "qualificado"
        if detalhados % 25 == 0:
            con.commit()
    con.commit()
    print(f"\nResumo: {buscas_feitas} buscas, {detalhados} detalhados, "
          f"{qualificados} qualificados. Detalhes usados no mês: {detalhes_no_mes(con)}/{limite_mes}.")


def cmd_status(con, args):
    print("Progresso por faixa (buscas feitas / previstas, prospects qualificados):")
    previstas_por_faixa: dict[str, int] = {}
    for c in con.execute("SELECT faixa, idioma FROM cidades"):
        lingua = c["idioma"].split("-")[0].lower()
        n_cat = len(CATEGORIAS.get(lingua, CATEGORIAS["en"]))
        previstas_por_faixa[c["faixa"]] = previstas_por_faixa.get(c["faixa"], 0) + n_cat
    for r in con.execute(
        """SELECT c.faixa,
                  COUNT(DISTINCT c.id) AS cidades,
                  (SELECT COUNT(*) FROM buscas b JOIN cidades c2 ON c2.id = b.cidade_id
                    WHERE c2.faixa = c.faixa) AS buscas,
                  (SELECT COUNT(*) FROM prospects p JOIN cidades c3 ON c3.id = p.cidade_id
                    WHERE c3.faixa = c.faixa AND p.status = 'qualificado') AS qualificados
           FROM cidades c GROUP BY c.faixa ORDER BY c.faixa"""):
        previstas = previstas_por_faixa.get(r["faixa"], 0)
        print(f"  {r['faixa']:<14} cidades={r['cidades']:<4} buscas={r['buscas']}/{previstas:<6}"
              f" qualificados={r['qualificados']}")
    for r in con.execute("SELECT * FROM uso_api ORDER BY mes DESC LIMIT 3"):
        print(f"  Uso {r['mes']}: {r['buscas']} buscas, {r['detalhes']} detalhes")


def cmd_exportar(con, args):
    linhas = con.execute(
        """SELECT p.place_id, c.cidade, c.regiao, c.pais, c.faixa, p.categoria,
                  d.nome, d.endereco, d.site, d.so_rede_social, d.nota, d.avaliacoes,
                  d.link_maps, d.score, d.expira_em
           FROM prospects p
           JOIN cidades c ON c.id = p.cidade_id
           JOIN cache_detalhes d ON d.place_id = p.place_id
           WHERE p.status = 'qualificado' AND d.score >= ?
             AND d.expira_em > ?
             AND p.place_id NOT IN (SELECT place_id FROM optout)
           ORDER BY c.faixa, d.score DESC LIMIT ?""",
        (args.min_score, iso(agora()), args.limite)).fetchall()
    with open(args.saida, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(linhas[0].keys() if linhas else ["vazio"])
        for l in linhas:
            w.writerow(list(l))
    print(f"{len(linhas)} leads exportados para {args.saida} "
          f"(apague o arquivo em até {VALIDADE_CACHE_DIAS} dias).")


def cmd_contato(con, cliente, args):
    p = con.execute(
        """SELECT p.*, c.idioma FROM prospects p JOIN cidades c ON c.id = p.cidade_id
           WHERE p.place_id = ?""", (args.place_id,)).fetchone()
    if not p:
        sys.exit("place_id não encontrado.")
    if con.execute("SELECT 1 FROM optout WHERE place_id = ?", (args.place_id,)).fetchone():
        sys.exit("Este negócio pediu para não ser contatado (opt-out).")
    det = cliente.detalhar(args.place_id, p["idioma"],
                           campos="id,displayName,nationalPhoneNumber,internationalPhoneNumber")
    registrar_uso(con, detalhes=1)
    tel = det.get("internationalPhoneNumber") or det.get("nationalPhoneNumber")
    con.execute("UPDATE cache_detalhes SET telefone = ?, expira_em = ? WHERE place_id = ?",
                (tel, iso(agora() + timedelta(days=VALIDADE_CACHE_DIAS)), args.place_id))
    con.execute("UPDATE prospects SET status = 'aprovado' WHERE place_id = ?", (args.place_id,))
    con.commit()
    print(json.dumps({"place_id": args.place_id,
                      "nome": (det.get("displayName") or {}).get("text"),
                      "telefone": tel}, ensure_ascii=False, indent=2))
    print("Lembrete: primeiro contato por canal que não exige opt-in prévio "
          "(ligação, e-mail comercial, Instagram). Não iniciar conversa no WhatsApp sem opt-in.")


def cmd_optout(con, args):
    con.execute("INSERT OR IGNORE INTO optout VALUES (?, ?, ?)",
                (args.place_id, iso(agora()), args.motivo))
    con.execute("DELETE FROM cache_detalhes WHERE place_id = ?", (args.place_id,))
    con.execute("UPDATE prospects SET status = 'descartado' WHERE place_id = ?", (args.place_id,))
    con.commit()
    print("Opt-out registrado; dados em cache apagados.")


def cmd_purgar(con, args):
    n = con.execute("DELETE FROM cache_detalhes WHERE expira_em <= ?", (iso(agora()),)).rowcount
    # Prospects cujo cache expirou voltam a 'novo' para serem reavaliados no futuro.
    con.execute(
        """UPDATE prospects SET detalhado_em = NULL, status = 'novo'
           WHERE status IN ('qualificado', 'descartado')
             AND place_id NOT IN (SELECT place_id FROM cache_detalhes)
             AND place_id NOT IN (SELECT place_id FROM optout)""")
    con.commit()
    print(f"{n} registros de cache expirados apagados.")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Mapeador de empresas sem site")
    ap.add_argument("--db", default=DB_PADRAO, help="arquivo SQLite")
    ap.add_argument("--simular", action="store_true",
                    help="não chama a API; gera dados falsos para teste")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="carrega/atualiza a lista de cidades")
    s.add_argument("--cidades", required=True)

    s = sub.add_parser("mapear", help="busca e qualifica negócios")
    s.add_argument("--max-buscas", type=int, default=50, help="pares cidade×categoria por rodada")
    s.add_argument("--max-detalhes", type=int, default=300, help="detalhes por rodada")
    s.add_argument("--limite-mes", type=int, default=LIMITE_DETALHES_MES_PADRAO)
    s.add_argument("--min-score", type=int, default=60)
    s.add_argument("--faixa", help="restringe a uma faixa, ex.: 1-pequenas")

    sub.add_parser("status", help="progresso e uso da API")

    s = sub.add_parser("exportar", help="exporta leads qualificados em CSV")
    s.add_argument("--saida", default="leads.csv")
    s.add_argument("--min-score", type=int, default=60)
    s.add_argument("--limite", type=int, default=200)

    s = sub.add_parser("contato", help="busca telefone de UM lead aprovado")
    s.add_argument("--place-id", required=True)

    s = sub.add_parser("optout", help="registra pedido de não contato")
    s.add_argument("--place-id", required=True)
    s.add_argument("--motivo", default="pedido do titular")

    sub.add_parser("purgar", help="apaga cache expirado (rodar diariamente)")

    args = ap.parse_args()
    con = conectar(args.db)

    precisa_api = args.cmd in ("mapear", "contato")
    cliente = None
    if precisa_api:
        if args.simular:
            cliente = ClienteSimulado()
        else:
            chave = os.environ.get("GOOGLE_PLACES_API_KEY")
            if not chave:
                sys.exit("Defina GOOGLE_PLACES_API_KEY ou use --simular.")
            cliente = ClientePlaces(chave)

    {
        "init": lambda: cmd_init(con, args),
        "mapear": lambda: cmd_mapear(con, cliente, args),
        "status": lambda: cmd_status(con, args),
        "exportar": lambda: cmd_exportar(con, args),
        "contato": lambda: cmd_contato(con, cliente, args),
        "optout": lambda: cmd_optout(con, args),
        "purgar": lambda: cmd_purgar(con, args),
    }[args.cmd]()


if __name__ == "__main__":
    main()
