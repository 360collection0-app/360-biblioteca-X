// Testes da v1.4.1 (node tools/test_v141.js)
// Correcao das capas (redirect HTTP quebrado do XboxUnity) + modo simples.
"use strict";
const fs = require("fs"), vm = require("vm"), path = require("path");
const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "assets/index.html"), "utf8");
const java = fs.readFileSync(path.join(root,
  "src/com/colecao360/app/MainActivity.java"), "utf8");
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
if (!scripts.length) { console.error("sem script inline"); process.exit(1); }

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
const els = {}, store = {}, created = [];
// estado envenenado da v1.4: coverFail recente em tudo, sem mode
store["colecao360_v1"] = JSON.stringify({
  games: [
    {id:"g1",title:"Halo 3",genre:"Tiro",year:2007,format:"fisico",status:"jogando",rating:5,notes:"",tid:"4D5307E6",cid:"225",flags:7,customCover:"",addedAt:1700000000000,updatedAt:1700000000000}
  ],
  settings: {name:"Genys",accent:"#7ac142",accent2:"#4c8a1d",view:"grid",sort:"nome",covers:true,skin:"classico",fontSize:"normal"},
  dismissed: [], coverCache: {},
  coverFail: {"4D5307E6": Date.now(), "4D5307D5": Date.now()},
  achSeen: [], synCache: {}, xbox: null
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
    createElement: () => { const e = makeEl(); created.push(e); return e; },
    body: Object.assign(makeEl(), { contains: () => true }),
    documentElement: { style: { setProperty(){} } }
  },
  Image: function(){}, FileReader: function(){},
  AndroidBridge: {
    // simula CoverInfo.php respondendo o CoverID do Halo 3
    fetchCoverInfo: function(tid, id) {
      setTimeout(() => sandbox.__coverInfoResult(id, tid === "4D5307E6" ? "225" : ""), 5);
    }
  }
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(root, "assets/catalog.js"), "utf8"), sandbox);
vm.runInContext(scripts[scripts.length - 1] +
  "\n;globalThis.__api={getState:function(){return state},CAT:CAT," +
  "unityCoverURL:unityCoverURL,loadCover:loadCover,coverHTML:coverHTML," +
  "viewInicio:viewInicio,viewConfig:viewConfig,coverRecentlyFailed:coverRecentlyFailed};",
  sandbox);
const A = sandbox.__api;
let fails = 0;
function check(name, cond, extra) {
  console.log((cond ? "ok   " : "FALHA") + " " + name + (extra ? " — " + extra : ""));
  if (!cond) fails++;
}
const sleep = ms => new Promise(r => setTimeout(r, ms));

