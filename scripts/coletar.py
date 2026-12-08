"""Coleta tendências para o painel e grava tudo em data/trends.json.

Fontes:
- Google Trends "Em alta agora": Brasil e cada estado (a cada execução)
- YouTube: vídeos em alta no Brasil (precisa do segredo YT_API_KEY)
- Google Notícias: manchetes do Brasil e por tema
- Wikipédia em português: artigos mais lidos do dia anterior
- Apple Music e Apple Podcasts: mais tocados no Brasil
- Netflix Top 10: filmes e séries mais vistos no Brasil na semana
- Mercado Livre: mais buscados (precisa de ML_CLIENT_ID e ML_CLIENT_SECRET)
- Twitch: jogos e lives mais vistos em português (precisa de TWITCH_CLIENT_ID e TWITCH_CLIENT_SECRET)

Cada fonte é independente: se uma falhar, o painel mantém o último dado bom dela.
Só usa a biblioteca padrão do Python.
"""

import csv
import email.utils
import io
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

UFS = {
    "BR": "Brasil", "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas",
    "BA": "Bahia", "CE": "Ceará", "DF": "Distrito Federal", "ES": "Espírito Santo",
    "GO": "Goiás", "MA": "Maranhão", "MT": "Mato Grosso", "MS": "Mato Grosso do Sul",
    "MG": "Minas Gerais", "PA": "Pará", "PB": "Paraíba", "PR": "Paraná",
    "PE": "Pernambuco", "PI": "Piauí", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul", "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina",
    "SP": "São Paulo", "SE": "Sergipe", "TO": "Tocantins",
}
UA = "Mozilla/5.0 (painel tendencias-brasil; github.com/lealleao/tendencias-brasil)"
AGORA = datetime.now(timezone.utc)


# ---------- utilidades ----------

def baixar(url, headers=None, data=None, timeout=30):
    h = {"User-Agent": UA}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h, data=data)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def baixar_json(url, headers=None, data=None):
    return json.loads(baixar(url, headers, data))


def tag(el):
    return el.tag.split("}")[-1]


def filho(el, nome):
    for c in el:
        if tag(c) == nome:
            return (c.text or "").strip()
    return ""


def iso(data_rss):
    try:
        return email.utils.parsedate_to_datetime(data_rss).astimezone(timezone.utc).isoformat()
    except Exception:
        return None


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


def idade_horas(fonte):
    """Horas desde a última coleta boa de uma fonte (para não baixar à toa o que muda pouco)."""
    try:
        return (AGORA - datetime.fromisoformat(fonte["em"])).total_seconds() / 3600
    except Exception:
        return 1e9


# ---------- Google Trends ----------

def tendencias(uf):
    geo = "BR" if uf == "BR" else f"BR-{uf}"
    raiz = ET.fromstring(baixar(f"https://trends.google.com/trending/rss?geo={geo}"))
    itens = []
    for it in raiz.iter():
        if tag(it) != "item":
            continue
        noticias = [{
            "titulo": filho(n, "news_item_title"),
            "fonte": filho(n, "news_item_source"),
            "url": filho(n, "news_item_url"),
        } for n in it if tag(n) == "news_item"]
        itens.append({
            "termo": filho(it, "title"),
            "trafego": filho(it, "approx_traffic"),
            "volume": trafego(filho(it, "approx_traffic")),
            "quando": iso(filho(it, "pubDate")),
            "noticias": noticias[:3],
        })
    return itens


# ---------- YouTube ----------

def youtube():
    chave = os.environ.get("YT_API_KEY", "").strip()
    if not chave:
        return None
    q = urllib.parse.urlencode({
        "part": "snippet,statistics", "chart": "mostPopular",
        "regionCode": "BR", "maxResults": 25, "key": chave,
    })
    dados = baixar_json(f"https://www.googleapis.com/youtube/v3/videos?{q}")
    return [{
        "id": v["id"],
        "titulo": v["snippet"]["title"],
        "canal": v["snippet"]["channelTitle"],
        "views": int(v.get("statistics", {}).get("viewCount", 0)),
        "publicado": v["snippet"]["publishedAt"],
    } for v in dados.get("items", [])]


