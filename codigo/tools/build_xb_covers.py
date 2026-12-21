#!/usr/bin/env python3
"""Baixa e embute as capas dos populares do Xbox classico (v1.7).

Selecao (400 capas, 160px WebP q58, ~2,6 MB pra caber nos ~85 MB do APK):
primeiro os titulos curados de XB_POPULAR + XB_ROWS do index.html, depois
completa espalhando pelo catalogo (hash do titulo) entre os jogos com
genero e ano conhecidos. O resto baixa sob demanda do libretro-thumbnails
com cache, igual ao PS2. Arquivo: assets/xbcovers/<slug>.webp, slug igual
ao xbSlug() do app (sem norm()).
"""
import hashlib
import io
import json
import os
import re
import unicodedata
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

TARGET = 400
WIDTH, QUALITY = 160, 58
BASE = ("https://raw.githubusercontent.com/libretro-thumbnails/"
        "Microsoft_-_Xbox/master/Named_Boxarts/")


def slug(title):
    s = unicodedata.normalize("NFD", title.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"^-+|-+$", "", re.sub(r"[^a-z0-9]+", "-", s))


js = open("assets/xb.js", encoding="utf-8").read()
catalog = json.loads(js.split("window.XB_CATALOG=", 1)[1].rstrip().rstrip(";"))
by_title = {c[0]: c for c in catalog}

html = open("assets/index.html", encoding="utf-8").read()
curated = []
for var in ("XB_POPULAR", "XB_ROWS"):
    m = re.search(r"var " + var + r"=\[(.*?)\];", html, re.S)
    for t in re.findall(r'"([^"]+)"', m.group(1)):
        if t in by_title and t not in curated:
            curated.append(t)
missing = [t for t in re.findall(r'"([^"]+)"',
           re.search(r"var XB_ROWS=\[(.*?)\];", html, re.S).group(1))
           if t not in by_title and len(t) > 25]
print("curados no catalogo:", len(curated))

rest = [c for c in catalog if c[0] not in curated and c[1] != 16 and c[2]]
rest.sort(key=lambda c: hashlib.md5(c[0].encode()).hexdigest())
selected = curated + [c[0] for c in rest[:TARGET - len(curated)]]
print("selecionadas:", len(selected))

os.makedirs("assets/xbcovers", exist_ok=True)
# limpa capas de uma rodada anterior que nao estao mais na selecao
want = {slug(t) + ".webp" for t in selected}
assert len(want) == len(selected), "colisao de slug na selecao"
for f in os.listdir("assets/xbcovers"):
    if f not in want:
        os.remove(os.path.join("assets/xbcovers", f))


def fetch(name, depth=0):
    url = BASE + urllib.parse.quote(name) + ".png"
    req = urllib.request.Request(url, headers={"User-Agent": "Colecao360-build"})
    data = urllib.request.urlopen(req, timeout=30).read()
    # alguns arquivos do repo sao symlink: o raw devolve o nome do alvo
    if len(data) < 200 and data.strip().endswith(b".png") and depth < 3:
        return fetch(data.strip().decode()[:-4], depth + 1)
    return data


def job(title):
    c = by_title[title]
    cover = c[3] or (title + " (USA)")
    out = os.path.join("assets/xbcovers", slug(title) + ".webp")
    if os.path.exists(out) and os.path.getsize(out) > 1000:
        return title, os.path.getsize(out), ""
    try:
        data = fetch(cover)
        im = Image.open(io.BytesIO(data)).convert("RGB")
        h = round(im.height * WIDTH / im.width)
        im.resize((WIDTH, h), Image.LANCZOS).save(
            out, "WEBP", quality=QUALITY, method=6)
        return title, os.path.getsize(out), ""
    except Exception as e:  # noqa: BLE001
        return title, 0, str(e)


total, fails = 0, []
with ThreadPoolExecutor(max_workers=8) as ex:
    for title, size, err in ex.map(job, selected):
        if err:
            fails.append((title, err))
        total += size
print(f"capas embutidas: {len(selected) - len(fails)}/{len(selected)}"
      f"  total {total} bytes ({total/1048576:.2f} MiB)")
for t, e in fails:
    print("FALHOU:", t, e)
