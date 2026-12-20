#!/usr/bin/env python3
"""Gera o catalogo embutido do app a partir de:
- nomes de jogos listados no sitemap publico indicado pelo usuario (so titulos, limpos)
- x360db games.json (genero, ano, Title ID para capa remota sob demanda)
Nenhum link de download e incluido; capas nao sao embutidas.
"""
import json, re, unicodedata, os

ROOT = os.path.join(os.path.dirname(__file__), '..')
DATA = os.path.join(ROOT, 'data')

def norm(s):
    s = unicodedata.normalize('NFD', s or '')
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn')
    s = s.lower().replace('&', ' and ').replace("'", '').replace('\u2019','')
    s = re.sub(r"[^a-z0-9 ]+", ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s

def norm_key(s):
    n = norm(s)
    n = re.sub(r'^(the|a|an) ', '', n)
    n = re.sub(r'\b(\w{3,}) s\b', r'\1s', n)  # assassin-s-creed -> assassins creed
    return n

GENRE_PT = {
    'Action & Adventure': 'Ação e aventura', 'Shooter': 'Tiro', 'Puzzle & Trivia': 'Puzzle',
    'Platformer': 'Plataforma', 'Sports & Recreation': 'Esporte', 'Racing & Flying': 'Corrida',
    'Classics': 'Clássico', 'Strategy & Simulation': 'Estratégia', 'Role Playing': 'RPG',
    'Family': 'Família', 'Card & Board': 'Cartas e tabuleiro', 'Fighting': 'Luta',
    'Music': 'Música', 'Educational': 'Educativo', 'Other': 'Outro', 'Kinect': 'Kinect',
}
GENRES = ['Ação e aventura','Tiro','RPG','Corrida','Esporte','Luta','Plataforma','Puzzle',
          'Estratégia','Família','Música','Clássico','Cartas e tabuleiro','Educativo','Kinect','Outro','']

# Anos/generos corretos dos classicos (a base as vezes traz data do relancamento digital)
OVERRIDES = {
 'halo 3':('Tiro',2007),'halo reach':('Tiro',2010),'halo 4':('Tiro',2012),'halo 3 odst':('Tiro',2009),
 'halo wars':('Estratégia',2009),'halo combat evolved anniversary':('Tiro',2011),
 'gears of war':('Tiro',2006),'gears of war 2':('Tiro',2008),'gears of war 3':('Tiro',2011),
 'gears of war judgment':('Tiro',2013),'forza motorsport 2':('Corrida',2007),
 'forza motorsport 3':('Corrida',2009),'forza motorsport 4':('Corrida',2011),
 'forza horizon':('Corrida',2012),'forza horizon 2':('Corrida',2014),
 'grand theft auto iv':('Ação e aventura',2008),'grand theft auto v':('Ação e aventura',2013),
 'red dead redemption':('Ação e aventura',2010),'assassins creed':('Ação e aventura',2007),
 'assassins creed ii':('Ação e aventura',2009),'assassins creed brotherhood':('Ação e aventura',2010),
 'assassins creed revelations':('Ação e aventura',2011),'assassins creed iii':('Ação e aventura',2012),
 'assassins creed iv black flag':('Ação e aventura',2013),'assassins creed rogue':('Ação e aventura',2014),
 'call of duty 4 modern warfare':('Tiro',2007),'call of duty modern warfare 2':('Tiro',2009),
 'call of duty modern warfare 3':('Tiro',2011),'call of duty black ops':('Tiro',2010),
 'call of duty black ops ii':('Tiro',2012),'call of duty black ops iii':('Tiro',2015),
 'call of duty world at war':('Tiro',2008),'call of duty ghosts':('Tiro',2013),
 'call of duty advanced warfare':('Tiro',2014),'battlefield 3':('Tiro',2011),'battlefield 4':('Tiro',2013),
 'battlefield bad company 2':('Tiro',2010),'fable ii':('RPG',2008),'fable iii':('RPG',2010),
 'the elder scrolls v skyrim':('RPG',2011),'the elder scrolls iv oblivion':('RPG',2006),
 'fallout 3':('RPG',2008),'fallout new vegas':('RPG',2010),'mass effect':('RPG',2007),
 'mass effect 2':('RPG',2010),'mass effect 3':('RPG',2012),'batman arkham asylum':('Ação e aventura',2009),
 'batman arkham city':('Ação e aventura',2011),'batman arkham origins':('Ação e aventura',2013),
 'bioshock':('Tiro',2007),'bioshock 2':('Tiro',2010),'bioshock infinite':('Tiro',2013),
 'portal 2':('Puzzle',2011),'the orange box':('Tiro',2007),'left 4 dead':('Tiro',2008),
 'left 4 dead 2':('Tiro',2009),'minecraft xbox 360 edition':('Ação e aventura',2012),
 'minecraft':('Ação e aventura',2012),'resident evil 5':('Ação e aventura',2009),
 'resident evil 6':('Ação e aventura',2012),'dead space':('Ação e aventura',2008),
 'dead space 2':('Ação e aventura',2011),'dead space 3':('Ação e aventura',2013),
 'alan wake':('Ação e aventura',2010),'dark souls':('RPG',2011),'dark souls ii':('RPG',2014),
 'the witcher 2 assassins of kings':('RPG',2012),'borderlands':('Tiro',2009),
 'borderlands 2':('Tiro',2012),'borderlands the pre sequel':('Tiro',2014),
 'far cry 3':('Tiro',2012),'far cry 4':('Tiro',2014),'tomb raider':('Ação e aventura',2013),
 'rise of the tomb raider':('Ação e aventura',2015),'metal gear solid v the phantom pain':('Ação e aventura',2015),
 'metal gear rising revengeance':('Ação e aventura',2013),'bayonetta':('Ação e aventura',2010),
 'devil may cry 4':('Ação e aventura',2008),'dmc devil may cry':('Ação e aventura',2013),
 'ninja gaiden ii':('Ação e aventura',2008),'sonic generations':('Plataforma',2011),
 'sonic unleashed':('Plataforma',2008),'burnout paradise':('Corrida',2008),
 'need for speed most wanted':('Corrida',2012),'need for speed hot pursuit':('Corrida',2010),
 'grid 2':('Corrida',2013),'dirt 3':('Corrida',2011),'fifa 14':('Esporte',2013),
 'fifa 15':('Esporte',2014),'fifa 16':('Esporte',2015),'pes 2013':('Esporte',2012),
 'pro evolution soccer 2013':('Esporte',2012),'ufc undisputed 3':('Esporte',2012),
 'wwe 2k14':('Esporte',2013),'mortal kombat':('Luta',2011),'injustice gods among us':('Luta',2013),
 'street fighter iv':('Luta',2009),'super street fighter iv':('Luta',2010),'tekken 6':('Luta',2009),
 'soulcalibur iv':('Luta',2008),'dragon ball z battle of z':('Luta',2014),
 'naruto shippuden ultimate ninja storm 3':('Luta',2013),'lego marvel super heroes':('Ação e aventura',2013),
 'lego batman 2 dc super heroes':('Ação e aventura',2012),'castlevania lords of shadow':('Ação e aventura',2010),
 'darksiders':('Ação e aventura',2010),'darksiders ii':('Ação e aventura',2012),
 'just cause 2':('Ação e aventura',2010),'sleeping dogs':('Ação e aventura',2012),
 'mafia ii':('Ação e aventura',2010),'l a noire':('Ação e aventura',2011),'max payne 3':('Tiro',2012),
 'dishonored':('Ação e aventura',2012),'deus ex human revolution':('RPG',2011),
 'hitman absolution':('Ação e aventura',2012),'splinter cell conviction':('Ação e aventura',2010),
 'tom clancys ghost recon future soldier':('Tiro',2012),'rainbow six vegas':('Tiro',2006),
 'dead rising':('Ação e aventura',2006),'dead rising 2':('Ação e aventura',2010),
 'crackdown':('Ação e aventura',2007),'crackdown 2':('Ação e aventura',2010),
 'saints row the third':('Ação e aventura',2011),'saints row iv':('Ação e aventura',2013),
 'prototype':('Ação e aventura',2009),'prototype 2':('Ação e aventura',2012),
 'guitar hero iii legends of rock':('Música',2007),'rock band 3':('Música',2010),
 'kinect adventures':('Kinect',2010),'dance central 3':('Música',2012),
 'terraria':('Ação e aventura',2013),'castle crashers':('Ação e aventura',2008),
 'limbo':('Plataforma',2010),'braid':('Plataforma',2008),'super meat boy':('Plataforma',2010),
 'trials evolution':('Corrida',2012),'geometry wars retro evolved 2':('Tiro',2008),
 'the walking dead':('Ação e aventura',2012),'wolfenstein the new order':('Tiro',2014),
 'destiny':('Tiro',2014),'titanfall':('Tiro',2014),'watch dogs':('Ação e aventura',2014),
 'alien isolation':('Ação e aventura',2014),'the evil within':('Ação e aventura',2014),
 'south park the stick of truth':('RPG',2014),'final fantasy xiii':('RPG',2010),
 'lost odyssey':('RPG',2008),'blue dragon':('RPG',2007),'tales of vesperia':('RPG',2008),
 'eternal sonata':('RPG',2007),'star ocean the last hope':('RPG',2009),
}
POPULAR = ['Halo 3','Halo: Reach','Halo 4','Gears of War','Gears of War 2','Gears of War 3',
 'Grand Theft Auto V','Grand Theft Auto IV','Red Dead Redemption','Forza Motorsport 4','Forza Horizon',
 "Assassin's Creed II","Assassin's Creed IV: Black Flag",'Call of Duty: Black Ops II',
 'Call of Duty: Modern Warfare 2','Call of Duty 4: Modern Warfare','Battlefield 4','Battlefield 3',
 'Minecraft: Xbox 360 Edition','The Elder Scrolls V: Skyrim','Fallout 3','Fallout: New Vegas',
 'Mass Effect 2','Mass Effect 3','Batman: Arkham City','Batman: Arkham Asylum','BioShock','BioShock Infinite',
 'Portal 2','Left 4 Dead 2','Fable II','Fable III','Resident Evil 5','Dead Space','Alan Wake','Dark Souls',
 'Borderlands 2','Far Cry 3','Tomb Raider','Metal Gear Solid V: The Phantom Pain','Bayonetta',
 'Sonic Generations','Burnout Paradise','Need for Speed: Most Wanted','FIFA 14','PES 2013','Mortal Kombat',
 'Injustice: Gods Among Us','Street Fighter IV','Tekken 6','LEGO Marvel Super Heroes','Just Cause 2',
 'Sleeping Dogs','Mafia II','Max Payne 3','Dishonored','Hitman: Absolution','Dead Rising 2','Saints Row: The Third',
 'Prototype 2','Terraria','Castle Crashers','Limbo','The Walking Dead','Destiny','Titanfall','Watch Dogs',
 'Alien: Isolation','South Park: The Stick of Truth','Final Fantasy XIII','Lost Odyssey','Crackdown',
 'Halo Wars','Gears of War: Judgment','Forza Motorsport 3','DiRT 3','GRID 2','UFC Undisputed 3','WWE 2K14',
 'Dragon Ball Z: Battle of Z','Naruto Shippuden: Ultimate Ninja Storm 3','Castlevania: Lords of Shadow',
 'Darksiders II','Deus Ex: Human Revolution','Dead Space 2','Resident Evil 6','Devil May Cry 4',
 'Ninja Gaiden II','Guitar Hero III: Legends of Rock','Kinect Adventures!','Dance Central 3']
POP_RANK = {norm_key(t): i + 1 for i, t in enumerate(POPULAR)}

ACRONYMS = {'gta','fifa','pes','ufc','wwe','lego','nba','nfl','nhl','mlb','f1','mx','atv','xbla','hd','3d','ii','iii','iv','v','vi','vii','viii','ix','xi','xii','xiii','xiv','xv','dc','dbz','rpg','fps','usa','eu','jp','vs','dx','ex','gt','ssx','kof','snk','capcom','sega','namco','ea','thq','2k','jr','sr','la','ny','uk','ww2','wwii','007','360','xbox','odst','anniversary','psp','ds','gba','snes','nes','n64','ps1','ps2','ps3','pc','vr','ai','io','hd2','mmo','mmorpg','pt','br','eua','dlc','goty','remix','edition'}
SMALL = {'the','of','and','a','an','in','on','to','for','de','da','do','das','dos','e','o','as','os','um','uma','no','na','em','por','com','sem','ao','à','el','la','los','las','y','del'}

def title_case(slug_words):
    out = []
    for i, w in enumerate(slug_words):
        lw = w.lower()
        if lw in ACRONYMS:
            out.append(lw.upper() if lw not in ('edition','remix') else lw.capitalize())
        elif lw in SMALL and i > 0:
            out.append(lw)
        elif re.fullmatch(r'v?\d+(\.\d+)*', lw):
            out.append(lw)
        elif "'" in lw:
            out.append("'".join(p.capitalize() for p in lw.split("'")))
        else:
            out.append(lw.capitalize())
    t = ' '.join(out)
    t = re.sub(r'\bAssassins\b', "Assassin's", t)
    t = re.sub(r'\bDont\b', "Don't", t); t = re.sub(r'\bCant\b', "Can't", t)
    t = re.sub(r'\bWont\b', "Won't", t); t = re.sub(r'\bIts\b', "It's", t)
    return t

CUT_PATTERNS = [
    r'-xbox-360-rgh.*$', r'-xbox-360.*$', r'-xbox-classic.*$', r'-xbox-one.*$',
    r'-legendado.*$', r'-dublado.*$', r'-pt-br.*$', r'-port-20\d\d.*$', r'-port$',
    r'-rgh.*$', r'-20(2[0-9])$', r'-v\d+(-\d+)*.*$' ,
]
# vX.Y so corta se vier seguido de lixo conhecido; tratado abaixo com cuidado
def clean_slug(slug):
    s = slug.strip('/').lower()
    s = re.sub(r'-(xbox-360-rgh|xbox-360|xbox-classic|xbox-one|rgh)(-|$).*$', '', s)
    s = re.sub(r'-(legendado|dublado|traduzido|em-portugues).*$', '', s)
    s = re.sub(r'-pt-br(-.*)?$', '', s)
    s = re.sub(r'-port(-20\d\d)?$', '', s)
    s = re.sub(r'-20(2[0-9])$', '', s)
    s = re.sub(r'-v\d+(-\d+){0,3}$', '', s)
    s = re.sub(r'-(beta|demo|full|completo|atualizado|atualizada|nova-versao|versao-de-1-disco|1-disco)$', '', s)
    words = [w for w in s.split('-') if w]
    return title_case(words)

NON_GAME = re.compile(r'^(emulador|como |tutorial|atualizacao|lista |guia |pack de|tema |avatar|gamerpic|dlc |title update|tu |auror|freestyle|dashlaunch|xexmenu|horizon |mod menu|save editor|conquistas|detonado)', re.I)

def main():
    xml = open(os.path.join(DATA, 'tokyo-sitemap.xml'), encoding='utf-8', errors='ignore').read()
    slugs = sorted(set(re.findall(r'/post/([^<\s]+)', xml)))
    tokyo = []
    seen = set()
    port_keys = set()  # flag 8 = port/homebrew (so marcacao, sem link nenhum)
    for slug in slugs:
        title = clean_slug(slug)
        if re.search(r'-(port|portado|portada|homebrew)(-|$)', slug):
            port_keys.add(norm_key(title))
        if not title or len(title) < 2 or NON_GAME.match(title):
            continue
        k = norm_key(title)
        if k in seen:
            continue
        seen.add(k); tokyo.append(title)

    games = json.load(open(os.path.join(DATA, 'x360db-games.json')))
    by_key = {}
    for g in games:
        title = re.sub(r'\s+', ' ', (g.get('title') or '')).strip()
        if not title:
            continue
        k = norm_key(title)
        # prefere entrada com capa+genero+data
        score = (bool(g.get('boxart')), bool(g.get('genre')), bool(g.get('release_date')))
        if k not in by_key or score > by_key[k][0]:
            by_key[k] = (score, g, title)

    def meta(g):
        genre = ''
        for gn in (g.get('genre') or []):
            if gn != 'Kinect':
                genre = GENRE_PT.get(gn, 'Outro'); break
        else:
            if g.get('genre'):
                genre = 'Kinect'
        year = 0
        rd = g.get('release_date') or ''
        if re.match(r'^\d{4}', rd):
            y = int(rd[:4])
            if 2005 <= y <= 2018:
                year = y
        return genre, year, (g.get('id') or '') if g.get('boxart') else ''

    def lev(a,b,cap=2):
        if abs(len(a)-len(b))>cap: return cap+1
        prev=list(range(len(b)+1))
        for i,ca in enumerate(a,1):
            cur=[i]
            for j,cb in enumerate(b,1):
                cur.append(min(prev[j]+1,cur[j-1]+1,prev[j-1]+(ca!=cb)))
            if min(cur)>cap: return cap+1
            prev=cur
        return prev[-1]
    from collections import defaultdict
    by_first=defaultdict(list)
    for kk in by_key: by_first[kk.split(' ')[0]].append(kk)
    catalog = {}  # key -> [title, genre, year, titleId, pop]
    matched = 0
    for title in tokyo:
        k = norm_key(title)
        entry = by_key.get(k)
        if not entry and len(k) >= 8:
            best=None
            for cand in by_first.get(k.split(' ')[0],[]):
                d=lev(k,cand)
                if d<=2 and (best is None or d<best[0]): best=(d,cand)
            if best: entry=by_key[best[1]]; k=best[1]
        if entry:
            _, g, proper = entry
            genre, year, tid = meta(g)
            # titulo "proper" da base costuma ter caixa melhor; mantem o do site se tiver edicao util
            use_title = proper if len(proper) >= len(title) - 12 else title
            matched += 1
        else:
            genre, year, tid, use_title = '', 0, '', title
        catalog[k] = [use_title, genre, year, tid, POP_RANK.get(k, 0)]

    added = 0
    for k, (score, g, title) in by_key.items():
        if k in catalog:
            continue
        low = title.lower()
        if any(x in low for x in [' demo', 'demo ', 'trailer', 'gamerpic', 'avatar item', 'theme pack']):
            continue
        if not re.search(r'[a-zA-Z]', title):
            continue
        genre, year, tid = meta(g)
        catalog[k] = [title, genre, year, tid, POP_RANK.get(k, 0)]
        added += 1

    # overrides + garante populares
    for k, (genre, year) in OVERRIDES.items():
        kk = norm_key(k)
        if kk in catalog:
            catalog[kk][1] = genre; catalog[kk][2] = year
    for t in POPULAR:
        k = norm_key(t)
        if k not in catalog:
            g = OVERRIDES.get(norm(t), ('', 0))
            catalog[k] = [t, g[0], g[1], '', POP_RANK[k]]
        else:
            catalog[k][4] = POP_RANK[k]
            if len(t) > 3:
                catalog[k][0] = t

    for k,tid in {'assassins creed iv black flag':'555308C2','halo 3 odst':'4D530877'}.items():
        if k in catalog: catalog[k][3]=tid
    # --- XboxUnity: TitleID, existe capa, existe TU (so informacao, sem download) ---
    unity = json.load(open(os.path.join(DATA, 'unity-titles.json')))
    unity_by_tid = {u['TitleID'].upper(): u for u in unity}
    unity_by_name = {}
    for u in unity:
        k = norm_key(u['Name'])
        if k not in unity_by_name or int(u['Covers']) > int(unity_by_name[k]['Covers']):
            unity_by_name[k] = u
    # adiciona titulos do Unity que ainda nao estao no catalogo (com capa)
    # ports/homebrew conhecidos que nem sempre trazem marcacao na fonte
    KNOWN_PORTS = {'hollow knight','cuphead','balatro','celeste','stardew valley',
      'the binding of isaac repentance','super mario 64','minecraft java edition',
      'subway surfers','happy wheels 360','gorilla tag 360','cloverpit 360',
      'street chaves','deus ex goty edition','fallout','slay the spire 2'}
    port_keys |= KNOWN_PORTS
    NON_GAME_HB = re.compile(r'^(aurora|freestyle|dashlaunch|xexmenu|emulador|.*360$|'
      r'(3do|amiga|amstrad|atari|commodore|mame|nes|snes|sega|game ?boy|nintendo|playstation|psp|dosbox|scummvm).*|.*(trainer|switcher|emulator|dashboard|installer|file manager|save editor|mod menu).*)$', re.I)
    added_unity = 0
    for u in unity:
        k = norm_key(u['Name'])
        if u['TitleType'] == 'HomeBrew':
            port_keys.add(k)
            title_hb = re.sub(r'\s+', ' ', u['Name']).strip()
            if k not in catalog and int(u['Covers']) > 0 and re.search(r'[a-zA-Z]', title_hb) \
               and not NON_GAME_HB.match(title_hb) and not NON_GAME.match(title_hb):
                catalog[k] = [title_hb, '', 0, u['TitleID'].upper(), 0]
                added_unity += 1
            continue
        if k in catalog or int(u['Covers']) == 0:
            continue
        title = re.sub(r'\s+', ' ', u['Name']).strip()
        if not re.search(r'[a-zA-Z]', title):
            continue
        catalog[k] = [title, '', 0, u['TitleID'].upper(), POP_RANK.get(k, 0)]
        added_unity += 1
    known_cids = {}
    cid_file = os.path.join(DATA, 'unity-cover-ids.json')
    if os.path.exists(cid_file):
        known_cids = json.load(open(cid_file))
    rows = []
    unity_cover = tu_count = 0
    for k, (title, genre, year, tid, pop) in catalog.items():
        u = unity_by_tid.get((tid or '').upper()) or unity_by_name.get(k)
        flags = 0
        if tid:
            flags |= 4  # capa retrato na base x360db (fallback)
        if u:
            tid = u['TitleID'].upper()
            if int(u['Covers']) > 0:
                flags |= 1; unity_cover += 1
            if int(u['Updates']) > 0:
                flags |= 2; tu_count += 1
            if u['TitleType'] == 'HomeBrew':
                flags |= 8
        if k in port_keys or norm_key(title) in port_keys:
            flags |= 8
        rows.append([title, genre, year, tid, pop, flags, known_cids.get(tid, '')])
    rows.sort(key=lambda r: norm_key(r[0]))
    with_cover = sum(1 for r in rows if r[5] & 1)
    print(f"ports_marcados={sum(1 for r in rows if r[5] & 8)} ")
    print(f'adicionados_unity={added_unity} com_capa_unity={unity_cover} com_info_TU={tu_count} cids_embutidos={sum(1 for r in rows if r[6])}')
    out = []
    for title, genre, year, tid, pop, flags, cid in rows:
        out.append([title, GENRES.index(genre) if genre in GENRES else 16, year, tid, pop, flags, cid])
    js = ('window.GENRES=' + json.dumps(GENRES, ensure_ascii=False) + ';\n'
          'window.CATALOG=' + json.dumps(out, ensure_ascii=False, separators=(',', ':')) + ';\n')
    dest = os.path.join(ROOT, 'assets', 'catalog.js')
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    open(dest, 'w', encoding='utf-8').write(js)
    print(f'tokyo slugs={len(slugs)} titulos_limpos={len(tokyo)} casados_x360db={matched}')
    print(f'adicionados_da_base={added} catalogo_final={len(rows)} com_capa_remota={with_cover} sem_capa={len(rows)-with_cover}')
    print(f'catalog.js={len(js)//1024} KB')

if __name__ == '__main__':
    main()