# ---------- Google Notícias ----------

TEMAS = {
    "destaques": None,
    "esportes": "SPORTS",
    "entretenimento": "ENTERTAINMENT",
    "economia": "BUSINESS",
    "tecnologia": "TECHNOLOGY",
}


def noticias():
    base = "hl=pt-BR&gl=BR&ceid=BR:pt-419"
    saida = {}
    for nome, tema in TEMAS.items():
        url = (f"https://news.google.com/rss?{base}" if tema is None
               else f"https://news.google.com/rss/headlines/section/topic/{tema}?{base}")
        raiz = ET.fromstring(baixar(url))
        itens = []
        for it in raiz.iter():
            if tag(it) != "item":
                continue
            titulo, fonte = filho(it, "title"), filho(it, "source")
            if fonte and titulo.endswith(" - " + fonte):
                titulo = titulo[: -len(fonte) - 3]
            itens.append({"titulo": titulo, "fonte": fonte, "url": filho(it, "link"),
                          "quando": iso(filho(it, "pubDate"))})
            if len(itens) >= 12:
                break
        saida[nome] = itens
        time.sleep(1)
    return saida


# ---------- Wikipédia ----------

IGNORAR_WIKI = ("Especial:", "Special:", "Wikipédia:", "Ajuda:", "Portal:", "Ficheiro:",
                "Arquivo:", "Categoria:", "Predefinição:", "Usuário:", "Utilizador:")


def wikipedia():
    for dias in (1, 2, 3):
        d = AGORA - timedelta(days=dias)
        url = ("https://wikimedia.org/api/rest_v1/metrics/pageviews/top/pt.wikipedia/"
               f"all-access/{d:%Y/%m/%d}")
        try:
            dados = baixar_json(url)
        except Exception:
            continue
        artigos = []
        for a in dados["items"][0]["articles"]:
            nome = a["article"]
            if nome in ("Wikipédia:Página_principal", "-", "Main_Page") or nome.startswith(IGNORAR_WIKI):
                continue
            artigos.append({
                "titulo": nome.replace("_", " "),
                "views": a["views"],
                "url": "https://pt.wikipedia.org/wiki/" + urllib.parse.quote(nome),
            })
            if len(artigos) >= 20:
                break
        return {"dia": f"{d:%Y-%m-%d}", "artigos": artigos}
    raise RuntimeError("sem dados dos últimos 3 dias")


# ---------- Apple Music e Apple Podcasts ----------

def apple(caminho):
    for host in ("rss.marketingtools.apple.com", "rss.applemarketingtools.com"):
        try:
            feed = baixar_json(f"https://{host}/api/v2/br/{caminho}")["feed"]
            break
        except Exception:
            feed = None
    if not feed:
        raise RuntimeError("feed da Apple indisponível")
    return [{
        "nome": r["name"],
        "artista": r.get("artistName", ""),
        "url": r.get("url", ""),
        "capa": r.get("artworkUrl100", "").replace("100x100", "200x200"),
    } for r in feed.get("results", [])[:20]]


# ---------- Netflix Top 10 ----------

def netflix():
    bruto = baixar("https://www.netflix.com/tudum/top10/data/all-weeks-countries.tsv", timeout=120)
    linhas = [l for l in csv.DictReader(io.StringIO(bruto.decode("utf-8")), delimiter="\t")
              if l.get("country_iso2") == "BR"]
    if not linhas:
        raise RuntimeError("sem linhas do Brasil")
    semana = max(l["week"] for l in linhas)
    saida = {"semana": semana, "filmes": [], "series": []}
    for l in sorted((l for l in linhas if l["week"] == semana), key=lambda l: int(l["weekly_rank"])):
        item = {
            "posicao": int(l["weekly_rank"]),
            "titulo": l["show_title"],
            "temporada": l.get("season_title") or "",
            "semanas": int(l.get("cumulative_weeks_in_top_10") or 0),
        }
        (saida["filmes"] if l["category"].lower().startswith("film") else saida["series"]).append(item)
    return saida


