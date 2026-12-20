#!/usr/bin/env python3
"""Baixa e embute capas otimizadas (v1.5.1).

Diagnostico: o CoverInfo.php do XboxUnity leva ~11 s por consulta e o app
so tinha 100 CoverIDs embutidos; quase toda capa fazia CoverInfo + imagem
em fila de 3. Solucao: embutir a arte no APK (WebP) e deixar a rede so
como reserva (capas alternativas, pacote Aurora, baixar capa/fundo).

Fontes (as mesmas que o app ja usava):
- x360db (GitHub Pages): frente da capa 219x300, resolucao maxima da fonte.
- XboxUnity Cover.php size=medium (wrap 300x200) pros TitleIDs que nao
  estao na x360db; recorta a frente.
- XboxUnity size=large (wrap 900x600) pros populares com CoverID conhecido;
  recorta a frente e reduz pra 360x533.

Uso: build_covers.py [fetch-x360|fetch-unity|fetch-large|encode|report]
Downloads sao retomaveis (cache em data/covers-src/). Nenhum link de
download de jogo entra no app; so as imagens de capa.
"""
import concurrent.futures as cf
import io
import json
import os
import sys
import time

import requests
from PIL import Image

ROOT = os.path.join(os.path.dirname(__file__), '..')
DATA = os.path.join(ROOT, 'data')
SRC = os.path.join(DATA, 'covers-src')
OUT = os.path.join(ROOT, 'assets', 'covers')
UA = {'User-Agent': 'Colecao360/1.5.1 (build de capas)'}


def catalog():
    s = open(os.path.join(ROOT, 'assets', 'catalog.js'), encoding='utf-8').read()
    return json.loads(s.split('window.CATALOG=', 1)[1].rstrip(';\n'))


def x360_ids():
    games = json.load(open(os.path.join(DATA, 'x360db-games.json')))
    return {g['id'].upper() for g in games}


def tids_by_source():
    cat = catalog()
    xids = x360_ids()
    rows = {}
    for r in cat:
        if r[3] and r[3] not in rows:
            rows[r[3]] = r
    x360 = sorted(t for t in rows if t in xids)
    unity = sorted(t for t in rows if t not in xids and rows[t][5] & 1)
    large = {}
    for r in cat:
        if r[3] and r[6]:
            large[r[3]] = r[6]
    return cat, x360, unity, large


def valid_image(path, min_bytes=1500):
    try:
        if os.path.getsize(path) < min_bytes:
            return False
        with Image.open(path) as im:
            im.verify()
        return True
    except Exception:
        return False


def download(url, dest, timeout=30):
    if valid_image(dest):
        return 'cache'
    for attempt in range(3):
        try:
            # Cover.php redireciona pra "http:/assets..." (quebrado);
            # segue na mao corrigindo pra HTTPS, igual a ponte nativa.
            target = url
            for _hop in range(5):
                r = requests.get(target, headers=UA, timeout=timeout,
                                 allow_redirects=False)
                if r.status_code in (301, 302, 303, 307, 308):
                    loc = (r.headers.get('Location') or '').strip()
                    if loc.startswith('http:/') and not loc.startswith('http://'):
                        loc = 'https://' + loc[len('http:/'):]
                    elif loc.startswith('http://'):
                        loc = 'https://' + loc[len('http://'):]
                    target = loc
                    continue
                break
            if r.status_code == 200 and len(r.content) > 1500:
                tmp = dest + '.part'
                with open(tmp, 'wb') as f:
                    f.write(r.content)
                if valid_image(tmp):
                    os.replace(tmp, dest)
                    return 'ok'
                os.remove(tmp)
                return 'invalida'
            if r.status_code == 404:
                return '404'
        except Exception:
            pass
        time.sleep(1 + attempt)
    return 'falha'


