// Testes da v1.5.1 (node tools/test_v151.js)
// Capas embutidas no APK: exibicao instantanea sem rede; rede so como
// reserva (sem capa embutida ou capa alternativa escolhida).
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

// ---- arquivos embutidos ----
const coversDir = path.join(root, "assets/covers");
const files = fs.existsSync(coversDir) ? fs.readdirSync(coversDir)
  .filter(f => f.endsWith(".webp")) : [];
check("milhares de capas embutidas", files.length > 5000, files.length + " arquivos");
let total = 0;
for (const f of files) total += fs.statSync(path.join(coversDir, f)).size;
check("capas cabem no orcamento", total < 76 * 1024 * 1024,
  (total / 1048576).toFixed(1) + " MB, media " +
  Math.round(total / Math.max(1, files.length) / 1024) + " KB");
for (const [tid, nome] of [["4D5307E6", "Halo 3"], ["5841144F", "Jet Car Stunts"],
                           ["545408A7", "GTA V"], ["5454082B", "Red Dead Redemption"]]) {
  const p = path.join(coversDir, tid + ".webp");
  const ok = fs.existsSync(p) && fs.statSync(p).size > 2000 &&
    fs.readFileSync(p).slice(0, 4).toString() === "RIFF";
  check("capa embutida valida: " + nome, ok);
}
check("versao 1.5.1 code 8",
  manifest.includes('android:versionCode="8"') &&
  manifest.includes('android:versionName="1.5.1"'));
check("chave Pix nova presente, antiga ausente",
  html.includes("3558592a-f37e-4af5-b19a-79a5c0443a5f") &&
  !/chave Pix[^<]*@/.test(html));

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
store["colecao360_v1"] = JSON.stringify({
  games: [{id:"g1",title:"Halo 3",genre:"Tiro",year:2007,format:"fisico",
    status:"jogando",rating:5,notes:"",tid:"4D5307E6",cid:"225",flags:7,
    customCover:"",addedAt:1700000000000,updatedAt:1700000000000}],
  settings: {name:"Genys",accent:"#7ac142",accent2:"#4c8a1d",view:"grid",
    sort:"nome",covers:true,skin:"classico",fontSize:"normal",mode:"simples"},
  dismissed: [], coverCache: {}, coverAlt: {}, coverFail: {}, achSeen: [],
  synCache: {}, synCacheV: 2, xbox: null, onboarded: true
});
let bridgeCalls = 0;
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
    documentElement: { style: { setProperty(){} } }
  },
  Image: function(){}, FileReader: function(){},
  AndroidBridge: {
    fetchCoverInfo: function(tid, id) {
      bridgeCalls++;
      setTimeout(() => sandbox.__coverInfoResult(id, "225"), 5);
    }
  }
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(root, "assets/catalog.js"), "utf8"), sandbox);
vm.runInContext(scripts[scripts.length - 1] +
  "\n;globalThis.__api={getState:function(){return state}," +
  "loadCover:loadCover,coverHTML:coverHTML,chosenCoverId:chosenCoverId};",
  sandbox);
const A = sandbox.__api;
const sleep = ms => new Promise(r => setTimeout(r, ms));
function coverEl(attrs) {
  const e = makeEl();
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  return e;
}

(async function main() {
  const st = A.getState();
  // embutida primeiro, sem tocar na ponte/rede
  let el = coverEl({"data-tid":"4D5307E6","data-cid":"225","data-alt":"0",
    "data-csize":"small","data-flags":"7","data-custom":"0"});
  A.loadCover(el);
  let img = el.children[el.children.length - 1];
  check("capa embutida carrega local", !!img && img.src === "covers/4D5307E6.webp",
    img && img.src);
  check("sem chamada de rede pra capa embutida", bridgeCalls === 0);
  if (img && img.onload) img.onload();
  check("embutida ganha classe loaded", !!img && img.classList.contains("loaded"));

  // sem capa embutida (erro no arquivo) -> reserva de rede assume
  el = coverEl({"data-tid":"4D5307E6","data-cid":"","data-alt":"0",
    "data-csize":"small","data-flags":"7","data-custom":"0"});
  A.loadCover(el);
  img = el.children[el.children.length - 1];
  if (img && img.onerror) img.onerror();
  await sleep(60);
  img = el.children[el.children.length - 1];
  check("fallback de rede apos erro da embutida",
    !!img && img.src ===
    "https://xboxunity.net/Resources/Lib/Cover.php?cid=225&size=small",
    img && img.src);
  check("fallback usou a ponte uma vez", bridgeCalls === 1);

  // capa alternativa escolhida vence a embutida
  st.coverAlt["4D5307E6"] = "99999";
  const htmlAlt = A.coverHTML({title:"Halo 3",genre:"Tiro",year:2007,
    tid:"4D5307E6",cid:"225",flags:7}, "md");
  check("coverHTML marca alternativa", htmlAlt.includes('data-alt="1"') &&
    htmlAlt.includes('data-cid="99999"'));
  check("chosenCoverId prefere alternativa",
    A.chosenCoverId({tid:"4D5307E6",cid:"225"}) === "99999");
  el = coverEl({"data-tid":"4D5307E6","data-cid":"99999","data-alt":"1",
    "data-csize":"small","data-flags":"7","data-custom":"0"});
  A.loadCover(el);
  img = el.children[el.children.length - 1];
  check("alternativa carrega da rede, nao a embutida",
    !!img && img.src ===
    "https://xboxunity.net/Resources/Lib/Cover.php?cid=99999&size=small",
    img && img.src);
  delete st.coverAlt["4D5307E6"];

  // baixar capas desligado: embutida continua (nao gasta dados), rede nao
  st.settings.covers = false;
  el = coverEl({"data-tid":"5841144F","data-cid":"","data-alt":"0",
    "data-csize":"small","data-flags":"5","data-custom":"0"});
  A.loadCover(el);
  img = el.children[el.children.length - 1];
  check("embutida aparece mesmo com download desligado",
    !!img && img.src === "covers/5841144F.webp", img && img.src);
  if (img && img.onerror) img.onerror();
  await sleep(30);
  check("sem rede com download desligado", el.children.length === 0);
  st.settings.covers = true;

  // capa personalizada nao e substituida
  el = coverEl({"data-tid":"4D5307E6","data-cid":"225","data-alt":"0",
    "data-csize":"small","data-flags":"7","data-custom":"1"});
  A.loadCover(el);
  check("personalizada intacta", el.children.length === 0);

  console.log(fails ? ("\n" + fails + " FALHA(S)") : "\nTODOS PASSARAM");
  process.exit(fails ? 1 : 0);
})();
