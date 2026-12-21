// Testes da v1.7 (node tools/test_v17.js)
// Aba Xbox classico (catalogo, colecao separada, descobrir, tema, backup,
// roleta, capas embutidas alcancaveis) + lote 1 de ports (20 no total).
"use strict";
const fs = require("fs"), vm = require("vm"), path = require("path");
const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "assets/index.html"), "utf8");
const manifest = fs.readFileSync(path.join(root, "AndroidManifest.xml"), "utf8");
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
let fails = 0;
function check(name, cond, extra) {
  console.log((cond ? "ok   " : "FALHA") + " " + name + (extra ? " — " + extra : ""));
  if (!cond) fails++;
}

check("versao 1.7.0 code 11",
  manifest.includes('android:versionCode="11"') &&
  manifest.includes('android:versionName="1.7.0"'));
check("textos internos na 1.7.0",
  html.includes("versão 1.7.0") && !html.includes("versão 1.6.1"));
check("sem promessa de beta", !/beta antecipada/i.test(html));
check("sem site de download de jogos",
  !/site-de-download/i.test(html) &&
  !/site-de-download/i.test(fs.readFileSync(path.join(root, "assets/xb.js"), "utf8")));

// ---- harness com estado da v1.6.1 (360 + PS2, sem xbGames) ----
function makeEl() {
  return {
    style: {}, children: [], _attrs: {}, innerHTML: "", textContent: "", value: "",
    parentNode: null, offsetWidth: 100, scrollLeft: 0,
    classList: { _s: new Set(),
      add(c){this._s.add(c)}, remove(c){this._s.delete(c)},
      toggle(c,f){f?this._s.add(c):this._s.delete(c)}, contains(c){return this._s.has(c)} },
    setAttribute(k,v){this._attrs[k]=String(v)},
    getAttribute(k){return k in this._attrs ? this._attrs[k] : null},
    querySelectorAll(){return []}, querySelector(){return null},
    appendChild(c){c.parentNode=this; this.children.push(c); return c},
    removeChild(c){this.children=this.children.filter(x=>x!==c); c.parentNode=null},
    focus(){}, click(){}, select(){}, setSelectionRange(){},
  };
}
const els = {}, store = {};
store["colecao360_v1"] = JSON.stringify({
  games: [{id:"g1",title:"Halo 3",genre:"Tiro",year:2007,format:"fisico",
    status:"jogando",rating:5,notes:"nota antiga",tid:"4D5307E6",cid:"225",flags:7,
    customCover:"",addedAt:1700000000000,updatedAt:1700000000000}],
  ps2Games: [{id:"p1",title:"God of War II",genre:"Ação e aventura",year:2007,
    format:"fisico",status:"tenho",rating:4,notes:"",platform:"ps2",
    ps2Cover:"God of War II (USA)",addedAt:1700000000000,updatedAt:1700000000000}],
  settings: {name:"Genys",accent:"#7ac142",accent2:"#4c8a1d",view:"grid",
    sort:"nome",covers:true,skin:"classico",fontSize:"normal",mode:"simples"},
  dismissed: [], coverCache: {}, coverAlt: {}, coverFail: {}, achSeen: [],
  synCache: {}, synCacheV: 2, xbox: null, coverFix: 141, onboarded: true
});
const sandbox = {
  console, setTimeout, clearTimeout, setInterval, clearInterval,
  navigator: {}, atob: s => Buffer.from(s, "base64").toString("binary"),
  btoa: s => Buffer.from(s, "binary").toString("base64"),
  localStorage: {
    getItem: k => (k in store ? store[k] : null),
    setItem: (k,v) => { store[k] = String(v); },
    removeItem: k => { delete store[k]; }
  },
  document: {
    getElementById: id => els[id] || (els[id] = makeEl()),
    querySelectorAll: () => [], querySelector: () => null,
    createElement: () => makeEl(),
    body: Object.assign(makeEl(), { contains: () => true }),
    documentElement: { style: { setProperty(){} } },
    head: makeEl()
  },
  Image: function(){}, FileReader: function(){}, scrollTo: function(){},
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(root, "assets/catalog.js"), "utf8"), sandbox);
vm.runInContext(fs.readFileSync(path.join(root, "assets/ps2.js"), "utf8"), sandbox);
vm.runInContext(fs.readFileSync(path.join(root, "assets/xb.js"), "utf8"), sandbox);
vm.runInContext(scripts[scripts.length - 1] +
  "\n;globalThis.__api={getState:function(){return state},load:load,go:go," +
  "buildXB:buildXB,searchXB:searchXB,addXB:addXB,xbSlug:xbSlug," +
  "xbInCollection:xbInCollection,xbStats:xbStats,viewXB:viewXB," +
  "xbDiscoverHTML:xbDiscoverHTML,xbGenreSelection:xbGenreSelection," +
  "rouletteCandidates:rouletteCandidates,backupText:backupText," +
  "importBackup:importBackup,coverHTML:coverHTML,normKey:normKey," +
  "getXBCAT:function(){return XBCAT},getUI:function(){return ui}," +
  "XB_ROWS:XB_ROWS,XB_POPULAR:XB_POPULAR,PORT_ART:PORT_ART,NAV_VIEWS:NAV_VIEWS};",
  sandbox);
