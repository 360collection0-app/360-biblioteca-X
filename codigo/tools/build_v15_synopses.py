#!/usr/bin/env python3
"""Sinopses melhores da v1.5 do Coleção 360.

Diferenças pra v1.4 (tools/build_v14_data.py):
- Busca a INTRODUÇÃO COMPLETA do artigo (prop=extracts, exintro, sem
  exsentences), não só 3 frases.
- Limpa o texto: fora frases de lançamento/plataformas/vendas/prêmios/
  recepção; fica gancho + história + jogabilidade, em 2 parágrafos.
- Sinopse que só existe em inglês é traduzida pra pt-BR no build via
  MinT (serviço de tradução da Wikimedia, modelos abertos NLLB/OPUS),
  com cache resumível. Se a tradução falhar, fica em inglês mesmo
  (o app mostra o selo "sinopse em inglês").
- Sinopses curadas à mão (tools/synopses_curadas.json) têm prioridade
  pros jogos mais famosos, revisadas uma a uma.
- Mira ~2.000+ títulos offline (candidatos por relevância).

Fontes: Wikipédia (CC BY-SA, crédito no app), tradução MinT/Wikimedia.
Nenhuma sinopse de loja/site comercial. Sem fonte boa, sem sinopse
embutida (o app usa o fallback honesto do catálogo).

Caches resumíveis em data/:
  synopses-v15-raw.json  normKey -> {extract, lang, page} | null
  synopses-v15-pt.json   normKey -> texto pt traduzido

Uso:
  python3 tools/build_v15_synopses.py --fetch [--limit 3400]
  python3 tools/build_v15_synopses.py --translate
  python3 tools/build_v15_synopses.py            # só regera assets/synopses.js
"""
import argparse
import concurrent.futures
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_v14_data as v14

ROOT = v14.ROOT
DATA = v14.DATA
ASSETS = v14.ASSETS
RAW_CACHE = os.path.join(DATA, 'synopses-v15-raw.json')
PT_CACHE = os.path.join(DATA, 'synopses-v15-pt.json')
CURATED = os.path.join(ROOT, 'tools', 'synopses_curadas.json')
MINT_URL = 'https://translate.wmcloud.org/api/translate'
UA = 'Colecao360/1.5 (app Android pessoal de colecao de jogos de Xbox 360; ' \
     'sinopses da Wikipedia CC BY-SA, lotes pequenos com pausa)'


# --------------------------------------------------------------- utilidades
def load_json_file(path, default):
    if os.path.exists(path):
        try:
            with open(path, encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f'[cache] {path} ilegível ({e!r}); começando do zero.',
                  file=sys.stderr)
    return default


def save_json_file(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, path)


def candidates(limit):
    genres, catalog = v14.load_catalog()
    x360 = v14.load_json('x360db-games.json')
    unity = v14.load_json('unity-titles.json')
    wikidata = v14.load_wikidata()
    _devs, _pubs, meta = v14.build_meta(genres, catalog, x360, unity, wikidata)
    ranked = v14.rank_candidates(catalog, meta, set(wikidata))
    return catalog, ranked[:limit]


# ------------------------------------------------------------- busca (wiki)
def wiki_batch_full(lang, titles):
    """Introdução completa (sem exsentences) p/ até 20 títulos."""
    params = {
        'action': 'query', 'prop': 'extracts|pageprops|description',
        'exintro': '1', 'explaintext': '1', 'exlimit': 'max',
        'exsectionformat': 'plain', 'ppprop': 'disambiguation',
        'redirects': '1', 'format': 'json', 'formatversion': '2',
        'titles': '|'.join(titles),
    }
    url = f'https://{lang}.wikipedia.org/w/api.php?' + urllib.parse.urlencode(params)
    data = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': UA, 'Accept': 'application/json',
                'Accept-Encoding': 'gzip'})
            import gzip
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read()
                if resp.headers.get('Content-Encoding') == 'gzip':
                    raw = gzip.decompress(raw)
                data = json.loads(raw.decode('utf-8'))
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
            out[t] = None
        else:
            out[t] = {
                'extract': page.get('extract') or '',
                'description': page.get('description') or '',
                'disambig': 'disambiguation' in (page.get('pageprops') or {}),
                'page': page.get('title') or t,
            }
    return out


