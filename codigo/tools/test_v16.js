// Testes da v1.6 (node tools/test_v16.js)
// Aba PS2, capas/fundos de ports, imagem da colecao, roleta com PS2,
// migracao sem perder dados da v1.5.1.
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

check("versao >= 1.6 (recursos da 1.6 seguem)",
  /android:versionCode="(9|[1-9][0-9]+)"/.test(manifest));
check("chave Pix atual presente", html.includes("3558592a-f37e-4af5-b19a-79a5c0443a5f"));
check("sem promessa de beta", !/beta antecipada/i.test(html));

// ports embutidos
const slugs = ["gorilla-tag","hollow-knight","god-of-war-ghost-of-sparta",
  "street-chaves-ii","pokemon-stadium","stardew-valley"];
let portTotal = 0;
for (const slug of slugs) {
  for (const kind of ["cover","bg"]) {
    const p = path.join(root, "assets/ports", slug + "-" + kind + ".jpg");
    const ok = fs.existsSync(p) && fs.statSync(p).size > 5000;
    if (ok) portTotal += fs.statSync(p).size;
    check("port embutido " + slug + " " + kind, ok);
  }
}
check("ports cabem no orcamento", portTotal < 2.5 * 1024 * 1024,
  (portTotal / 1048576).toFixed(2) + " MB");

// catalogo PS2
const ps2src = fs.readFileSync(path.join(root, "assets/ps2.js"), "utf8");
check("ps2.js sem link de download de jogo",
  !/site-de-download|download.*\.iso|\.iso\b/i.test(ps2src));

// capas PS2 embutidas (populares)
const ps2coversDir = path.join(root, "assets/ps2covers");
const ps2coverFiles = fs.existsSync(ps2coversDir)
  ? fs.readdirSync(ps2coversDir).filter(f => f.endsWith(".webp")) : [];
let ps2coverTotal = 0;
for (const f of ps2coverFiles)
  ps2coverTotal += fs.statSync(path.join(ps2coversDir, f)).size;
check("capas PS2 populares embutidas", ps2coverFiles.length >= 200,
  ps2coverFiles.length + " capas, " + (ps2coverTotal / 1048576).toFixed(2) + " MB");
check("capas PS2 cabem no orcamento", ps2coverTotal <= 6.5 * 1024 * 1024);