(async function main() {
  // migracao: coverFail envenenado limpo, dados e padrao simples
  const st = A.getState();
  check("colecao preservada", st.games.length === 1 && st.games[0].title === "Halo 3");
  check("coverFail antigo limpo na migracao",
    Object.keys(st.coverFail).length === 0 && st.coverFix === 141,
    JSON.stringify(st.coverFail));
  check("limpeza persistida", JSON.parse(store["colecao360_v1"]).coverFix === 141);
  check("modo simples e o padrao", st.settings.mode === "simples", st.settings.mode);
  check("nao esta mais bloqueado por falha antiga",
    A.coverRecentlyFailed("4D5307E6") === false);

  // URL do Cover.php em HTTPS: a ponte nativa segue o redirect corrigido.
  // Montar a URL final na mao quebra: pasta do TitleID varia de caixa
  // (535107e4) e extensao varia (Site.png no Jet Car Stunts/ports) -> 404.
  check("url small via Cover.php https",
    A.unityCoverURL("225", "small", "4D5307E6") ===
    "https://xboxunity.net/Resources/Lib/Cover.php?cid=225&size=small");
  check("url medium via Cover.php https",
    A.unityCoverURL("4061", "medium", "535107E4") ===
    "https://xboxunity.net/Resources/Lib/Cover.php?cid=4061&size=medium");
  check("url large via Cover.php https",
    A.unityCoverURL("20865", "large", "5841144F") ===
    "https://xboxunity.net/Resources/Lib/Cover.php?cid=20865&size=large");
  check("nenhuma url de capa usa http nem monta assets na mao",
    !/^http:/.test(A.unityCoverURL("225", "medium", "4D5307E6")) &&
    !A.unityCoverURL("225", "medium", "4D5307E6").includes("assets.xboxunity"));

  // caminho completo: elemento sem cid -> CoverInfo (ponte) -> img https -> loaded
  function coverEl(attrs) {
    const e = makeEl();
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    return e;
  }
  let el = coverEl({"data-tid":"4D5307E6","data-cid":"","data-csize":"small",
    "data-flags":"7","data-custom":"0","data-alt":"0"});
  A.loadCover(el);
  // v1.5.1: capa embutida primeiro; erro nela cai pra rede (CoverInfo)
  let imgEmb = el.children[el.children.length - 1];
  check("capa embutida primeiro (v1.5.1)",
    !!imgEmb && imgEmb.src === "covers/4D5307E6.webp", imgEmb && imgEmb.src);
  if (imgEmb && imgEmb.onerror) imgEmb.onerror();
  await sleep(60);
  let img = el.children[el.children.length - 1];
  check("CoverInfo -> img com url do Cover.php https",
    !!img && img.src ===
    "https://xboxunity.net/Resources/Lib/Cover.php?cid=225&size=small",
    img && img.src);
  if (img && img.onload) img.onload();
  check("img ganha classe loaded", !!img && img.classList.contains("loaded"));
  check("coverCache guardou o cid", st.coverCache["4D5307E6"] === "225");

  // com cid embutido: direto, sem CoverInfo
  el = coverEl({"data-tid":"4D5307D5","data-cid":"5297","data-csize":"medium",
    "data-flags":"7","data-custom":"0","data-alt":"0"});
  A.loadCover(el);
  img = el.children[el.children.length - 1];
  if (img && img.onerror) img.onerror(); // sem embutida -> rede
  img = el.children[el.children.length - 1];
  check("cid embutido carrega via Cover.php https",
    !!img && img.src ===
    "https://xboxunity.net/Resources/Lib/Cover.php?cid=5297&size=medium",
    img && img.src);

  // falha da imagem: 1 retry rapido e depois fallback x360db
  if (img && img.onerror) img.onerror();
  await sleep(900);
  img = el.children[el.children.length - 1];
  check("retry com parametro r=1", !!img && /[?&]r=1$/.test(img.src || ""), img && img.src);
  if (img && img.onerror) img.onerror();
  img = el.children[el.children.length - 1];
  check("fallback x360db assume",
    !!img && img.src ===
    "https://xenia-manager.github.io/x360db/titles/4D5307D5/artwork/boxart.jpg",
    img && img.src);

  // home simples: busca em destaque, no maximo 2 fileiras, ver mais
  const home = A.viewInicio();
  check("home simples tem busca em destaque", home.includes("homeSearchBtn"));
  check("home simples tem Ver mais", home.includes("homeMoreBtn"));
  check("home simples esconde o excesso",
    !home.includes("PONTOS NO APP") &&
    !home.includes("Sua coleção em números"));
  // v1.5: "Diferente pra variar" aparece tambem no simples (pedido do usuario)
  check("home simples mostra Diferente pra variar",
    home.includes("Diferente pra variar"));
  check("home simples mantem recomendados", home.includes("Recomendados pra você"));
  st.settings.mode = "completo";
  const homeFull = A.viewInicio();
  check("modo completo mostra tudo",
    homeFull.includes("Diferente pra variar") && homeFull.includes("PONTOS NO APP"));
  st.settings.mode = "simples";

  // configuracoes: modo + recarregar capas
  const cfg = A.viewConfig();
  check("config tem modo simples/completo",
    cfg.includes("Modo simples") && cfg.includes("Modo completo"));
  check("config tem Recarregar capas", cfg.includes("reloadCoversBtn"));

  // ponte nativa: host de assets permitido e redirect corrigido
  check("java permite assets.xboxunity.net",
    java.includes("https://assets.xboxunity.net/"));
  check("java corrige redirect http:/ malformado",
    java.includes("fixArtRedirect") && java.includes('startsWith("http:/")'));
  check("java nao segue redirect automaticamente",
    java.includes("setInstanceFollowRedirects(false)"));
  check("cache aceita url final das capas",
    java.includes("assets.xboxunity.net/web/covers/"));

  // capa do destaque (hero) nao herda o padding-top:139% do .cover.md
  check("hero zera o padding-top da capa md",
    /\.hero \.cover\{[^}]*padding-top:0/.test(html));
  // capa alternativa escolhida vence o CoverID embutido na exibicao
  st.coverAlt["4D5307E6"] = "99999";
  check("capa alternativa escolhida aparece na tela",
    A.coverHTML({title:"Halo 3",genre:"Tiro",year:2007,tid:"4D5307E6",
      cid:"225",flags:7}, "md").includes('data-cid="99999"'));
  delete st.coverAlt["4D5307E6"];

  console.log(fails ? ("\n" + fails + " FALHA(S)") : "\nTODOS PASSARAM");
  process.exit(fails ? 1 : 0);
})();