# ---------- Mercado Livre ----------
# Lê a página pública tendencias.mercadolivre.com.br, que traz as listas
# "mais cresceram", "mais desejados" e "mais populares" dentro do código da página.
# Não precisa de chave. Se a página mudar, tenta a API oficial (ML_CLIENT_ID/ML_CLIENT_SECRET).

LISTAS_ML = {"most_growth": "cresceram", "most_desired": "desejados", "most_popular": "populares"}


def _ml_link(termo):
    return "https://lista.mercadolivre.com.br/" + urllib.parse.quote(re.sub(r"\s+", "-", termo.strip()))


def mercado_livre():
    html = baixar("https://tendencias.mercadolivre.com.br/",
                  headers={"Accept": "text/html", "Accept-Language": "pt-BR,pt;q=0.9"}).decode("utf-8", "replace")
    html = html.replace('\\"', '"')
    saida = {}
    for chave, nome in LISTAS_ML.items():
        m = re.search(r'"%s"\s*:\s*(\[.*?\])' % chave, html, re.S)
        if not m:
            continue
        try:
            itens = json.loads(m.group(1))
        except ValueError:
            continue
        termos = [i["keyword"] for i in itens if isinstance(i, dict) and i.get("keyword")]
        saida[nome] = [{"termo": t, "url": _ml_link(t)} for t in termos[:20]]
    if saida:
        return saida
    return mercado_livre_api()


def mercado_livre_api():
    cid = os.environ.get("ML_CLIENT_ID", "").strip()
    seg = os.environ.get("ML_CLIENT_SECRET", "").strip()
    if not (cid and seg):
        raise RuntimeError("página de tendências sem listas e sem chave da API")
    corpo = urllib.parse.urlencode({"grant_type": "client_credentials",
                                    "client_id": cid, "client_secret": seg}).encode()
    token = baixar_json("https://api.mercadolibre.com/oauth/token", data=corpo,
                        headers={"Content-Type": "application/x-www-form-urlencoded",
                                 "Accept": "application/json"})["access_token"]
    dados = baixar_json("https://api.mercadolibre.com/trends/MLB",
                        headers={"Authorization": f"Bearer {token}"})
    return {"populares": [{"termo": d["keyword"], "url": d.get("url") or _ml_link(d["keyword"])} for d in dados[:20]]}


# ---------- Twitch ----------

def twitch():
    cid = os.environ.get("TWITCH_CLIENT_ID", "").strip()
    seg = os.environ.get("TWITCH_CLIENT_SECRET", "").strip()
    if not (cid and seg):
        return None
    corpo = urllib.parse.urlencode({"client_id": cid, "client_secret": seg,
                                    "grant_type": "client_credentials"}).encode()
    token = baixar_json("https://id.twitch.tv/oauth2/token", data=corpo)["access_token"]
    cab = {"Client-Id": cid, "Authorization": f"Bearer {token}"}
    lives = baixar_json("https://api.twitch.tv/helix/streams?language=pt&first=100", headers=cab)["data"]
    jogos = {}
    for s in lives:
        j = s.get("game_name") or "Sem categoria"
        jogos.setdefault(j, {"jogo": j, "espectadores": 0, "lives": 0})
        jogos[j]["espectadores"] += s["viewer_count"]
        jogos[j]["lives"] += 1
    return {
        "jogos": sorted(jogos.values(), key=lambda x: -x["espectadores"])[:12],
        "lives": [{
            "canal": s["user_name"], "login": s["user_login"], "titulo": s["title"],
            "jogo": s.get("game_name", ""), "espectadores": s["viewer_count"],
            "capa": s["thumbnail_url"].replace("{width}", "440").replace("{height}", "248"),
        } for s in lives[:15]],
    }


# ---------- Clima nas capitais (Open-Meteo, sem chave) ----------