def run_parallel(jobs, workers, label):
    """jobs: lista de (tid, callable->status)"""
    counts = {}
    done = 0
    t0 = time.time()
    with cf.ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(fn): tid for tid, fn in jobs}
        for fut in cf.as_completed(futs):
            try:
                st = fut.result()
            except Exception:
                st = 'erro'
            counts[st] = counts.get(st, 0) + 1
            done += 1
            if done % 500 == 0 or done == len(jobs):
                print(f'{label}: {done}/{len(jobs)} {counts} '
                      f'{time.time()-t0:.0f}s', flush=True)
    print(f'{label} fim: {counts} em {time.time()-t0:.0f}s', flush=True)
    return counts


def fetch_x360():
    _, x360, _, _ = tids_by_source()
    os.makedirs(os.path.join(SRC, 'x360'), exist_ok=True)
    jobs = []
    for tid in x360:
        dest = os.path.join(SRC, 'x360', tid + '.jpg')
        url = ('https://xenia-manager.github.io/x360db/titles/' + tid +
               '/artwork/boxart.jpg')
        jobs.append((tid, lambda u=url, d=dest: download(u, d)))
    run_parallel(jobs, 24, 'x360')


def cover_info(tid):
    """Melhor CoverID do XboxUnity (mesmo criterio do app). ~11 s/chamada."""
    try:
        r = requests.get('https://xboxunity.net/Resources/Lib/CoverInfo.php',
                         params={'titleid': tid}, headers=UA, timeout=40)
        covers = r.json().get('Covers') or []
    except Exception:
        return ''
    best, best_score = '', -1
    for c in covers:
        try:
            rating = int(c.get('Rating') or 0)
        except Exception:
            rating = 0
        score = (100 if str(c.get('Official')) == '1' else 0) + rating * 10
        if score > best_score:
            best_score, best = score, str(c.get('CoverID') or '')
    return best


def unity_cover_url(cid, size):
    return ('https://xboxunity.net/Resources/Lib/Cover.php?cid=' + cid +
            '&size=' + size)


def fetch_unity():
    _, _, unity, _ = tids_by_source()
    os.makedirs(os.path.join(SRC, 'unity'), exist_ok=True)
    cache_file = os.path.join(DATA, 'unity-cover-ids-all.json')
    cache = {}
    if os.path.exists(cache_file):
        cache = json.load(open(cache_file))
    missing = [t for t in unity if t not in cache]
    print(f'unity: {len(unity)} tids, {len(missing)} sem CoverID em cache',
          flush=True)
    if missing:
        jobs = [(t, lambda t=t: cover_info(t)) for t in missing]
        # CoverInfo e lento (~11 s) mas paraleliza bem; 16 e o teto educado.
        with cf.ThreadPoolExecutor(16) as ex:
            futs = {ex.submit(fn): tid for tid, fn in jobs}
            done = 0
            for fut in cf.as_completed(futs):
                cache[futs[fut]] = fut.result() or ''
                done += 1
                if done % 100 == 0:
                    print(f'coverinfo: {done}/{len(missing)}', flush=True)
                    json.dump(cache, open(cache_file, 'w'))
        json.dump(cache, open(cache_file, 'w'))
    def fetch_medium(tid, cid, dest):
        # Caminho direto no CDN de assets (rapido); a pasta/extensao variam
        # em parte das capas, entao o Cover.php (lento, redirect exato)
        # continua como reserva pra quem der 404 no direto.
        if valid_image(dest):
            return 'cache'
        for folder in (tid, tid.lower()):
            for ext in ('jpg', 'png'):
                url = (f'https://assets.xboxunity.net/web/Covers/{folder}/'
                       f'{cid}/Thumb.{ext}')
                if download(url, dest, timeout=20) == 'ok':
                    return 'direto'
        return download(unity_cover_url(cid, 'medium'), dest, timeout=40)

    jobs = []
    for tid in unity:
        cid = cache.get(tid) or ''
        if not cid:
            continue
        dest = os.path.join(SRC, 'unity', tid + '.jpg')
        jobs.append((tid, lambda t=tid, c=cid, d=dest: fetch_medium(t, c, d)))
    print(f'unity: baixando {len(jobs)} capas medium', flush=True)
    run_parallel(jobs, 24, 'unity-img')