const A = sandbox.__api;

A.load();
let st = A.getState();
check("migracao mantem 360 e PS2 com notas",
  st.games.length === 1 && st.games[0].notes === "nota antiga" &&
  st.ps2Games.length === 1 && st.ps2Games[0].rating === 4);
check("migracao cria xbGames vazio",
  Array.isArray(st.xbGames) && st.xbGames.length === 0);
check("aba Classico na navegacao (unica)",
  A.NAV_VIEWS.some(v => v[0] === "xb") && A.NAV_VIEWS.length === 7 &&
  !A.NAV_VIEWS.some(v => v[0] === "ajuda"));

// ---- catalogo Xbox classico ----
A.buildXB();
const cat = A.getXBCAT();
check("catalogo Xbox classico grande", cat.length > 1000, cat.length + " titulos");
const withYear = cat.filter(c => c.year).length;
const withGenre = cat.filter(c => c.genre).length;
check("ano e genero na maioria",
  withYear / cat.length > 0.75 && withGenre / cat.length > 0.6,
  Math.round(withYear * 100 / cat.length) + "% ano, " +
  Math.round(withGenre * 100 / cat.length) + "% genero");
const r1 = A.searchXB("halo", 5);
check("busca acha Halo", r1.length && /Halo/.test(r1[0].title),
  r1.map(c => c.title).join(" | "));
const r2 = A.searchXB("ninja gaiden blak", 10);
check("busca com erro de escrita",
  r2.some(c => /Ninja Gaiden Black/.test(c.title)),
  r2.map(c => c.title).join(" | "));
const r3 = A.searchXB("gta san andreas", 5);
check("busca tolerante GTA", r3.length > 0, r3.map(c => c.title).join(" | "));

// ---- colecao separada ----
const halo2 = cat.find(c => c.title === "Halo 2");
const added = A.addXB(halo2, "tenho");
st = A.getState();
check("adiciona Xbox classico separado",
  st.xbGames.length === 1 && st.games.length === 1 &&
  st.ps2Games.length === 1 && added.platform === "xb" &&
  added.xbCover.indexOf("Halo 2 (USA") === 0 && !/Alpha|Beta/.test(added.xbCover));
A.addXB(halo2, "quero");
check("duplicado nao duplica", A.getState().xbGames.length === 1);
check("xbStats", A.xbStats().total === 1 && A.xbStats().tenho === 1);

// ---- capa: slug, attrs e auditoria das embutidas ----
check("slug com apostrofo e &",
  A.xbSlug("Baldur's Gate - Dark Alliance") === "baldur-s-gate-dark-alliance" &&
  A.xbSlug("Beyond Good & Evil") === "beyond-good-evil");
const coverHtml = A.coverHTML(added, "md");
check("coverHTML Xbox classico",
  coverHtml.includes('data-platform="xb"') &&
  coverHtml.includes('data-xbslug="halo-2"') &&
  coverHtml.includes("XBOX CLÁSSICO"));
const coverDir = path.join(root, "assets/xbcovers");
const coverFiles = new Set(fs.readdirSync(coverDir)
  .filter(f => f.endsWith(".webp")).map(f => f.slice(0, -5)));
const reachable = new Set();
for (const c of cat) {
  const slug = A.xbSlug(c.title);
  if (coverFiles.has(slug)) reachable.add(slug);
}
check("todas as capas embutidas sao alcancaveis pelo slug",
  reachable.size === coverFiles.size && coverFiles.size >= 380,
  reachable.size + "/" + coverFiles.size + " arquivos");