CAPITAIS = {
    "AC": ("Rio Branco", -9.97, -67.81), "AL": ("Maceió", -9.67, -35.74), "AP": ("Macapá", 0.03, -51.07),
    "AM": ("Manaus", -3.12, -60.02), "BA": ("Salvador", -12.97, -38.50), "CE": ("Fortaleza", -3.73, -38.53),
    "DF": ("Brasília", -15.79, -47.88), "ES": ("Vitória", -20.32, -40.34), "GO": ("Goiânia", -16.69, -49.26),
    "MA": ("São Luís", -2.53, -44.30), "MT": ("Cuiabá", -15.60, -56.10), "MS": ("Campo Grande", -20.47, -54.62),
    "MG": ("Belo Horizonte", -19.92, -43.94), "PA": ("Belém", -1.46, -48.49), "PB": ("João Pessoa", -7.12, -34.86),
    "PR": ("Curitiba", -25.43, -49.27), "PE": ("Recife", -8.05, -34.88), "PI": ("Teresina", -5.09, -42.80),
    "RJ": ("Rio de Janeiro", -22.91, -43.17), "RN": ("Natal", -5.79, -35.21), "RS": ("Porto Alegre", -30.03, -51.23),
    "RO": ("Porto Velho", -8.76, -63.90), "RR": ("Boa Vista", 2.82, -60.67), "SC": ("Florianópolis", -27.60, -48.55),
    "SP": ("São Paulo", -23.55, -46.63), "SE": ("Aracaju", -10.91, -37.07), "TO": ("Palmas", -10.18, -48.33),
}


def clima():
    ufs = list(CAPITAIS)
    q = urllib.parse.urlencode({
        "latitude": ",".join(str(CAPITAIS[u][1]) for u in ufs),
        "longitude": ",".join(str(CAPITAIS[u][2]) for u in ufs),
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code,is_day",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": "auto", "forecast_days": 3,
    })
    dados = baixar_json(f"https://api.open-meteo.com/v1/forecast?{q}")
    if isinstance(dados, dict):
        dados = [dados]
    return {uf: {"cidade": CAPITAIS[uf][0], "atual": d.get("current"), "diario": d.get("daily")}
            for uf, d in zip(ufs, dados)}


# ---------- principal ----------

def main():
    destino = os.path.join(os.path.dirname(__file__), "..", "data", "trends.json")
    try:
        with open(destino, encoding="utf-8") as f:
            anterior = json.load(f)
    except Exception:
        anterior = {}
    fontes_ant = anterior.get("fontes", {})
    erros = []

    # Google Trends por estado
    estados = {}
    for uf in UFS:
        try:
            estados[uf] = tendencias(uf)
        except Exception as e:
            erros.append(f"{uf}: {e}")
            estados[uf] = anterior.get("estados", {}).get(uf, [])
        time.sleep(1.5)

    # Demais fontes: (nome, função, de quantas em quantas horas buscar de novo)
    plano = [
        ("youtube", youtube, 0),
        ("noticias", noticias, 0),
        ("wikipedia", wikipedia, 3),
        ("musica", lambda: apple("music/most-played/25/songs.json"), 3),
        ("podcasts", lambda: apple("podcasts/top/25/podcasts.json"), 3),
        ("netflix", netflix, 12),
        ("mercadolivre", mercado_livre, 6),
        ("twitch", twitch, 0),
        ("clima", clima, 0),
    ]
    fontes = {}
    for nome, func, intervalo in plano:
        velho = fontes_ant.get(nome)
        if velho and velho.get("dados") is not None and idade_horas(velho) < intervalo:
            fontes[nome] = velho
            continue
        try:
            dados = func()
            fontes[nome] = {"em": AGORA.isoformat(timespec="seconds"), "dados": dados}
        except Exception as e:
            erros.append(f"{nome}: {e}")
            fontes[nome] = velho or {"em": None, "dados": None}

    saida = {
        "atualizado": AGORA.isoformat(timespec="seconds"),
        "nomes": UFS,
        "estados": estados,
        "youtube": fontes["youtube"]["dados"],  # mantido no topo por compatibilidade
        "fontes": fontes,
        "erros": erros,
    }
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, indent=1)
    resumo = {k: (None if v["dados"] is None else "ok") for k, v in fontes.items()}
    print(f"Tendências: {sum(len(v) for v in estados.values())} | fontes: {resumo} | erros: {erros}")


if __name__ == "__main__":
    main()
