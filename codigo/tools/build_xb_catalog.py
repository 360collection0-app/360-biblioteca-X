#!/usr/bin/env python3
"""Gera assets/xb.js: catalogo do Xbox classico (original) da v1.7.

Fontes publicas (so nomes/metadados; nenhum link de download de jogo):
  - Titulos + nome exato da capa: repo libretro-thumbnails/Microsoft_-_Xbox,
    pasta Named_Boxarts (lista de arquivos em /tmp/xb/boxarts.txt, obtida da
    arvore do repo; deduplicado por jogo preferindo USA > Europe > Japan e
    descartando beta/bonus disc).
  - Ano (primeiro lancamento): Wikipedia, "List of Xbox games"
    (wikitext em /tmp/xb/wiki.json), casado por titulo normalizado.
  - Genero: Wikidata (jogos de Xbox, Q132020, propriedade genero;
    /tmp/xb/genres.json), mapeado para os indices de window.GENRES.

Formato: window.XB_CATALOG = [[titulo, generoIdx, ano, capa], ...]
  capa: nome EXATO do arquivo no libretro-thumbnails, SEM ".png".
        "" significa capa == titulo + " (USA)".
URL da capa (sob demanda, com cache no app):
  window.XB_COVER_BASE + encodeURIComponent(capa || titulo + " (USA)") + ".png"
"""
import json
import re
import unicodedata
from collections import defaultdict

ROMAN = {"ii": "2", "iii": "3", "iv": "4", "vi": "6", "vii": "7",
         "viii": "8", "ix": "9", "xi": "11", "xii": "12", "xiii": "13"}


