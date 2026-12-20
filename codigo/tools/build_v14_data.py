#!/usr/bin/env python3
"""Gera os dados ricos embutidos da v1.4 do Coleção 360:

- assets/meta.js     : dev/pub/data/nota/tipo/flags/jogadores, alinhado por
                       índice com window.CATALOG (assets/catalog.js).
- assets/synopses.js : sinopses offline da Wikipédia (CC BY-SA), chave =
                       índice no CATALOG.

Fontes locais (data/): x360db-games.json, unity-titles.json.
Fontes remotas (só com flag, resultado vai pra cache em data/):
  --fetch-wikidata : SPARQL na Wikidata (CC0), modos de jogo (P404) e
                     nº de jogadores (P1104) de jogos de Xbox 360 (P400=Q48263).
                     No máximo 2 tentativas espaçadas (rate limit agressivo).
                     Bruto salvo em data/wikidata-modes.json.
  --fetch-synopses : API MediaWiki da Wikipédia (pt, depois en), em lotes de
                     até 50 títulos. Cache resumível em data/synopses-cache.json
                     (normKey -> [texto, "pt"|"en"] ou null).

Sem flags, roda 100% offline a partir de data/ + caches já baixados.
Nenhuma descrição de loja/marketplace é usada.
"""
import argparse
import datetime
import gzip
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DATA = os.path.join(ROOT, 'data')
ASSETS = os.path.join(ROOT, 'assets')
UA = 'Colecao360/1.4 (app Android de colecao de jogos de Xbox 360; uso pessoal, lotes pequenos)'
WIKIDATA_CACHE = os.path.join(DATA, 'wikidata-modes.json')
SYNOPSES_CACHE = os.path.join(DATA, 'synopses-cache.json')

META_TYPES = ["", "Xbox 360", "XBLA", "Indie", "Xbox clássico", "Homebrew/port"]
UNITY_TYPE = {'360': 1, 'XBLA': 2, 'Xbox1': 4, 'HomeBrew': 5}

# flagsExtra
F_KINECT, F_COOP, F_MULTI, F_SPLIT, F_SINGLE = 1, 2, 4, 8, 16