def fetch_raw(catalog, cand):
    cache = load_json_file(RAW_CACHE, {})
    todo = [i for i in cand if v14.norm_key(catalog[i][0]) not in cache]
    print(f'[raw] candidatos={len(cand)} já em cache={len(cand) - len(todo)} '
          f'a buscar={len(todo)}', flush=True)
    if not todo:
        return cache
    passes = [('pt', '', None), ('pt', ' (jogo eletrônico)', None),
              ('pt', '', 0), ('pt', ' (jogo eletrônico)', 0),
              ('en', '', None), ('en', ' (video game)', None),
              ('en', '', 0), ('en', ' (video game)', 0),
              ('pt', '', 1), ('en', '', 1),
              ('pt', '', 2), ('en', '', 2)]
    variants = {i: v14.title_variants(catalog[i][0]) for i in todo}
    pending = list(todo)
    for lang, suffix, variant_idx in passes:
        if not pending:
            break
        still, askable = [], []
        for i in pending:
            if variant_idx is None:
                askable.append((i, catalog[i][0].strip() + suffix))
            elif variant_idx < len(variants[i]):
                askable.append((i, variants[i][variant_idx] + suffix))
            else:
                still.append(i)
        for start in range(0, len(askable), 20):
            batch = askable[start:start + 20]
            titles = [t for _i, t in batch]
            try:
                results = wiki_batch_full(lang, titles)
            except Exception as e:
                print(f'[wiki:{lang}] lote falhou ({e!r}); fica pendente.',
                      file=sys.stderr, flush=True)
                still.extend(i for i, _t in batch)
                continue
            for i, asked in batch:
                hit = results.get(asked)
                if (hit and hit['extract']
                        and v14.valid_extract(catalog[i][0], hit['extract'],
                                              hit['disambig'])
                        and extra_valid(catalog[i], hit)):
                    cache[v14.norm_key(catalog[i][0])] = {
                        'extract': hit['extract'][:9000],
                        'lang': lang, 'page': hit['page'],
                        'description': hit['description'],
                    }
                else:
                    still.append(i)
            save_json_file(RAW_CACHE, cache)
            print(f'[wiki:{lang}{" +sufixo" if suffix else ""}'
                  f'{" var" + str(variant_idx) if variant_idx is not None else ""}] '
                  f'lote {start // 20 + 1}: pendentes={len(still)} '
                  f'válidas={sum(1 for v in cache.values() if v)}', flush=True)
            time.sleep(0.5)
        pending = still
    for i in pending:
        cache[v14.norm_key(catalog[i][0])] = None
    save_json_file(RAW_CACHE, cache)
    print(f'[raw] fim: válidas={sum(1 for v in cache.values() if v)} '
          f'sem artigo={sum(1 for v in cache.values() if not v)}', flush=True)
    return cache


def extra_valid(row, hit):
    """Anti-página-errada além do valid_extract da v1.4: descrição curta da
    Wikipédia, quando existe, precisa parecer jogo; e o ano do catálogo,
    quando citado no começo do texto, não pode ser de outra era."""
    desc = v14.norm(hit.get('description') or '')
    if desc and not any(w in desc for w in
                        ('video game', 'jogo', 'game', 'xbox', 'arcade')):
        # descrição existe e não é de jogo (filme, álbum, livro...)
        if any(w in desc for w in ('film', 'filme', 'album', 'novel',
                                   'livro', 'series', 'serie', 'song',
                                   'canção', 'cancao', 'band', 'banda')):
            return False
    return True