def norm(s):
    s = unicodedata.normalize("NFD", str(s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("&", " and ").replace("'", "").replace("’", "")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return " ".join(ROMAN.get(t, t) for t in s.split(" "))


def norm_key(s):
    n = re.sub(r"^(the|a|an) ", "", norm(s))
    return re.sub(r"\b(\w{3,}) s\b", r"\1s", n)


# ---------- titulos/capas do libretro ----------
names = []
for line in open("/tmp/xb/boxarts.txt", encoding="utf-8"):
    line = line.strip()
    if line.startswith("Named_Boxarts/") and line.endswith(".png"):
        names.append(line[len("Named_Boxarts/"):-4])

# nome regional alternativo do mesmo jogo -> nome principal
ALIASES = {"Halo": "Halo - Combat Evolved"}


def base_title(name):
    t = name
    while True:
        m = re.sub(r"\s*\([^)]*\)\s*$", "", t).strip()
        if m == t:
            return ALIASES.get(t, t)
        t = m


def cover_rank(name):
    """menor = melhor capa pra representar o jogo"""
    if re.search(r"\((USA)\)$", name):
        tier = 0
    elif "(USA" in name:
        tier = 1
    elif "(Europe" in name:
        tier = 2
    elif "(Japan" in name:
        tier = 3
    else:
        tier = 4
    return (tier, len(name))


by_title = {}
for n in names:
    if re.search(r"\(([^)]*(Alpha|Beta|Bonus Disc|Demo|Taikenban)[^)]*)\)", n):
        continue
    t = base_title(n)
    if t not in by_title or cover_rank(n) < cover_rank(by_title[t]):
        by_title[t] = n

titles = sorted(by_title, key=lambda t: norm(t))

# ---------- ano da Wikipedia ----------
wt = json.load(open("/tmp/xb/wiki.json", encoding="utf-8"))["parse"]["wikitext"]
years = {}
for row in wt.split("|-"):
    m = re.search(r"!scope=row \|[^\n]*?\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", row)
    if not m:
        continue
    disp = (m.group(2) or m.group(1)).strip()
    ys = [int(y) for y in re.findall(r"\{\{dts\|(\d{4})", row)]
    if not ys:
        continue
    for cand in (disp, m.group(1)):
        k = norm_key(cand)
        if k not in years or min(ys) < years[k]:
            years[k] = min(ys)


def find_year(title):
    cands = [title, title.replace(" - ", ": "), title.split(" - ")[0]]
    for c in cands:
        if norm_key(c) in years:
            return years[norm_key(c)]
    return 0


# ---------- genero do Wikidata ----------
GENRE_MAP = [
    (r"first-person shooter|third-person shooter|shooter|light gun", 1),
    (r"role-playing|action rpg|roguelike|dungeon crawler", 2),
    (r"racing|kart", 3),
    (r"fighting|beat 'em up|hack and slash|brawler", 5),
    (r"platform", 6),
    (r"puzzle", 7),
    (r"strategy|tactical|tower defense", 8),
    (r"music|rhythm|dancing|karaoke", 10),
    (r"sport|football|basketball|baseball|hockey|golf|tennis|boxing|wrestling|skateboard|snowboard|surfing|fishing|bowling|pool|billiard|darts|racing simulation", 4),
    (r"party|family|virtual pet|life simulation|simulation", 9),
    (r"survival horror|action-adventure|action|adventure|stealth|open world|metroidvania|sandbox|vehicular combat|flight|space combat|rail shooter", 0),
]
genre_by_key = {}
for b in json.load(open("/tmp/xb/genres.json", encoding="utf-8"))["results"]["bindings"]:
    label = b["gameLabel"]["value"]
    g = b["genreLabel"]["value"].lower()
    idx = None
    for pat, i in GENRE_MAP:
        if re.search(pat, g):
            idx = i
            break
    if idx is None:
        continue
    k = norm_key(label)
    # genero especifico vence o generico (0 = Acao e aventura)
    if k not in genre_by_key or (genre_by_key[k] == 0 and idx != 0):
        genre_by_key[k] = idx


def find_genre(title):
    for c in (title, title.replace(" - ", ": "), title.split(" - ")[0]):
        if norm_key(c) in genre_by_key:
            return genre_by_key[norm_key(c)]
    return 16


def display_title(t):
    # libretro troca "&" por "_" no nome do arquivo; e "Jogo, The - Sub"
    # vira "The Jogo: Sub" pra exibir direito (a capa segue com nome exato)
    d = t.replace(" _ ", " & ")
    m = re.match(r"^(.+), The - (.+)$", d)
    if m:
        return "The " + m.group(1) + ": " + m.group(2)
    m = re.match(r"^(.+), The$", d)
    if m:
        return "The " + m.group(1)
    return d


LOOKUP_ALIASES = {"JSRF - Jet Set Radio Future": "Jet Set Radio Future"}


catalog = []
for t in titles:
    cover = by_title[t]
    disp = display_title(t)
    look = LOOKUP_ALIASES.get(disp, disp)
    catalog.append([disp, find_genre(look), find_year(look),
                    "" if cover == disp + " (USA)" else cover])

header = """// Colecao 360 v1.7 - catalogo Xbox classico (so metadados; nenhum link de download de jogo)
// Gerado em 2026-12-20 a partir de fontes publicas:
//   - Titulos + nome exato da capa: repo libretro-thumbnails/Microsoft_-_Xbox,
//     pasta Named_Boxarts (1273 arquivos .png, deduplicado por jogo
//     preferindo USA > Europe > Japan e descartando beta/bonus disc).
//   - Ano (primeiro lancamento): Wikipedia, "List of Xbox games",
//     casado por titulo normalizado.
//   - Genero: Wikidata (jogos de Xbox, propriedade genero), mapeado para
//     os indices de window.GENRES do catalog.js.
// Formato: window.XB_CATALOG = [[titulo, generoIdx, ano, capa], ...] ordenado por titulo.
//   titulo    : nome de exibicao, sem sufixo de regiao/disco.
//   generoIdx : indice em window.GENRES (catalog.js); 16 = sem genero conhecido.
//   ano       : ano do primeiro lancamento; 0 = desconhecido.
//   capa      : nome EXATO do arquivo de capa no libretro-thumbnails, SEM ".png".
//               "" significa capa == titulo + " (USA)".
// URL da capa (sob demanda, com cache no app; as dos populares vem embutidas):
//   window.XB_COVER_BASE + encodeURIComponent(capa || titulo + " (USA)") + ".png"
// Limitacoes: ano/genero so onde houve casamento de titulo normalizado com a
// fonte (resto = 0/16). Jogos com nome bem diferente por regiao podem aparecer
// como entradas separadas (ex.: nome japones e nome americano do mesmo jogo).
window.XB_COVER_BASE="https://raw.githubusercontent.com/libretro-thumbnails/Microsoft_-_Xbox/master/Named_Boxarts/";
window.XB_CATALOG="""

out = header + json.dumps(catalog, ensure_ascii=False, separators=(",", ":")) + ";\n"
with open("assets/xb.js", "w", encoding="utf-8") as f:
    f.write(out)

with_year = sum(1 for c in catalog if c[2])
with_genre = sum(1 for c in catalog if c[1] != 16)
print(f"jogos: {len(catalog)}  com ano: {with_year} ({with_year*100//len(catalog)}%)"
      f"  com genero: {with_genre} ({with_genre*100//len(catalog)}%)")
print("xb.js bytes:", len(out.encode("utf-8")))