def fetch_large():
    _, _, _, large = tids_by_source()
    os.makedirs(os.path.join(SRC, 'unity-large'), exist_ok=True)
    jobs = []
    for tid, cid in sorted(large.items()):
        dest = os.path.join(SRC, 'unity-large', tid + '.jpg')
        jobs.append((tid, lambda c=cid, d=dest:
                     download(unity_cover_url(c, 'large'), d, timeout=60)))
    print(f'large: {len(jobs)} populares', flush=True)
    run_parallel(jobs, 12, 'large')


def front_crop(im):
    """Wrap do XboxUnity (paisagem): a frente fica a direita (~55%..100%)."""
    w, h = im.size
    if w > h * 1.25:
        return im.crop((int(w * 0.55), 0, w, h))
    return im


def encode_one(tid):
    """Retorna (tid, faixa, bytes) ou None. Prioridade: large > x360 > unity."""
    large = os.path.join(SRC, 'unity-large', tid + '.jpg')
    x360 = os.path.join(SRC, 'x360', tid + '.jpg')
    unity = os.path.join(SRC, 'unity', tid + '.jpg')
    try:
        if valid_image(large):
            im = front_crop(Image.open(large).convert('RGB'))
            # frente nativa ~405x600 (faixa 480p-720p de altura)
            faixa, quality = 'popular-405x600', 75
        elif valid_image(x360):
            im = Image.open(x360).convert('RGB')  # 219x300 nativo da fonte
            faixa, quality = 'padrao-219x300', 76
        elif valid_image(unity):
            im = front_crop(Image.open(unity).convert('RGB'))  # ~135x200
            faixa, quality = 'unity-135x200', 80
        else:
            return None
        buf = io.BytesIO()
        im.save(buf, 'WEBP', quality=quality, method=6)
        data = buf.getvalue()
        with open(os.path.join(OUT, tid + '.webp'), 'wb') as f:
            f.write(data)
        return tid, faixa, len(data), im.size
    except Exception as e:
        print('encode erro', tid, e, flush=True)
        return None


def encode():
    cat, x360, unity, large = tids_by_source()
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))
    tids = sorted(set(x360) | set(unity) | set(large))
    results = []
    with cf.ThreadPoolExecutor(8) as ex:
        for res in ex.map(encode_one, tids):
            if res:
                results.append(res)
    by_faixa = {}
    total = 0
    for tid, faixa, size, dim in results:
        by_faixa.setdefault(faixa, []).append(size)
        total += size
    embedded = {r[0] for r in results}
    rows_covered = sum(1 for r in cat if r[3] in embedded)
    print(f'capas embutidas: {len(results)} arquivos / '
          f'{rows_covered} de {len(cat)} jogos do catalogo')
    for faixa, sizes in sorted(by_faixa.items()):
        print(f'  {faixa}: {len(sizes)} capas, media '
              f'{sum(sizes)/len(sizes)/1024:.1f} KB, total '
              f'{sum(sizes)/1048576:.1f} MB')
    print(f'total capas: {total/1048576:.1f} MB')
    json.dump(sorted(embedded),
              open(os.path.join(DATA, 'covers-embedded.json'), 'w'))
    return results


if __name__ == '__main__':
    phase = sys.argv[1] if len(sys.argv) > 1 else 'report'
    if phase == 'fetch-x360':
        fetch_x360()
    elif phase == 'fetch-unity':
        fetch_unity()
    elif phase == 'fetch-large':
        fetch_large()
    elif phase == 'encode':
        encode()
    else:
        cat, x360, unity, large = tids_by_source()
        print(f'catalogo={len(cat)} x360={len(x360)} unity={len(unity)} '
              f'large={len(large)}')