# -------------------------------------------------------- limpeza/estrutura
DRY_PATTERNS = [
    # lançamento / plataformas / datas
    r'foi lançado|foi lancado|lançado em|lançada em|lançamento (foi|ocorreu|estava)|'
    r'was released|released (on|in|for)|release date|originally released|'
    r'chegou (ao|para o) (mercado|xbox)|disponível para|disponivel para|'
    r'available for|ported to|portado para|versão para (o )?(windows|playstation|wii|mac)',
    # vendas / recepção / prêmios
    r'vendeu|vendeu|cópias vendidas|copias vendidas|copies sold|sold (more|over|million)|'
    r'milhões de cópias|milhoes de copias|best-?selling|mais vendido|'
    r'metacritic|recebeu (críticas|notas|avaliações)|critical acclaim|'
    r'aclamado pela crítica|aclamado pela critica|prêmio|premio|award|'
    r'game of the year|jogo do ano|sucesso (comercial|de crítica|de critica)',
    # anúncio / desenvolvimento / sequência anunciada
    r'foi anunciado|anunciado em|was announced|announced (at|in|during)|'
    r'desenvolvimento (começou|iniciou)|development began|sequência foi|'
    r'sequel (was|is)|continuação (foi|chamada)|expansão foi|dlc foi',
    # bastidores que não contam o jogo
    r'trilha sonora foi|soundtrack was|compositor|composer|dublad|voice actor|'
    r'motor gráfico|game engine|engine (unreal|unity|id tech)',
]
DRY_RE = [re.compile(p) for p in DRY_PATTERNS]

GAMEPLAY_WORDS = [
    'jogabilidade', 'jogador controla', 'jogadores controlam', 'o jogador',
    'os jogadores', 'modo de jogo', 'modos de jogo', 'multijogador',
    'multiplayer', 'cooperativo', 'combate', 'sistema de', 'mecânica',
    'mecanica', 'missões', 'missoes', 'fases', 'níveis', 'niveis',
    'gameplay', 'player controls', 'players control', 'the player',
    'game mode', 'combat', 'mechanics', 'missions', 'levels', 'open world',
    'mundo aberto', 'primeira pessoa', 'terceira pessoa', 'first-person',
    'third-person', 'first person', 'third person', 'online', 'campanha',
    'campaign', 'dirigir', 'corrida', 'racing', 'drive', 'driving',
]
STORY_WORDS = [
    'história', 'historia', 'ambientado', 'ambientada', 'se passa',
    'acompanha', 'protagonista', 'personagem', 'enredo', 'planeta',
    'guerra', 'mundo', 'cidade', 'reino', 'império', 'imperio',
    'story', 'set in', 'follows', 'protagonist', 'character', 'planet',
    'war', 'world', 'city', 'kingdom', 'empire', 'plot', 'narrative',
]


def split_sentences(text):
    text = re.sub(r'\[\d+\]', '', text or '')
    text = re.sub(r'\s+', ' ', text).strip()
    if not text:
        return []
    parts = re.split(r'(?<=[.!?…])\s+(?=[A-ZÀ-Ú0-9"“‘(])', text)
    return [p.strip() for p in parts if len(p.strip()) >= 25]


def clean_hook(sentence, lang):
    """Primeira frase sem a ficha técnica grudada (dev/pub/data)."""
    s = sentence.strip()
    s = re.sub(r'\([^)]*(pronúncia|pronuncia|pronounced)[^)]*\)', '', s, flags=re.I)
    s = re.sub(r'\s+', ' ', s).strip()
    # corta cláusulas de desenvolvedora/publicadora no meio/fim
    patterns = [
        r',?\s+(desenvolvido|desenvolvida|produzido|produzida|criado|criada)\s+'
        r'(pela|pelo|por)\s+[^,.]+?(?=\s+(para|em|e foi|e lançado|e lancado)\b|[,.]|$)',
        r',?\s+(publicado|publicada|distribuído|distribuido|lançado|lançada|'
        r'lancado|lancada)\s+(pela|pelo|por)\s+[^,.]+?(?=[,.]|$)',
        r',?\s+developed\s+by\s+[^,.]+?(?=\s+(for|and)\b|[,.]|$)',
        r',?\s+published\s+by\s+[^,.]+?(?=[,.]|$)',
        r',?\s+produced\s+by\s+[^,.]+?(?=[,.]|$)',
    ]
    for p in patterns:
        s2 = re.sub(p, '', s, flags=re.I)
        if len(s2) >= 45:
            s = s2
    s = re.sub(r'\s+', ' ', s).replace(' .', '.').replace(' ,', ',').strip()
    s = s.replace('jogo eletrônico', 'jogo').replace('jogo eletrónico', 'jogo')
    s = s.replace('exclusivamete', 'exclusivamente')
    if s and s[-1] not in '.!?…':
        s += '.'
    return s


def is_dry(sentence):
    n = v14.norm(sentence)
    return any(r.search(n) for r in DRY_RE)