// ---- descobrir: fileiras + embaralhar sem repetir ----
let rowTitles = 0; const rowMiss = [];
for (const r of A.XB_ROWS) for (const t of r[2]) {
  rowTitles++;
  if (!cat.some(c => c.k === A.normKey(t))) rowMiss.push(t);
}
check("fileiras de descoberta", A.XB_ROWS.length >= 10 && rowTitles >= 120,
  A.XB_ROWS.length + " fileiras, " + rowTitles + " titulos");
check("titulos das fileiras e populares existem",
  rowMiss.length === 0 &&
  A.XB_POPULAR.every(t => cat.some(c => c.k === A.normKey(t))),
  rowMiss.join(" | "));
const disc = A.xbDiscoverHTML();
check("descobrir renderiza", /Joias escondidas/.test(disc) &&
  /data-xbgenre/.test(disc) && /Phantom Dust/.test(disc));
const ui = A.getUI();
const counts = {};
cat.forEach(c => { if (c.genre) counts[c.genre] = (counts[c.genre] || 0) + 1; });
const bigGenre = Object.keys(counts).sort((a, b) => counts[b] - counts[a])[0];
ui.xbGenre = bigGenre;
let prev = A.xbGenreSelection().shown.map(c => c.k);
let shuffleOk = prev.length === 24;
for (let tap = 0; tap < 5; tap++) {
  ui.xbSeedByGenre[bigGenre] = (ui.xbSeedByGenre[bigGenre] || 0) + 1;
  const next = A.xbGenreSelection().shown.map(c => c.k);
  if (next.length !== 24 || next.some(k => prev.includes(k))) shuffleOk = false;
  prev = next;
}
check("embaralhar nao repete a selecao anterior", shuffleOk,
  bigGenre + " (" + counts[bigGenre] + " jogos)");

// ---- tela e tema ----
const view = A.viewXB();
check("viewXB renderiza colecao",
  /Xbox clássico/.test(view) && /Halo 2/.test(view) &&
  /data-xbtab="descobrir"/.test(view));
check("tema Xbox classico verde escuro/preto",
  html.includes("body.console-xb") && html.includes("--accent:#52b043") &&
  html.includes("Coleção <span>Xbox</span>"));

// ---- roleta inclui Xbox classico nao zerado ----
const pool = A.rouletteCandidates("");
check("roleta inclui classico, PS2 e 360",
  pool.some(g => g.platform === "xb") && pool.some(g => g.platform === "ps2") &&
  pool.some(g => g.title === "Halo 3"),
  pool.map(g => g.title).join(" | "));

// ---- backup exporta e importa sem duplicar ----
const bk = JSON.parse(A.backupText());
check("backup inclui xbGames",
  Array.isArray(bk.xbGames) && bk.xbGames.length === 1 &&
  bk.ps2Games.length === 1 && bk.games.length === 1);
A.go("xb");
A.importBackup(JSON.stringify({app: "colecao360", version: 1, games: [],
  ps2Games: [], xbGames: [
    {id: "x9", title: "Fable", genre: "RPG", year: 2004, status: "zerado",
     rating: 5, notes: "", platform: "xb", xbCover: "Fable (USA)"},
    {id: "x10", title: "Halo 2", genre: "Tiro", year: 2004, status: "tenho",
     rating: 0, notes: "", platform: "xb", xbCover: "Halo 2 (USA)"}]}));
st = A.getState();
check("importar backup junta classico sem duplicar",
  st.xbGames.length === 2 &&
  st.xbGames.some(g => g.title === "Fable" && g.status === "zerado"));

// ---- ports: 20 (6 antigos + lote 1 aprovado) ----
check("20 ports na secao de capas", A.PORT_ART.length === 20,
  A.PORT_ART.map(p => p.title).join(", "));
let portMiss = [];
for (const p of A.PORT_ART) {
  for (const kind of ["cover", "bg"]) {
    const f = path.join(root, "assets/ports", p.slug + "-" + kind + ".jpg");
    if (!fs.existsSync(f) || fs.statSync(f).size < 5000) portMiss.push(p.slug + "-" + kind);
  }
}
check("capa e fundo de todos os ports embutidos", portMiss.length === 0,
  portMiss.join(" | "));
check("lote 1 entrou (Cuphead, FNAF, Baldi)",
  ["cuphead", "celeste", "undertale", "balatro", "sonic-mania",
   "five-nights-at-freddys", "five-nights-at-freddys-sister-location",
   "bendy-and-the-ink-machine", "baldis-basics"]
    .every(s => A.PORT_ART.some(p => p.slug === s)));

console.log(fails ? ("\n" + fails + " FALHA(S)") : "\nTodos os testes passaram");
process.exit(fails ? 1 : 0);
