"""Coleta as tendências de pesquisa do Google Trends (Brasil e cada estado)
e, opcionalmente, os vídeos em alta do YouTube no Brasil.
Grava tudo em data/trends.json. Só usa a biblioteca padrão do Python."""

import email.utils
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

UFS = {
    "BR": "Brasil", "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas",
    "BA": "Bahia", "CE": "Ceará", "DF": "Distrito Federal", "ES": "Espírito Santo",
    "GO": "Goiás", "MA": "Maranhão", "MT": "Mato Grosso", "MS": "Mato Grosso do Sul",
    "MG": "Minas Gerais", "PA": "Pará", "PB": "Paraíba", "PR": "Paraná",
    "PE": "Pernambuco", "PI": "Piauí", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul", "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina",
    "SP": "São Paulo", "SE": "Sergipe", "TO": "Tocantins",
}
UA = {"User-Agent": "Mozilla/5.0 (painel tendencias-brasil)"}


def baixar(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def tag(el):
    return el.tag.split("}")[-1]


def filho(el, nome):
    for c in el:
        if tag(c) == nome:
            return (c.text or "").strip()
    return ""


def trafego(txt):
    """'2000+' -> 2000 ; '10K+' -> 10000 ; '1M+' -> 1000000"""
    t = txt.upper().replace("+", "").replace(".", "").replace(",", "").strip()
    mult = 1
    if t.endswith("K"):
        mult, t = 1000, t[:-1]
    elif t.endswith("M"):
        mult, t = 1000000, t[:-1]
    try:
        return int(float(t) * mult)
    except ValueError:
        return 0


def tendencias(uf):
    geo = "BR" if uf == "BR" else f"BR-{uf}"
    xml = baixar(f"https://trends.google.com/trending/rss?geo={geo}")
    raiz = ET.fromstring(xml)
    itens = []
    for it in raiz.iter():
        if tag(it) != "item":
            continue
        noticias = []
        for n in it:
            if tag(n) == "news_item":
                noticias.append({
                    "titulo": filho(n, "news_item_title"),
                    "fonte": filho(n, "news_item_source"),
                    "url": filho(n, "news_item_url"),
                })
        data = filho(it, "pubDate")
        try:
            quando = email.utils.parsedate_to_datetime(data).astimezone(timezone.utc).isoformat()
        except Exception:
            quando = None
        itens.append({
            "termo": filho(it, "title"),
            "trafego": filho(it, "approx_traffic"),
            "volume": trafego(filho(it, "approx_traffic")),
            "quando": quando,
            "noticias": noticias[:3],
        })
    return itens


def youtube():
    chave = os.environ.get("YT_API_KEY", "").strip()
    if not chave:
        return None
    q = urllib.parse.urlencode({
        "part": "snippet,statistics", "chart": "mostPopular",
        "regionCode": "BR", "maxResults": 25, "key": chave,
    })
    dados = json.loads(baixar(f"https://www.googleapis.com/youtube/v3/videos?{q}"))
    return [{
        "id": v["id"],
        "titulo": v["snippet"]["title"],
        "canal": v["snippet"]["channelTitle"],
        "views": int(v.get("statistics", {}).get("viewCount", 0)),
        "publicado": v["snippet"]["publishedAt"],
    } for v in dados.get("items", [])]


def main():
    destino = os.path.join(os.path.dirname(__file__), "..", "data", "trends.json")
    try:
        with open(destino, encoding="utf-8") as f:
            anterior = json.load(f)
    except Exception:
        anterior = {}

    estados, erros = {}, []
    for uf in UFS:
        try:
            estados[uf] = tendencias(uf)
        except Exception as e:  # mantém o último dado bom desse estado
            erros.append(f"{uf}: {e}")
            estados[uf] = anterior.get("estados", {}).get(uf, [])
        time.sleep(1.5)

    try:
        yt = youtube()
    except Exception as e:
        erros.append(f"YouTube: {e}")
        yt = anterior.get("youtube")

    saida = {
        "atualizado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "nomes": UFS,
        "estados": estados,
        "youtube": yt,
        "erros": erros,
    }
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, indent=1)
    print(f"OK: {sum(len(v) for v in estados.values())} tendências; erros: {erros}")


if __name__ == "__main__":
    main()