// ---- comportamento ----
function makeEl() {
  return {
    style: {}, children: [], _attrs: {}, innerHTML: "", textContent: "", value: "",
    parentNode: null,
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
// estado como o da v1.5.1 (sem ps2Games): migracao nao pode perder nada
store["colecao360_v1"] = JSON.stringify({
  games: [{id:"g1",title:"Halo 3",genre:"Tiro",year:2007,format:"fisico",
    status:"jogando",rating:5,notes:"nota antiga",tid:"4D5307E6",cid:"225",flags:7,
    customCover:"",addedAt:1700000000000,updatedAt:1700000000000},
   {id:"g2",title:"Forza Motorsport 4",genre:"Corrida",year:2011,format:"fisico",
    status:"zerado",rating:4,notes:"",tid:"4D530910",cid:"",flags:7,
    customCover:"",addedAt:1700000000000,updatedAt:1700000000000}],
  settings: {name:"Genys",accent:"#7ac142",accent2:"#4c8a1d",view:"grid",
    sort:"nome",covers:true,skin:"classico",fontSize:"normal",mode:"simples"},
  dismissed: [], coverCache: {}, coverAlt: {}, coverFail: {}, achSeen: [],
  synCache: {}, synCacheV: 2, xbox: null, onboarded: true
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
  Image: function(){}, FileReader: function(){},
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(root, "assets/catalog.js"), "utf8"), sandbox);
vm.runInContext(ps2src, sandbox);
vm.runInContext(scripts[scripts.length - 1] +
  "\n;globalThis.__api={getState:function(){return state},load:load,save:save," +
  "buildPS2:buildPS2,searchPS2:searchPS2,addPS2:addPS2,ps2Slug:ps2Slug," +
  "ps2InCollection:ps2InCollection,rouletteCandidates:rouletteCandidates," +
  "backupText:backupText,viewPS2:viewPS2,coverHTML:coverHTML," +
  "getPS2CAT:function(){return PS2CAT},PORT_ART:PORT_ART,NAV_VIEWS:NAV_VIEWS," +
  "PS2_ROWS:PS2_ROWS,ps2DiscoverHTML:ps2DiscoverHTML,ps2RowsHTML:ps2RowsHTML," +
  "getGenreCounts:function(){return PS2_GENRE_COUNTS},normKey:normKey};",
  sandbox);
const A = sandbox.__api;

A.load();
let st = A.getState();
check("migracao mantem jogos 360", st.games.length === 2 &&
  st.games[0].notes === "nota antiga");
check("migracao cria ps2Games vazio", Array.isArray(st.ps2Games) && st.ps2Games.length === 0);
check("aba PS2 na navegacao", A.NAV_VIEWS.some(v => v[0] === "ps2") &&
  !A.NAV_VIEWS.some(v => v[0] === "ajuda"));

A.buildPS2();
const cat = A.getPS2CAT();
check("catalogo PS2 grande", cat.length > 4000, cat.length + " titulos");
const r1 = A.searchPS2("god of war", 5);
check("busca PS2 acha God of War", r1.length && /God of War/.test(r1[0].title),
  r1.map(c => c.title).join(" | "));
const r2 = A.searchPS2("gta san andreas", 5);
check("busca PS2 tolerante", r2.length > 0, r2.map(c => c.title).join(" | "));
const r3 = A.searchPS2("final fantasi 10", 10);
check("busca PS2 com erro de escrita", r3.some(c => /Final Fantasy X/.test(c.title)),
  r3.map(c => c.title).join(" | "));

const gow = r1[0];
const added = A.addPS2(gow, "tenho");
st = A.getState();
check("adiciona PS2 separado do 360", st.ps2Games.length === 1 &&
  st.games.length === 2 && added.platform === "ps2");
A.addPS2(gow, "quero");
check("PS2 duplicado nao duplica", A.getState().ps2Games.length === 1);
check("ps2InCollection", !!A.ps2InCollection(gow.title));
check("slug PS2", A.ps2Slug("Grand Theft Auto: San Andreas") ===
  "grand-theft-auto-san-andreas", A.ps2Slug("Grand Theft Auto: San Andreas"));

// capa PS2: embutida primeiro (slug), com nome exato pra reserva de rede
const coverHtml = A.coverHTML(added, "md");
check("coverHTML PS2 com slug e arquivo",
  coverHtml.includes('data-platform="ps2"') &&
  coverHtml.includes("data-ps2slug=") && coverHtml.includes("data-ps2cover="));

// roleta: inclui PS2 nao zerado, exclui zerado
const pool = A.rouletteCandidates("");
check("roleta inclui PS2 e 360 jogando, exclui zerado",
  pool.some(g => g.platform === "ps2") &&
  pool.some(g => g.title === "Halo 3") &&
  !pool.some(g => g.title === "Forza Motorsport 4"),
  pool.map(g => g.title).join(" | "));

// backup inclui PS2
const bk = JSON.parse(A.backupText());
check("backup inclui ps2Games", Array.isArray(bk.ps2Games) && bk.ps2Games.length === 1);

// tela PS2 renderiza
const view = A.viewPS2();
check("viewPS2 renderiza colecao", /PlayStation 2/.test(view) && /God of War/.test(view));

// tema por console: PS2 azul/preto, Xbox verde
check("tema PS2 azul/preto no CSS",
  html.includes("body.console-ps2") && html.includes("--accent:#1e90e8") &&
  html.includes('id="logo360"') && html.includes("console-ps2"));
check("sem logo oficial PlayStation/Sony",
  !/src="[^"]*(playstation|sony)[^"]*\.(png|jpg|webp|svg)"/i.test(html));

// descoberta PS2: fileiras curadas resolvem no catalogo
let rowTitles = 0, rowMiss = [];
for (const r of A.PS2_ROWS) for (const t of r[2]) {
  rowTitles++;
  if (!cat.some(c => c.k === A.normKey(t))) rowMiss.push(t);
}
check("fileiras de descoberta PS2", A.PS2_ROWS.length >= 8 && rowTitles >= 120,
  A.PS2_ROWS.length + " fileiras, " + rowTitles + " titulos");
check("titulos das fileiras existem no catalogo", rowMiss.length === 0,
  rowMiss.join(" | "));
const disc = A.ps2DiscoverHTML();
check("descobrir renderiza generos e joias",
  /Joias escondidas/.test(disc) && /data-ps2genre/.test(disc) &&
  /God of War/.test(disc));
const gc = A.getGenreCounts();
check("contagem por genero PS2", Object.keys(gc).length >= 8 &&
  Object.values(gc).reduce((a,b)=>a+b,0) > 1500,
  JSON.stringify(gc));

// ports definidos
check("ports definidos (6 da 1.6 + lote 1)", A.PORT_ART.length >= 6 &&
  A.PORT_ART.some(p => p.slug === "stardew-valley"));

console.log(fails ? ("\n" + fails + " FALHA(S)") : "\nTodos os testes passaram");
process.exit(fails ? 1 : 0);