# ---------------------------------------------------------------- normalização
# Mesma normalização do app / de tools/build_catalog.py.
def norm(s):
    s = unicodedata.normalize('NFD', s or '')
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn')
    s = s.lower().replace('&', ' and ').replace("'", '').replace('’', '')
    s = re.sub(r"[^a-z0-9 ]+", ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s


def norm_key(s):
    n = norm(s)
    n = re.sub(r'^(the|a|an) ', '', n)
    n = re.sub(r'\b(\w{3,}) s\b', r'\1s', n)  # assassin-s-creed -> assassins creed
    return n


# ------------------------------------------------------------------ catálogo
def load_catalog():
    src = open(os.path.join(ASSETS, 'catalog.js'), encoding='utf-8').read()
    genres = json.loads(re.search(r'window\.GENRES=(\[.*?\]);', src, re.S).group(1))
    catalog = json.loads(re.search(r'window\.CATALOG=(\[.*\]);?\s*$', src, re.S).group(1))
    return genres, catalog


def load_json(name):
    with open(os.path.join(DATA, name), encoding='utf-8') as f:
        return json.load(f)


def index_by_id_and_title(items, id_field, title_field):
    """(por TitleID maiúsculo, por normKey do título). Em duplicata de título,
    fica o item com mais campos preenchidos."""
    by_id, by_title = {}, {}
    for it in items:
        tid = (it.get(id_field) or '').strip().upper()
        if tid and tid != '00000000':
            by_id.setdefault(tid, it)
        key = norm_key(it.get(title_field) or '')
        if key:
            cur = by_title.get(key)
            if cur is None or sum(1 for v in it.values() if v) > sum(1 for v in cur.values() if v):
                by_title[key] = it
    return by_id, by_title


def match(by_id, by_title, tid, title):
    if tid and tid.upper() in by_id:
        return by_id[tid.upper()]
    return by_title.get(norm_key(title))


# ------------------------------------------------------------------- wikidata
WIKIDATA_QUERY = """
SELECT ?item ?itemLabel (MAX(?players_) AS ?players)
       (GROUP_CONCAT(DISTINCT ?modeLabel; separator="|") AS ?modes)
WHERE {
  ?item wdt:P400 wd:Q48263.
  ?item rdfs:label ?itemLabel. FILTER(LANG(?itemLabel) = "en")
  OPTIONAL { ?item wdt:P1104 ?players_. }
  OPTIONAL {
    ?item wdt:P404 ?mode.
    ?mode rdfs:label ?modeLabel. FILTER(LANG(?modeLabel) = "en")
  }
}
GROUP BY ?item ?itemLabel
""".strip()


def http_get_json(url, timeout=120):
    req = urllib.request.Request(url, headers={
        'User-Agent': UA,
        'Accept': 'application/json',
        'Accept-Encoding': 'gzip',
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        if resp.headers.get('Content-Encoding') == 'gzip':
            raw = gzip.decompress(raw)
        return json.loads(raw.decode('utf-8'))


def fetch_wikidata():
    """UMA query agregada, no máximo 2 tentativas espaçadas. Salva o bruto."""
    url = 'https://query.wikidata.org/sparql?' + urllib.parse.urlencode(
        {'query': WIKIDATA_QUERY, 'format': 'json'})
    for attempt in (1, 2):
        try:
            print(f'[wikidata] tentativa {attempt}/2 ...', flush=True)
            data = http_get_json(url, timeout=180)
            with open(WIKIDATA_CACHE, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False)
            n = len(data.get('results', {}).get('bindings', []))
            print(f'[wikidata] ok: {n} itens -> {WIKIDATA_CACHE}')
            return True
        except urllib.error.HTTPError as e:
            print(f'[wikidata] HTTP {e.code} na tentativa {attempt}', file=sys.stderr)
            if attempt == 1:
                wait = 70
                try:
                    wait = max(wait, int(e.headers.get('Retry-After') or 0))
                except (TypeError, ValueError):
                    pass
                print(f'[wikidata] aguardando {wait}s antes da 2ª tentativa...', flush=True)
                time.sleep(wait)
        except Exception as e:  # timeout, rede, JSON quebrado
            print(f'[wikidata] erro na tentativa {attempt}: {e!r}', file=sys.stderr)
            if attempt == 1:
                time.sleep(70)
    print('[wikidata] falhou nas 2 tentativas; seguindo sem modos/jogadores.',
          file=sys.stderr)
    return False


def mode_flags(label):
    """Label (en) de P404 -> bits de flagsExtra."""
    l = label.lower()
    flags = 0
    if 'single' in l:
        flags |= F_SINGLE
    if 'cooperat' in l or 'co-operat' in l or 'co-op' in l:
        flags |= F_COOP | F_MULTI  # cooperativo é, por definição, multijogador
    if 'split' in l:  # "split-screen", "shared/splitscreen multiplayer"
        flags |= F_SPLIT | F_MULTI  # tela dividida idem
    if 'multiplayer' in l or 'multi-player' in l or 'player versus player' in l:
        flags |= F_MULTI
    return flags


def load_wikidata():
    """normKey(label) -> (flagsExtra de modos, jogadoresMax). {} sem cache."""
    if not os.path.exists(WIKIDATA_CACHE):
        return {}
    try:
        raw = load_json(os.path.basename(WIKIDATA_CACHE))
        bindings = raw['results']['bindings']
    except Exception as e:
        print(f'[wikidata] cache ilegível ({e!r}); ignorando.', file=sys.stderr)
        return {}
    out = {}
    for b in bindings:
        label = (b.get('itemLabel') or {}).get('value') or ''
        key = norm_key(label)
        if not key:
            continue
        flags = 0
        for mode in ((b.get('modes') or {}).get('value') or '').split('|'):
            if mode.strip():
                flags |= mode_flags(mode.strip())
        players = 0
        pv = (b.get('players') or {}).get('value')
        if pv:
            try:
                players = int(float(pv))
            except ValueError:
                players = 0
        if key in out:  # mesmo título em itens distintos: funde
            of, op = out[key]
            out[key] = (of | flags, max(op, players))
        else:
            out[key] = (flags, players)
    return out


# ----------------------------------------------------------------------- meta
def clean_name(s):
    s = re.sub(r'\s+', ' ', (s or '')).strip()
    s = re.sub(r'\s*©.*$', '', s).strip()  # "Electronic Arts Inc. © 2010 ..."
    if s.lower() in ('', 'n/a', 'unknown', 'none', '-', 'tba'):
        return ''
    return s


def parse_rating(v):
    """user_rating -> nota x10 (0..50); 0 = sem nota."""
    s = str(v or '').strip()
    if not s:
        return 0
    if s.endswith('%'):  # caso único na base: "65%" -> escala de 5 estrelas
        try:
            return max(0, min(50, int(float(s[:-1]) / 2 + 0.5)))
        except ValueError:
            return 0
    try:
        r = float(s)
    except ValueError:
        return 0
    if r <= 0:
        return 0
    return max(0, min(50, int(r * 10 + 0.5)))


def parse_release(v, catalog_year):
    """Data completa só se o ano bater com o do catálogo (ou catálogo sem ano):
    a base às vezes traz a data do relançamento digital."""
    s = str(v or '').strip()
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', s):
        return ''
    try:
        d = datetime.date.fromisoformat(s)
    except ValueError:
        return ''
    if not (1990 <= d.year <= 2030):
        return ''
    if catalog_year and d.year != catalog_year:
        return ''
    return s


def build_meta(genres, catalog, x360, unity, wikidata):
    x_by_id, x_by_title = index_by_id_and_title(x360, 'id', 'title')
    u_by_id, u_by_title = index_by_id_and_title(unity, 'TitleID', 'Name')
    kinect_genre_idx = genres.index('Kinect') if 'Kinect' in genres else -1

    devs, pubs = [], []
    dev_idx, pub_idx = {}, {}

    def intern(table, lst, name):
        if not name:
            return -1
        if name not in table:
            table[name] = len(lst)
            lst.append(name)
        return table[name]

    meta = []
    for title, genre_idx, year, tid, _pop, flags, _cover in catalog:
        x = match(x_by_id, x_by_title, tid, title) or {}
        u = match(u_by_id, u_by_title, tid, title) or {}

        dev = intern(dev_idx, devs, clean_name(x.get('developer')))
        pub = intern(pub_idx, pubs, clean_name(x.get('publisher')))
        date = parse_release(x.get('release_date'), year)
        rating = parse_rating(x.get('user_rating'))

        tipo = UNITY_TYPE.get((u.get('TitleType') or '').strip(), 0)
        if not tipo:
            prefix = (tid or '')[:4].upper()
            if prefix == '5841':
                tipo = 2  # XBLA
            elif prefix == '5855':
                tipo = 3  # Indie
            elif flags & 8:
                tipo = 5  # homebrew/port marcado no catálogo

        extra = 0
        x_genres = [str(g).strip().lower() for g in (x.get('genre') or [])]
        if ('kinect' in x_genres or genre_idx == kinect_genre_idx
                or re.search(r'\bkinect\b', norm(title))):
            extra |= F_KINECT

        wd_flags, players = wikidata.get(norm_key(title), (0, 0))
        extra |= wd_flags

        meta.append([dev, pub, date, rating, tipo, extra, players])
    return devs, pubs, meta


def write_meta(devs, pubs, meta):
    path = os.path.join(ASSETS, 'meta.js')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('window.META_DEVS=' + json.dumps(devs, ensure_ascii=False,
                                                  separators=(',', ':')) + ';\n')
        f.write('window.META_PUBS=' + json.dumps(pubs, ensure_ascii=False,
                                                  separators=(',', ':')) + ';\n')
        f.write('window.META_TYPES=' + json.dumps(META_TYPES, ensure_ascii=False,
                                                   separators=(',', ':')) + ';\n')
        f.write('window.META=' + json.dumps(meta, ensure_ascii=False,
                                             separators=(',', ':')) + ';\n')
    return path


# ------------------------------------------------------------------- sinopses
FRANCHISES = [
    'halo', 'gears of war', 'forza', 'grand theft auto', 'red dead',
    'assassins creed', 'call of duty', 'battlefield', 'fable',
    'elder scrolls', 'fallout', 'mass effect', 'batman arkham', 'bioshock',
    'portal', 'left 4 dead', 'minecraft', 'resident evil', 'dead space',
    'alan wake', 'dark souls', 'borderlands', 'far cry', 'tomb raider',
    'metal gear', 'bayonetta', 'devil may cry', 'ninja gaiden', 'sonic',
    'burnout', 'need for speed', 'fifa', 'pro evolution soccer', 'pes ',
    'ufc', 'wwe', 'mortal kombat', 'injustice', 'street fighter', 'tekken',
    'soulcalibur', 'dragon ball', 'naruto', 'lego', 'castlevania',
    'darksiders', 'just cause', 'sleeping dogs', 'mafia', 'max payne',
    'dishonored', 'deus ex', 'hitman', 'splinter cell', 'ghost recon',
    'rainbow six', 'dead rising', 'crackdown', 'saints row', 'prototype',
    'guitar hero', 'rock band', 'dance central', 'terraria',
    'castle crashers', 'limbo', 'braid', 'super meat boy', 'trials',
    'geometry wars', 'walking dead', 'wolfenstein', 'destiny', 'titanfall',
    'watch dogs', 'alien isolation', 'evil within', 'south park',
    'final fantasy', 'lost odyssey', 'blue dragon', 'tales of',
    'star ocean', 'kinect', 'just dance', 'skate', 'tony hawk', 'dirt',
    'grid', 'f1 ', 'motogp', 'nba', 'nfl', 'mlb', 'nhl', 'pga',
    'the sims', 'simcity', 'civilization', 'xcom', 'command and conquer',
    'age of empires', 'doom', 'quake', 'duke nukem', 'half life',
    'team fortress', 'counter strike', 'payday', 'dungeon siege',
    'kingdoms of amalur', 'dragon age', 'the witcher', 'two worlds',
    'sacred', 'divinity', 'torchlight', 'diablo', 'dead island',
    'dying light', 'metro', 'stalker', 'crysis', 'rage', 'brink',
    'homefront', 'medal of honor', 'sniper', 'army of two', 'kane and lynch',
    'vanquish', 'binary domain', 'spec ops', 'enslaved', 'heavenly sword',
    'darkness', 'condemned', 'fear', 'prey', 'timeshift', 'singularity',
    'bulletstorm', 'shadowrun', 'perfect dark', 'kameo', 'viva pinata',
    'banjo', 'conker', 'project gotham', 'test drive', 'midnight club',
    'split second', 'blur', 'ridge racer', 'sega rally', 'outrun',
    'virtua fighter', 'dead or alive', 'blazblue', 'guilty gear',
    'king of fighters', 'marvel vs capcom', 'super street fighter',
    'castlevania', 'mega man', 'bionic commando', 'strider', 'ducktales',
    'rayman', 'crash', 'spyro', 'skylanders', 'disney', 'pixar',
    'harry potter', 'lord of the rings', 'star wars', 'transformers',
    'spider man', 'x men', 'wolverine', 'iron man', 'thor', 'captain america',
    'green lantern', 'dc universe', 'marvel ultimate',
]


def rank_candidates(catalog, meta, wikidata_keys):
    """Índices representativos (1 por normKey) ordenados por relevância."""
    best = {}  # normKey -> índice representativo
    for i, row in enumerate(catalog):
        key = norm_key(row[0])
        if not key:
            continue
        cur = best.get(key)
        if cur is None:
            best[key] = i
            continue
        # representativo: popular > com ano > com TitleID > maior nota
        def rep_score(j):
            r = catalog[j]
            return (1 if r[4] > 0 else 0, 1 if r[2] else 0,
                    1 if r[3] else 0, meta[j][3])
        if rep_score(i) > rep_score(cur):
            best[key] = i

    def score(i):
        title, genre_idx, year, tid, pop, _flags, cover = catalog[i]
        rating, tipo = meta[i][3], meta[i][4]
        key = norm_key(title)
        s = 0.0
        if pop > 0:
            s += 10000 - pop  # populares primeiro, na ordem do ranking
        if key in wikidata_keys:
            s += 500  # tem item na Wikidata p/ Xbox 360: quase sempre tem artigo
        s += {1: 300, 2: 200, 4: 120, 0: 60, 5: 20, 3: -200}.get(tipo, 0)
        if year:
            s += 80
        if rating:
            s += rating  # 0..50
        if genre_idx != 16 and genre_idx != 15:  # gênero conhecido (≠ vazio/Outro)
            s += 15
        if cover:
            s += 10
        if any(key == f.strip() or key.startswith(f) for f in FRANCHISES):
            s += 60
        return s

    return sorted(best.values(), key=lambda i: (-score(i), catalog[i][0].lower()))


GAME_WORDS = ['video game', 'jogo eletronico', 'xbox', 'gameplay', 'tiro',
              'corrida', 'luta', 'plataforma', 'acao', 'aventura', 'rpg',
              'first person', 'third person']
STOP_TOKENS = {'the', 'a', 'an', 'of', 'and', 'for', 'to', 'in', 'on', 'de',
               'do', 'da', 'e', 'o', 'um', 'uma'}


def valid_extract(title, extract, is_disambiguation=False):
    """Validação anti-desambiguação (mesma regra do app)."""
    if is_disambiguation or not extract or len(extract.strip()) < 70:
        return False
    text_norm = norm(extract)
    if 'pode referir se' in text_norm or 'may refer to' in text_norm:
        return False
    head = text_norm[:220]
    if re.search(r'\b(e um filme|is an? [^.]{0,40}\bfilm\b|e uma serie|'
                 r'is an? [^.]{0,40}\btelevision series\b)', head) \
            and 'jogo' not in head and 'video game' not in head:
        return False
    if not any(re.search(r'\b' + re.escape(w) + r'\b', text_norm)
               for w in GAME_WORDS):
        return False
    tokens = [t for t in norm_key(title).split()
              if t not in STOP_TOKENS and (len(t) >= 3 or t.isdigit())]
    if not tokens:
        return False
    present = sum(1 for t in set(tokens)
                  if re.search(r'\b' + re.escape(t) + r'\b', text_norm))
    return present >= min(2, len(set(tokens)))


def clean_extract(extract, limit=650):
    text = re.sub(r'\[\d+\]', '', extract or '')
    text = re.sub(r'\s+', ' ', text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    # corta no último fim de frase que caiba
    m = list(re.finditer(r'[.!?…]["”\')\]]?\s', cut))
    if m and m[-1].start() > limit * 0.45:
        return cut[:m[-1].start() + 1].strip()
    return cut.rsplit(' ', 1)[0].rstrip(' ,;:') + '…'


ROMAN = {'ii', 'iii', 'iv', 'vi', 'vii', 'viii', 'ix', 'xi', 'xii', 'xiii',
         'xiv', 'xv', 'hd', '3d', '2d'}
SMALL_WORDS = {'of', 'the', 'and', 'a', 'an', 'in', 'on', 'for', 'to', 'vs'}


def title_variants(title):
    """Variantes p/ títulos do catálogo que não casam com o artigo:
    [limpo (caixa/apóstrofo), dois-pontos após a franquia, dois-pontos após
    2 palavras]. Só as diferentes do original, sem duplicar."""
    original = title.strip()
    v1 = re.sub(r'\s*\([^)]*\)\s*$', '', original).strip()  # "Jogo (Xbox 360)"
    letters = [c for c in v1 if c.isalpha()]
    shouting = letters and sum(c.isupper() for c in letters) / len(letters) > 0.6
    if shouting or v1 == v1.lower():
        words = []
        for i, w in enumerate(v1.split()):
            lw = w.lower().strip(':,')
            if any(c.isdigit() for c in w):
                words.append(w)
            elif lw in ROMAN:
                words.append(w.upper())
            elif i > 0 and lw in SMALL_WORDS:
                words.append(w.lower())
            else:
                words.append(w[:1].upper() + w[1:].lower())
        v1 = ' '.join(words)
    v1 = re.sub(r'\bAssassins\b', "Assassin's", v1)
    v1 = re.sub(r'\bClancys\b', "Clancy's", v1)

    variants = [v1]
    if ':' not in v1:
        words = v1.split()
        key = norm_key(v1)
        for franchise in FRANCHISES:
            f = franchise.strip()
            if key == f or key.startswith(f + ' '):
                n = len(f.split())
                if len(words) > n:
                    variants.append(' '.join(words[:n]) + ': ' + ' '.join(words[n:]))
                break
        if len(words) >= 4:
            variants.append(' '.join(words[:2]) + ': ' + ' '.join(words[2:]))
    out = []
    for v in variants:
        if v and v != original and v not in out:
            out.append(v)
    return out


def wiki_batch(lang, titles):
    """Uma chamada MediaWiki p/ até 50 títulos. Retorna {títuloPedido: (extract, isDisambig)}."""
    params = {
        'action': 'query', 'prop': 'extracts|pageprops',
        'exintro': '1', 'explaintext': '1', 'exsentences': '3',
        'exlimit': 'max', 'ppprop': 'disambiguation',
        'redirects': '1', 'format': 'json', 'formatversion': '2',
        'titles': '|'.join(titles),
    }
    url = f'https://{lang}.wikipedia.org/w/api.php?' + urllib.parse.urlencode(params)
    data = None
    for attempt in range(3):
        try:
            data = http_get_json(url, timeout=60)
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt < 2:
                wait = 30
                try:
                    wait = max(wait, int(e.headers.get('Retry-After') or 0))
                except (TypeError, ValueError):
                    pass
                print(f'[wiki:{lang}] HTTP {e.code}; aguardando {wait}s...',
                      file=sys.stderr, flush=True)
                time.sleep(wait)
                continue
            raise
    query = (data or {}).get('query', {})
    # cadeia título pedido -> normalizado -> redirects -> título final
    chain = {}
    for n in query.get('normalized', []):
        chain[n['from']] = n['to']
    for r in query.get('redirects', []):
        chain[r['from']] = r['to']

    def resolve(t):
        seen = set()
        while t in chain and t not in seen:
            seen.add(t)
            t = chain[t]
        return t

    pages = {p['title']: p for p in query.get('pages', [])}
    out = {}
    for t in titles:
        page = pages.get(resolve(t))
        if not page or page.get('missing'):
            out[t] = (None, False)
        else:
            is_disambig = 'disambiguation' in (page.get('pageprops') or {})
            out[t] = (page.get('extract') or None, is_disambig)
    return out


def load_synopses_cache():
    if os.path.exists(SYNOPSES_CACHE):
        try:
            with open(SYNOPSES_CACHE, encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f'[sinopses] cache ilegível ({e!r}); começando do zero.',
                  file=sys.stderr)
    return {}


def save_synopses_cache(cache):
    tmp = SYNOPSES_CACHE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(cache, f, ensure_ascii=False)
    os.replace(tmp, SYNOPSES_CACHE)


def fetch_synopses(catalog, candidates, limit, upgrade_pt=False):
    cache = load_synopses_cache()
    if upgrade_pt:
        # Só tenta trocar sinopse em inglês por uma em português (pt é a
        # preferência); se não achar, mantém a em inglês.
        todo = [i for i in candidates[:limit]
                if (cache.get(norm_key(catalog[i][0])) or [None, None])[1] == 'en']
        print(f'[sinopses] upgrade pt: {len(todo)} sinopses em en a re-tentar')
    else:
        todo = [i for i in candidates[:limit]
                if norm_key(catalog[i][0]) not in cache]
        print(f'[sinopses] candidatos={min(limit, len(candidates))} '
              f'já em cache={min(limit, len(candidates)) - len(todo)} a buscar={len(todo)}')
    if not todo:
        return cache

    # passes: (idioma, sufixo de desambiguação, índice da variante ou None).
    # pt antes de en; título puro, +sufixo, e variantes de caixa/dois-pontos
    # (o catálogo tem "DRAGON BALL XENOVERSE", "Assassins Creed Rogue"...).
    passes = [('pt', '', None), ('pt', ' (jogo eletrônico)', None),
              ('pt', '', 0), ('pt', ' (jogo eletrônico)', 0),
              ('en', '', None), ('en', ' (video game)', None),
              ('en', '', 0), ('en', ' (video game)', 0),
              ('pt', '', 1), ('en', '', 1),
              ('pt', '', 2), ('en', '', 2)]
    if upgrade_pt:
        passes = [p for p in passes if p[0] == 'pt']
    variants = {i: title_variants(catalog[i][0]) for i in todo}
    pending = list(todo)
    for lang, suffix, variant_idx in passes:
        if not pending:
            break
        still = []
        askable = []
        for i in pending:
            if variant_idx is None:
                askable.append((i, catalog[i][0].strip() + suffix))
            elif variant_idx < len(variants[i]):
                askable.append((i, variants[i][variant_idx] + suffix))
            else:
                still.append(i)  # sem essa variante; espera o próximo pass
        # Lotes de 20: a API aceita 50 títulos, mas o TextExtracts só devolve
        # extrato p/ no máximo 20 páginas por chamada (exlimit), o resto vem
        # vazio e viraria falso negativo.
        for start in range(0, len(askable), 20):
            batch = [i for i, _t in askable[start:start + 20]]
            titles = [t for _i, t in askable[start:start + 20]]
            try:
                results = wiki_batch(lang, titles)
            except Exception as e:
                print(f'[wiki:{lang}] lote falhou ({e!r}); títulos ficam '
                      f'pendentes p/ próxima rodada.', file=sys.stderr)
                still.extend(batch)
                continue
            for i, asked in zip(batch, titles):
                extract, is_disambig = results.get(asked, (None, False))
                if extract and valid_extract(catalog[i][0], extract, is_disambig):
                    cache[norm_key(catalog[i][0])] = [clean_extract(extract), lang]
                else:
                    still.append(i)
            save_synopses_cache(cache)  # resumível a cada lote
            print(f'[wiki:{lang}{" +sufixo" if suffix else ""}'
                  f'{" variante" + str(variant_idx) if variant_idx is not None else ""}] '
                  f'lote {start // 20 + 1}: pendentes={len(still)} '
                  f'válidas no cache={sum(1 for v in cache.values() if v)}',
                  flush=True)
            time.sleep(0.7)  # pausa educada entre lotes
        pending = still
    if not upgrade_pt:  # no upgrade, pendente mantém a sinopse em en
        for i in pending:
            cache[norm_key(catalog[i][0])] = None
    save_synopses_cache(cache)
    print(f'[sinopses] fim: válidas={sum(1 for v in cache.values() if v)} '
          f'sem sinopse={sum(1 for v in cache.values() if not v)}')
    return cache


def write_synopses(catalog, cache):
    out = {}
    for i, row in enumerate(catalog):
        hit = cache.get(norm_key(row[0]))
        if hit:
            out[str(i)] = hit
    path = os.path.join(ASSETS, 'synopses.js')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('window.SYNOPSES=' + json.dumps(out, ensure_ascii=False,
                                                 separators=(',', ':')) + ';\n')
    return path, out


# ------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fetch-wikidata', action='store_true',
                    help='busca modos/jogadores na Wikidata (máx. 2 tentativas)')
    ap.add_argument('--fetch-synopses', action='store_true',
                    help='busca sinopses na Wikipédia (pt, depois en)')
    ap.add_argument('--upgrade-synopses-pt', action='store_true',
                    help='re-tenta em pt as sinopses que estão em en no cache')
    ap.add_argument('--synopses-limit', type=int, default=1400,
                    help='quantos candidatos (por relevância) tentar (padrão 1400)')
    args = ap.parse_args()

    if args.fetch_wikidata:
        fetch_wikidata()

    genres, catalog = load_catalog()
    assert len(catalog) == 7527, f'CATALOG com {len(catalog)} linhas (esperado 7527)'
    x360 = load_json('x360db-games.json')
    unity = load_json('unity-titles.json')
    wikidata = load_wikidata()
    print(f'[dados] catálogo={len(catalog)} x360db={len(x360)} unity={len(unity)} '
          f'wikidata={len(wikidata)}')

    devs, pubs, meta = build_meta(genres, catalog, x360, unity, wikidata)
    meta_path = write_meta(devs, pubs, meta)

    candidates = rank_candidates(catalog, meta, set(wikidata))
    if args.fetch_synopses or args.upgrade_synopses_pt:
        cache = fetch_synopses(catalog, candidates, args.synopses_limit,
                               upgrade_pt=args.upgrade_synopses_pt)
    else:
        cache = load_synopses_cache()
    syn_path, synopses = write_synopses(catalog, cache)

    # ---- estatísticas
    def count(pred):
        return sum(1 for m in meta if pred(m))
    print(f'[meta] devs={len(devs)} pubs={len(pubs)} linhas={len(meta)}')
    print(f'[meta] com dev={count(lambda m: m[0] >= 0)} pub={count(lambda m: m[1] >= 0)} '
          f'data={count(lambda m: bool(m[2]))} nota={count(lambda m: m[3] > 0)} '
          f'tipo={count(lambda m: m[4] > 0)}')
    print(f'[meta] tipos: ' + ' '.join(
        f'{META_TYPES[t] or "(sem)"}={count(lambda m, t=t: m[4] == t)}'
        for t in range(len(META_TYPES))))
    print(f'[meta] kinect={count(lambda m: m[5] & F_KINECT)} '
          f'coop={count(lambda m: m[5] & F_COOP)} '
          f'multi={count(lambda m: m[5] & F_MULTI)} '
          f'telaDividida={count(lambda m: m[5] & F_SPLIT)} '
          f'umJogador={count(lambda m: m[5] & F_SINGLE)} '
          f'jogadoresMax={count(lambda m: m[6] > 0)}')
    pt = sum(1 for v in synopses.values() if v[1] == 'pt')
    en = sum(1 for v in synopses.values() if v[1] == 'en')
    print(f'[sinopses] total={len(synopses)} pt={pt} en={en} '
          f'(cache: {sum(1 for v in cache.values() if v)} válidas / '
          f'{len(cache)} chaves)')
    for p in (meta_path, syn_path):
        print(f'[arquivo] {p} = {os.path.getsize(p)} bytes')


if __name__ == '__main__':
    main()