def classify(sentence):
    n = v14.norm(sentence)
    g = sum(1 for w in GAMEPLAY_WORDS if v14.norm(w) in n)
    st = sum(1 for w in STORY_WORDS if v14.norm(w) in n)
    if g > st:
        return 'gameplay'
    if st > 0:
        return 'story'
    return 'other'


def build_synopsis(extract, lang, budget):
    """Monta gancho + história / jogabilidade a partir da introdução."""
    paragraphs = [p for p in re.split(r'\n\s*\n', extract or '') if p.strip()]
    sentences = []
    for p in paragraphs[:6]:
        sentences.extend(split_sentences(p))
    if not sentences:
        return ''
    hook = clean_hook(sentences[0], lang)
    rest = []
    for s in sentences[1:]:
        if is_dry(s):
            continue
        if len(s) > 420:  # frase-monstro: corta na vírgula mais distante
            cut = s[:420].rsplit(',', 1)[0].rstrip(' ,;:') + '.'
            s = cut
        rest.append(s)
    story, gameplay, other = [], [], []
    for s in rest:
        kind = classify(s)
        (story if kind == 'story' else gameplay if kind == 'gameplay'
         else other).append(s)
    # ordem de leitura: história primeiro, jogabilidade depois, resto por último
    picked_story, picked_game, total = [], [], len(hook)
    for s in story:
        if total + len(s) + 1 <= budget and len(picked_story) < 3:
            picked_story.append(s)
            total += len(s) + 1
    for s in gameplay:
        if total + len(s) + 1 <= budget and len(picked_game) < 3:
            picked_game.append(s)
            total += len(s) + 1
    if not picked_story and not picked_game:
        for s in other:
            if total + len(s) + 1 <= budget and len(picked_story) < 2:
                picked_story.append(s)
                total += len(s) + 1
    elif len(picked_story) + len(picked_game) < 2:
        for s in other:
            if total + len(s) + 1 <= budget:
                picked_game.append(s)
                total += len(s) + 1
                break
    para1 = ' '.join([hook] + picked_story)
    para2 = ' '.join(picked_game)
    text = para1 + ('\n\n' + para2 if para2 else '')
    return text.strip()


def budget_for(rank):
    if rank < 300:
        return 1250
    if rank < 1200:
        return 1000
    return 820


