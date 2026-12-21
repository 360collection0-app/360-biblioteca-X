// Testes da v1.6.1 (node tools/test_v161.js)
// Embaralhar intuitivo (sem repetir a selecao anterior), slug das capas
// PS2 embutidas (God of War II e cia.) e capas extras de jogos da conta
// Xbox (Asphalt 8 / Bleach: Brave Souls) como fallback por nome.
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

check("versao >= 1.6.1 (correcoes da 1.6.1 seguem)",
  /android:versionCode="(1[0-9]|[2-9][0-9]+)"/.test(manifest));
check("sem promessa de beta", !/beta antecipada/i.test(html));
check("rotulo claro do embaralhar",
  (html.match(/Mostrar outros/g) || []).length >= 3 &&
  !html.includes(">Embaralhar<") && !html.includes("Embaralhar seleção"));

// capas extras embutidas
for (const f of ["asphalt-8-airborne.webp", "bleach-brave-souls.webp"]) {
  const p = path.join(root, "assets/extra-covers", f);
  check("capa extra embutida " + f,
    fs.existsSync(p) && fs.statSync(p).size > 3000,
    fs.existsSync(p) ? fs.statSync(p).size + " bytes" : "ausente");
}

// ---- comportamento ----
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
// estado como o da v1.6 (com PS2): atualizar nao pode perder nada
store["colecao360_v1"] = JSON.stringify({
  games: [{id:"g1",title:"Halo 3",genre:"Tiro",year:2007,format:"fisico",
    status:"jogando",rating:5,notes:"",tid:"4D5307E6",cid:"225",flags:7,
    customCover:"",addedAt:1700000000000,updatedAt:1700000000000},
   {id:"g2",title:"Asphalt 8: Airborne",genre:"",year:0,format:"fisico",
    status:"tenho",rating:0,notes:"",tid:"4B4909E4",cid:"",flags:0,
    customCover:"",addedAt:1700000000000,updatedAt:1700000000000},
   {id:"g3",title:"Bleach: Brave Souls",genre:"",year:0,format:"fisico",
    status:"tenho",rating:0,notes:"",tid:"",cid:"",flags:0,
    customCover:"",addedAt:1700000000000,updatedAt:1700000000000}],
  ps2Games: [{id:"p1",title:"God of War II",genre:"Ação e aventura",year:2007,
    format:"fisico",status:"tenho",rating:0,notes:"",platform:"ps2",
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
  Image: function(){}, FileReader: function(){},
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(root, "assets/catalog.js"), "utf8"), sandbox);
vm.runInContext(fs.readFileSync(path.join(root, "assets/ps2.js"), "utf8"), sandbox);
vm.runInContext(scripts[scripts.length - 1] +
  "\n;globalThis.__api={getState:function(){return state},load:load," +
  "buildPS2:buildPS2,ps2Slug:ps2Slug,coverHTML:coverHTML,hiddenGems:hiddenGems," +
  "currentGems:currentGems,shuffledSelection:shuffledSelection,hashSeed:hashSeed," +
  "extraCoverFor:extraCoverFor,ps2GenreSelection:ps2GenreSelection," +
  "getPS2CAT:function(){return PS2CAT},getUI:function(){return ui}," +
  "tryFallback:tryFallback,loadCoverNetwork:loadCoverNetwork};",
  sandbox);
const A = sandbox.__api;
A.load();
const st = A.getState();
check("migracao mantem 360 e PS2", st.games.length === 3 && st.ps2Games.length === 1);

// ---- embaralhar: semente muda a ordem de verdade ----
const h0 = A.hashSeed("Jet Car Stunts", 0), h1 = A.hashSeed("Jet Car Stunts", 1);
check("hashSeed muda com a semente", h0 !== h1 && Math.abs(h0 - h1) > 1000,
  h0 + " -> " + h1);

// gems: cada toque, selecao nova sem repetir a anterior
let prev = A.currentGems(8).map(r => r.c.k);
check("gems iniciais", prev.length === 8);
let gemOk = true, gemInfo = [];
for (let tap = 0; tap < 5; tap++) {
  A.getUI().gemSeed++;
  const next = A.currentGems(8).map(r => r.c.k);
  const repeated = next.filter(k => prev.includes(k)).length;
  gemInfo.push("toque " + (tap + 1) + ": " + repeated + " repetidos");
  if (next.length !== 8 || repeated > 0) gemOk = false;
  prev = next;
}
check("embaralhar gems nao repete a selecao anterior", gemOk, gemInfo.join("; "));
// hiddenGems puro com avoid tambem nao repete
const g1 = A.hiddenGems(10, 42).map(r => r.c.k);
const g2 = A.hiddenGems(10, 43, g1).map(r => r.c.k);
check("hiddenGems com avoid nao repete",
  g2.length === 10 && g2.every(k => !g1.includes(k)));

// PS2 Descobrir: genero grande, cada toque 24 novos
A.buildPS2();
const ui = A.getUI();
const counts = {};
A.getPS2CAT().forEach(c => { if (c.genre) counts[c.genre] = (counts[c.genre] || 0) + 1; });
const bigGenre = Object.keys(counts).sort((a, b) => counts[b] - counts[a])[0];
ui.ps2Genre = bigGenre;
let ps2Prev = A.ps2GenreSelection().shown.map(c => c.k);
check("selecao PS2 inicial", ps2Prev.length === 24,
  bigGenre + " (" + counts[bigGenre] + " jogos)");
let ps2Ok = true, ps2Info = [];
for (let tap = 0; tap < 5; tap++) {
  ui.ps2SeedByGenre[bigGenre] = (ui.ps2SeedByGenre[bigGenre] || 0) + 1;
  const next = A.ps2GenreSelection().shown.map(c => c.k);
  const repeated = next.filter(k => ps2Prev.includes(k)).length;
  ps2Info.push("toque " + (tap + 1) + ": " + repeated + " repetidos");
  if (next.length !== 24 || repeated > 0) ps2Ok = false;
  ps2Prev = next;
}
check("embaralhar PS2 nao repete a selecao anterior", ps2Ok, ps2Info.join("; "));
// genero pequeno: repete so o minimo pra encher
const small = Array.from({length: 30}, (_, i) => ({k: "jogo " + i}));
const s1 = A.shuffledSelection(small, 24, 0, [], c => c.k).map(c => c.k);
const s2 = A.shuffledSelection(small, 24, 1, s1, c => c.k).map(c => c.k);
const sRep = s2.filter(k => s1.includes(k)).length;
check("genero pequeno repete so o necessario",
  s2.length === 24 && sRep === 18, sRep + " repetidos de 24 (pool de 30)");

// ---- slug PS2: alias God of War II + auditoria completa ----
check("slug God of War II", A.ps2Slug("God of War II") === "god-of-war-ii",
  A.ps2Slug("God of War II"));
check("slug apostrofo", A.ps2Slug("Baldur's Gate: Dark Alliance") ===
  "baldur-s-gate-dark-alliance", A.ps2Slug("Baldur's Gate: Dark Alliance"));
check("slug &", A.ps2Slug("Beyond Good & Evil") === "beyond-good-evil",
  A.ps2Slug("Beyond Good & Evil"));
check("slug comum continua igual",
  A.ps2Slug("Grand Theft Auto: San Andreas") === "grand-theft-auto-san-andreas");
const coverDir = path.join(root, "assets/ps2covers");
const coverFiles = new Set(fs.readdirSync(coverDir)
  .filter(f => f.endsWith(".webp")).map(f => f.slice(0, -5)));
const reachable = new Set();
for (const c of A.getPS2CAT()) {
  const slug = A.ps2Slug(c.title);
  if (coverFiles.has(slug)) reachable.add(slug);
}
check("todas as capas PS2 embutidas sao alcancaveis pelo slug",
  reachable.size === coverFiles.size,
  reachable.size + "/" + coverFiles.size + " arquivos");
const gow2 = A.coverHTML(st.ps2Games[0], "md");
check("coverHTML God of War II aponta pro arquivo certo",
  gow2.includes('data-ps2slug="god-of-war-ii"') &&
  fs.existsSync(path.join(coverDir, "god-of-war-ii.webp")));

// ---- capas extras da conta: fallback por nome normalizado ----
check("fallback Asphalt 8",
  A.extraCoverFor("Asphalt 8: Airborne") === "extra-covers/asphalt-8-airborne.webp");
check("fallback Bleach",
  A.extraCoverFor("Bleach: Brave Souls") === "extra-covers/bleach-brave-souls.webp");
check("fallback tolera caixa/pontuacao",
  A.extraCoverFor("ASPHALT 8 - AIRBORNE") === "extra-covers/asphalt-8-airborne.webp" &&
  A.extraCoverFor("bleach brave souls") === "extra-covers/bleach-brave-souls.webp");
check("sem fallback pra jogo comum", A.extraCoverFor("Halo 3") === "");
const asphaltHtml = A.coverHTML(st.games[1], "md");
check("coverHTML do Asphalt carrega data-extra",
  asphaltHtml.includes('data-extra="extra-covers/asphalt-8-airborne.webp"'));
// ordem do fallback: x360db (flags&4) vem antes da capa extra
function fakeCoverEl(attrs) {
  const el = makeEl();
  for (const k in attrs) el.setAttribute(k, attrs[k]);
  return el;
}
const elX = fakeCoverEl({"data-tid":"4B4909E4","data-flags":"4",
  "data-extra":"extra-covers/asphalt-8-airborne.webp"});
A.tryFallback(elX);
check("x360db tentado antes da capa extra",
  elX.children.length === 1 && /x360db/.test(elX.children[0].src || ""),
  elX.children[0] && elX.children[0].src);
A.tryFallback(elX); // x360db falhou -> capa extra
check("capa extra depois do x360db",
  elX.children.length === 2 &&
  elX.children[1].src === "extra-covers/asphalt-8-airborne.webp",
  elX.children[1] && elX.children[1].src);
const elNoNet = fakeCoverEl({"data-tid":"4B4909E4","data-flags":"0",
  "data-extra":"extra-covers/asphalt-8-airborne.webp","data-cid":""});
A.loadCoverNetwork(elNoNet);
check("sem acervo online, capa extra entra direto",
  elNoNet.children.length === 1 &&
  elNoNet.children[0].src === "extra-covers/asphalt-8-airborne.webp");

console.log(fails ? ("\n" + fails + " FALHA(S)") : "\nTodos os testes passaram");
process.exit(fails ? 1 : 0);
