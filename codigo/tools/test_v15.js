// Testes da v1.5 (node tools/test_v15.js)
// Sinopses melhores + auto-sync Xbox + fim das repeticoes + onboarding.
"use strict";
const fs = require("fs"), vm = require("vm"), path = require("path");
const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "assets/index.html"), "utf8");
const java = fs.readFileSync(path.join(root,
  "src/com/colecao360/app/MainActivity.java"), "utf8");
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);

function makeEl() {
  return {
    style: {}, children: [], _attrs: {}, innerHTML: "", textContent: "", value: "",
    parentNode: null, disabled: false,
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
const KEY = "chave-teste-nao-vaza";
store["colecao360_v1"] = JSON.stringify({
  games: [
    {id:"g1",title:"Halo 3",genre:"Tiro",year:2007,format:"fisico",status:"jogando",
     rating:5,notes:"minha nota",tid:"4D5307E6",cid:"225",flags:7,customCover:"",
     addedAt:1700000000000,updatedAt:1700000000000},
    {id:"g2",title:"LEGO Batman",genre:"Ação",year:2008,format:"fisico",status:"tenho",
     rating:4,notes:"",tid:"",cid:"",flags:0,customCover:"",
     addedAt:1700000000000,updatedAt:1700000000000}
  ],
  settings: {name:"Genys",accent:"#7ac142",accent2:"#4c8a1d",view:"grid",sort:"nome",
    covers:true,mode:"simples",skin:"classico",fontSize:"normal"},
  dismissed: [], coverCache: {}, coverFail: {}, achSeen: [], synCache: {},
  synCacheV: 1, onboarded: true,
  xbox: {xuid: "2533274800000001", gamertag: "GenysBR",
    gamerscore: 12345, avatar: "", connectedAt: 1700000000000,
    lastSync: Date.now(), totalPlayed: 2, games: {}}
});

store["colecao360_xbox_key"] = KEY;
// mock do OpenXBL via ponte: conta requisicoes e responde conforme o cenario
let xboxCalls = [], xboxMode = "ok";
function xboxReply(pathName) {
  if (xboxMode === "429") return [429, ""];
  if (xboxMode === "erro") return [500, ""];
  if (pathName === "/account") return [200, JSON.stringify({profileUsers: [{
    id: "2533274800000001",
    settings: [
      {id: "Gamertag", value: "GenysBR"},
      {id: "Gamerscore", value: "13000"},
      {id: "GameDisplayPicRaw", value: "https://example.com/a.png"}]}]})];
  if (pathName.indexOf("/player/titleHistory/") === 0)
    return [200, JSON.stringify({titles: [
      {titleId: "1297287142", name: "Halo 3", type: "Game",
       titleHistory: {lastTimePlayed: "2026-12-01T00:00:00Z"}},
      {titleId: "1297287440", name: "Forza Motorsport 4", type: "Game",
       titleHistory: {lastTimePlayed: "2026-12-02T00:00:00Z"}},
      {titleId: "999999999", name: "Jogo Fora Do Catalogo XYZ", type: "Game",
       titleHistory: {lastTimePlayed: "2026-12-03T00:00:00Z"}}]})];
  if (pathName.indexOf("/achievements/player/") === 0)
    return [200, JSON.stringify({titles: [
      {titleId: "1297287142", name: "Halo 3", type: "Game",
       achievement: {currentAchievements: 10, totalAchievements: 79,
         currentGamerscore: 300, totalGamerscore: 1750}}]})];
  return [404, ""];
}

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
    fetchCoverInfo: function(tid, id) {
      setTimeout(() => sandbox.__coverInfoResult(id, tid === "4D5307E6" ? "225" : ""), 5);
    },
    fetchXbox: function(pathName, key, id) {
      xboxCalls.push(pathName);
      const [status, body] = xboxReply(pathName);
      setTimeout(() => sandbox.__xboxResult(id, status, body), 5);
    },
    fetchWiki: function(title, id) {
      setTimeout(() => sandbox.__wikiResult(id, {candidates: [
        {lang: "pt", type: "standard", disambig: true,
         description: "desambiguação", extract: "Pode referir-se a vários jogos e filmes antigos."},
        {lang: "en", type: "standard", disambig: false,
         description: "2011 racing video game",
         extract: "Corrida Maluca XYZ is a racing video game developed by Turn 10 Studios for the Xbox 360. " +
           "It was released in October 2011. The game features over 500 cars from 80 manufacturers and " +
           "includes the Autovista mode, which lets players inspect detailed car models. Players race on " +
           "tracks around the world and progress through a career mode with events tailored to the cars " +
           "in their garage. The game received critical acclaim upon release and sold millions of copies."}
      ]}), 5);
    }
  }
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(root, "assets/catalog.js"), "utf8"), sandbox);
vm.runInContext(fs.readFileSync(path.join(root, "assets/synopses.js"), "utf8"), sandbox);
vm.runInContext(scripts[scripts.length - 1] +
  "\n;globalThis.__api={getState:function(){return state},CAT:CAT," +
  "unityCoverURL:unityCoverURL,viewInicio:viewInicio,viewConfig:viewConfig," +
  "viewAjuda:viewAjuda,renderNav:renderNav,VIEWS:VIEWS,NAV_VIEWS:NAV_VIEWS," +
  "recommendations:recommendations,hiddenGems:hiddenGems,franchiseOf:franchiseOf," +
  "offlineSynopsis:offlineSynopsis,fetchSynopsis:fetchSynopsis," +
  "synopsisLooksRight:synopsisLooksRight,fallbackSynopsis:fallbackSynopsis," +
  "shouldAutoSyncXbox:shouldAutoSyncXbox,maybeAutoSyncXbox:maybeAutoSyncXbox," +
  "performXboxSync:performXboxSync,syncXbox:syncXbox," +
  "exportBackupJSON:backupText," +
  "quickAddHTML:quickAddHTML,supportCardHTML:supportCardHTML};",
  sandbox);