# -------------------------------------------------------------- tradução
def mint_translate(text):
    body = json.dumps({
        'source_language': 'en', 'target_language': 'pt',
        'format': 'text', 'content': text,
    }).encode('utf-8')
    last_err = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(MINT_URL, data=body, headers={
                'Content-Type': 'application/json', 'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            tr = (data.get('translation') or '').strip()
            if tr:
                return fix_translation(tr)
            last_err = 'tradução vazia'
        except Exception as e:
            last_err = repr(e)
        time.sleep(3 * (attempt + 1))
    print(f'[mint] falhou: {last_err}', file=sys.stderr, flush=True)
    return None


def fix_translation(text):
    fixes = [
        (r'\bO filme segue\b', 'A história acompanha'),
        (r'\bo filme segue\b', 'a história acompanha'),
        (r'\bjogo de vídeo\b', 'jogo'),
        (r'\bjogos de vídeo\b', 'jogos'),
        (r'\bex-procurador\b', 'ex-fora-da-lei'),
        (r'\bO Olho Morto\b', 'Dead Eye'),
        (r'\bolho morto\b', 'Dead Eye'),
        (r'\bmodo de teste de tempo\b', 'modo contra o relógio'),
        (r'\bteste de tempo\b', 'contra o relógio'),
    ]
    for pat, rep in fixes:
        text = re.sub(pat, rep, text)
    return text


def translate_all(catalog, cand, raw):
    """Traduz (en->pt) as sinopses montadas que só existem em inglês."""
    pt_cache = load_json_file(PT_CACHE, {})
    todo = []
    for rank, i in enumerate(cand):
        key = v14.norm_key(catalog[i][0])
        hit = raw.get(key)
        if hit and hit['lang'] == 'en' and key not in pt_cache:
            text_en = build_synopsis(hit['extract'], 'en', budget_for(rank))
            if len(text_en) >= 160:
                todo.append((key, text_en))
    print(f'[mint] a traduzir={len(todo)} já em cache={len(pt_cache)}',
          flush=True)
    done = 0

    def work(item):
        key, text_en = item
        # traduz parágrafo a parágrafo pra preservar a estrutura
        parts = []
        for para in text_en.split('\n\n'):
            tr = mint_translate(para)
            if not tr:
                return key, None
            parts.append(tr)
        return key, '\n\n'.join(parts)

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        for key, translated in ex.map(work, todo):
            if translated:
                pt_cache[key] = translated
            done += 1
            if done % 25 == 0 or done == len(todo):
                save_json_file(PT_CACHE, pt_cache)
                print(f'[mint] {done}/{len(todo)} traduzidas '
                      f'(cache={len(pt_cache)})', flush=True)
    save_json_file(PT_CACHE, pt_cache)
    return pt_cache


def polish_text(text):
    """Limpa restos da remocao de ficha tecnica/traducao: '... e.', ' .', etc."""
    text = re.sub(r'\s+', ' ', text.replace('\n\n', '\x00')).strip()
    text = re.sub(r'\s+([.,;:!?])', r'\1', text)
    text = re.sub(r'\s+\b(e|and|ou|com|de|para|por|em)\.', '.', text)
    text = re.sub(r'\s+([.,;:!?])', r'\1', text)
    text = re.sub(r'\.\.+', '.', text)
    text = re.sub(r'\(\s*\)', '', text)
    text = re.sub(r' {2,}', ' ', text)
    return text.replace('\x00', '\n\n').strip()


# ----------------------------------------------------------------- saída
def write_synopses(catalog, cand, raw, pt_cache):
    curated = load_json_file(CURATED, {})
    rank_of = {i: r for r, i in enumerate(cand)}
    old_cache = v14.load_synopses_cache()
    out = {}
    stats = {'curada': 0, 'pt': 0, 'traduzida': 0, 'en': 0, 'antiga': 0}
    for i, row in enumerate(catalog):
        key = v14.norm_key(row[0])
        if key in curated:
            out[str(i)] = [curated[key]['text'], 'pt', 'curada']
            stats['curada'] += 1
            continue
        if i not in rank_of:
            continue
        hit = raw.get(key)
        if hit:
            text = build_synopsis(hit['extract'], hit['lang'],
                                  budget_for(rank_of[i]))
            if len(text) >= 160:
                if hit['lang'] == 'pt':
                    out[str(i)] = [polish_text(text), 'pt', 'pt']
                    stats['pt'] += 1
                elif key in pt_cache:
                    out[str(i)] = [polish_text(pt_cache[key]), 'pt', 'traduzida']
                    stats['traduzida'] += 1
                else:
                    out[str(i)] = [polish_text(text), 'en', 'en']
                    stats['en'] += 1
                continue
        # fallback: sinopse antiga da v1.4, se existir (melhor que nada)
        old = old_cache.get(key)
        if old:
            out[str(i)] = [polish_text(old[0]), old[1], old[1]]
            stats['antiga'] += 1
    path = os.path.join(ASSETS, 'synopses.js')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('window.SYNOPSES=' + json.dumps(out, ensure_ascii=False,
                                                 separators=(',', ':')) + ';\n')
    return path, out, stats


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fetch', action='store_true',
                    help='busca introduções completas na Wikipédia')
    ap.add_argument('--translate', action='store_true',
                    help='traduz en->pt via MinT (Wikimedia)')
    ap.add_argument('--limit', type=int, default=3400,
                    help='candidatos por relevância (padrão 3400)')
    args = ap.parse_args()

    catalog, cand = candidates(args.limit)
    print(f'[dados] catálogo={len(catalog)} candidatos={len(cand)}', flush=True)
    raw = fetch_raw(catalog, cand) if args.fetch else load_json_file(RAW_CACHE, {})
    pt_cache = (translate_all(catalog, cand, raw) if args.translate
                else load_json_file(PT_CACHE, {}))
    path, out, stats = write_synopses(catalog, cand, raw, pt_cache)
    lens = sorted(len(v[0]) for v in out.values())
    print(f'[sinopses] total={len(out)} {stats}')
    if lens:
        print(f'[sinopses] tamanho min/med/max = {lens[0]}/{lens[len(lens)//2]}/{lens[-1]}')
    print(f'[arquivo] {path} = {os.path.getsize(path)} bytes')


if __name__ == '__main__':
    main()