const A = sandbox.__api;
let fails = 0;
function check(name, cond, extra) {
  console.log((cond ? "ok   " : "FALHA") + " " + name + (extra ? " — " + extra : ""));
  if (!cond) fails++;
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
const st = A.getState();

(async function main() {
  // ---- sinopses embutidas ----
  const syn = sandbox.SYNOPSES || {};
  const total = Object.keys(syn).length;
  const kinds = {};
  Object.values(syn).forEach(v => { kinds[v[2]] = (kinds[v[2]] || 0) + 1; });
  check("sinopses offline em quantidade", total >= 1400, total + " " + JSON.stringify(kinds));
  const halo = A.offlineSynopsis({title: "Halo 3", genre: "Tiro", year: 2007});
  check("Halo 3 com sinopse pt boa",
    !!halo && halo.lang === "pt" && halo.text.length >= 250 &&
    /Master Chief|Covenant/.test(halo.text),
    halo && halo.text.slice(0, 80));
  const jet = A.offlineSynopsis({title: "Jet Car Stunts", genre: "Corrida", year: 2014});
  check("Jet Car Stunts com sinopse pt", !!jet && jet.lang === "pt" && jet.text.length >= 150);
  const lens = Object.values(syn).map(v => v[0].length).sort((a,b)=>a-b);
  check("sinopse mediana substancial", lens[Math.floor(lens.length/2)] >= 300,
    "mediana=" + lens[Math.floor(lens.length/2)]);

  // sob demanda: desambiguacao recusada, en aceito com selo
  st.synCache = {};
  const synEn = await new Promise(res =>
    A.fetchSynopsis({title: "Corrida Maluca XYZ", genre: "Corrida", year: 2011}, res));
  check("desambiguacao recusada e en aceito", synEn.lang === "en" && synEn.text.length >= 140,
    synEn.lang + " " + synEn.text.slice(0, 60));
  check("selo/fonte da sinopse en", /Wikipédia \(en\)/.test(synEn.src));
  check("fallback honesto curto",
    A.fallbackSynopsis({title: "Obscuro", genre: "Puzzle", year: 2009}).length < 220);
  check("java busca introducao completa", java.includes("prop=extracts") &&
    java.includes("exintro=1") && java.includes("candidates"));

  // ---- capas da 1.4.1 intactas ----
  check("capa via Cover.php https (sem montar assets na mao)",
    A.unityCoverURL("225", "small", "4D5307E6") ===
    "https://xboxunity.net/Resources/Lib/Cover.php?cid=225&size=small");
  check("java corrige redirect do XboxUnity",
    java.includes("fixArtRedirect") && java.includes('startsWith("http:/")'));
  check("hero sem padding que estica capa",
    /\.hero \.cover\{[^}]*padding-top:0/.test(html));

  // ---- sem repeticoes ----
  check("navegacao unica (sem Ajuda na barra inferior)",
    !A.NAV_VIEWS.some(v => v[0] === "ajuda") && A.NAV_VIEWS.length === 5);
  check("sem abas no topo do HTML", !html.includes('id="topTabs"'));
  check("ajuda acessivel pelo ? e por Config",
    html.includes('id="helpBtn"') && A.viewConfig().includes('data-go2="ajuda"'));
  const home = A.viewInicio();
  check("home simples sem cartao de perfil duplicado",
    !home.includes("jogos na coleção") && home.includes("Recomendados pra você"));
  check("diferente pra variar aparece no simples",
    home.includes("Diferente pra variar"));
  check("contagem discreta no cabecalho", html.includes('id="helloSub"'));

  // recomendacoes diversificadas mesmo com LEGO na colecao
  for (let i = 0; i < 6; i++)
    st.games.push({id: "lx" + i, title: "LEGO Teste " + i, genre: "Aventura",
      year: 2010, status: "tenho", rating: 5, notes: "", addedAt: 1, updatedAt: 1});
  const recs = A.recommendations(12);
  const byFranchise = {};
  recs.forEach(r => { const f = A.franchiseOf(r.c.title);
    byFranchise[f] = (byFranchise[f] || 0) + 1; });
  check("max 2 da mesma franquia nas recomendacoes",
    Math.max(...Object.values(byFranchise)) <= 2, JSON.stringify(byFranchise));
  let reasonRepeat = false;
  for (let i = 1; i < recs.length; i++)
    if (recs[i].reason === recs[i-1].reason) reasonRepeat = true;
  check("motivos nao repetem em sequencia", !reasonRepeat,
    recs.map(r => r.reason).join(" | "));
  st.games = st.games.filter(g => g.id.indexOf("lx") !== 0);

  // ---- onboarding ----
  check("quem ja tem jogos nao ve onboarding de novo", st.onboarded === true);
  const savedGames = st.games, savedXbox = st.xbox;
  st.games = []; st.xbox = null; st.onboarded = false;
  const first = A.viewInicio();
  check("onboarding com 3 caminhos",
    first.includes("Tenho conta Xbox") && first.includes("Quero montar minha coleção") &&
    first.includes("Estou sem capa na Aurora") && first.includes("Só quero olhar primeiro"));
  check("apoio/Pix nao aparece antes de usar", A.supportCardHTML() === "");
  const quick = A.quickAddHTML();
  check("montar colecao: populares com + em 1 toque",
    (quick.match(/data-add/g) || []).length >= 8 &&
    quick.includes("Pronto, ver minha coleção"));
  st.games = savedGames; st.xbox = savedXbox; st.onboarded = true;

  // ---- auto-sync ----
  check("nao sincroniza se recente", A.shouldAutoSyncXbox(Date.now()) === false);
  st.xbox.lastSync = Date.now() - 7 * 60 * 60 * 1000;
  check("sincroniza se passou de 6h", A.shouldAutoSyncXbox(Date.now()) === true);
  st.settings.xboxAutoSync = false;
  check("nao sincroniza se desligado", A.shouldAutoSyncXbox(Date.now()) === false);
  st.settings.xboxAutoSync = true;
  check("config tem interruptor do auto-sync",
    A.viewConfig().includes("Sincronizar conta Xbox automaticamente") &&
    A.viewConfig().includes("Sincronizar agora"));

  // sincronizacao completa: 3 requisicoes em paralelo, importa direto
  xboxCalls = [];
  const before = st.games.length;
  A.maybeAutoSyncXbox();
  check("3 requisicoes disparadas de uma vez", xboxCalls.length === 3,
    xboxCalls.join(", "));
  await sleep(80);
  check("jogo novo entrou sozinho", st.games.length === before + 1 &&
    st.games.some(g => g.title === "Forza Motorsport 4" && g.status === "tenho"));
  check("existente nao foi sobrescrito",
    st.games.find(g => g.title === "Halo 3").notes === "minha nota" &&
    st.games.find(g => g.title === "Halo 3").status === "jogando");
  check("fora do catalogo nao polui a colecao",
    !st.games.some(g => g.title.indexOf("Fora Do Catalogo") >= 0));
  check("perfil/gamerscore atualizaram", st.xbox.gamerscore === 13000);
  check("aviso de jogos novos guardado", st.xbox.notice && st.xbox.notice.added === 1);

  // de novo: sem duplicar
  st.xbox.lastSync = Date.now() - 7 * 60 * 60 * 1000;
  A.maybeAutoSyncXbox();
  await sleep(80);
  check("segunda sincronizacao nao duplica", st.games.length === before + 1);

  // erro nao trava e entra em backoff
  xboxMode = "erro";
  st.xbox.lastSync = Date.now() - 7 * 60 * 60 * 1000;
  A.performXboxSync({auto: true});
  await sleep(3000); // retry unico de 5xx apos 1,2s
  check("erro registra backoff", st.xbox.lastFailAt > 0);
  check("backoff impede nova tentativa automatica",
    A.shouldAutoSyncXbox(Date.now()) === false);
  xboxMode = "429";
  st.xbox.lastFailAt = 0;
  A.performXboxSync({auto: true});
  await sleep(80);
  check("429 com backoff maior", st.xbox.lastFailStatus === 429 &&
    A.shouldAutoSyncXbox(Date.now() + 90 * 60 * 1000) === false &&
    A.shouldAutoSyncXbox(Date.now() + 3 * 60 * 60 * 1000) === true);
  xboxMode = "ok";
  st.xbox.lastFailAt = 0; st.xbox.lastFailStatus = 0;

  // chave fora do backup
  if (A.exportBackupJSON) {
    check("chave OpenXBL fora do backup", !A.exportBackupJSON().includes(KEY));
  } else {
    check("backup nao inclui xbox (codigo)", !/xbox:\s*state\.xbox/.test(html));
  }

  console.log(fails ? ("\n" + fails + " FALHA(S)") : "\nTODOS PASSARAM");
  process.exit(fails ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
