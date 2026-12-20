// Testes de logica da v1.2 (node tools/test_v12.js)
"use strict";
const fs = require("fs"), vm = require("vm"), path = require("path");
const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "assets/index.html"), "utf8");
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
if (!scripts.length) { console.error("sem script inline"); process.exit(1); }

function makeEl() {
  const el = {
    style: {}, children: [], _attrs: {}, innerHTML: "", textContent: "", value: "",
    classList: { _s: new Set(),
      add(c){this._s.add(c)}, remove(c){this._s.delete(c)},
      toggle(c,f){f?this._s.add(c):this._s.delete(c)}, contains(c){return this._s.has(c)} },
    setAttribute(k,v){this._attrs[k]=String(v)}, getAttribute(k){return this._attrs[k]||null},
    querySelectorAll(){return []}, querySelector(){return null},
    appendChild(c){this.children.push(c); return c}, removeChild(){},
    focus(){}, click(){}, select(){}, setSelectionRange(){},
  };
  return el;
}
const els = {};
const store = {};
// dados no formato da v1 (sem skin/fontSize/achSeen/coverFail)
store["colecao360_v1"] = JSON.stringify({
  games: [
    {id:"g1",title:"Halo 3",genre:"Tiro",year:2007,format:"fisico",status:"zerado",rating:5,notes:"",tid:"4D5307E6",cid:"",flags:3,customCover:"",addedAt:1700000000000,updatedAt:1700000000000},
    {id:"g2",title:"Forza Motorsport 4",genre:"Corrida",year:2011,format:"fisico",status:"jogando",rating:4,notes:"",tid:"",cid:"",flags:0,customCover:"",addedAt:1700000001000,updatedAt:1700000001000},
    {id:"g3",title:"Gears of War 3",genre:"Tiro",year:2011,format:"digital",status:"tenho",rating:0,notes:"",tid:"",cid:"",flags:0,customCover:"",addedAt:1700000002000,updatedAt:1700000002000}
  ],
  settings: {name:"Genys",accent:"#7ac142",accent2:"#4c8a1d",view:"grid",sort:"nome",covers:true},
  dismissed: [], coverCache: {}
});
const sandbox = {
  console, setTimeout, clearTimeout, setInterval, clearInterval,
  navigator: {},
  localStorage: {
    getItem: k => (k in store ? store[k] : null),
    setItem: (k,v) => { store[k] = String(v); },
    removeItem: k => { delete store[k]; }
  },
  document: {
    getElementById: id => els[id] || (els[id] = makeEl()),
    querySelectorAll: () => [], querySelector: () => null,
    createElement: () => makeEl(),
    body: Object.assign(makeEl(), { contains: () => false }),
    documentElement: { style: { setProperty(){} } }
  },
  Image: function(){}, FileReader: function(){}
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(root, "assets/catalog.js"), "utf8"), sandbox);
vm.runInContext(scripts[scripts.length - 1] +
  "\n;globalThis.__api={getState:function(){return state},parseBulkList:parseBulkList," +
  "bulkAnalyze:bulkAnalyze,matchBulkName:matchBulkName,rouletteCandidates:rouletteCandidates," +
  "pickRoulette:pickRoulette,achievementsList:achievementsList,gamerscore:gamerscore," +
  "exploreCatalog:exploreCatalog,similarGames:similarGames,shareCollectionText:shareCollectionText," +
  "searchCatalog:searchCatalog,coverRecentlyFailed:coverRecentlyFailed,genreStats:genreStats," +
  "addGame:addGame,inCollection:inCollection,CAT:CAT,hiddenGems:hiddenGems,PORTS:PORTS,"+
  "fallbackSynopsis:fallbackSynopsis,synopsisLooksRight:synopsisLooksRight,fetchSynopsis:fetchSynopsis,"+
  "shareAppText:shareAppText,whereToGetHTML:whereToGetHTML,supportCardHTML:supportCardHTML,PIX_KEY:PIX_KEY,viewInicio:viewInicio};", sandbox);
const A = sandbox.__api;
let fails = 0;
function check(name, cond, extra) {
  console.log((cond ? "ok   " : "FALHA") + " " + name + (extra ? " — " + extra : ""));
  if (!cond) fails++;
}
// compatibilidade v1
const st = A.getState();
check("dados da v1 lidos", st.games.length === 3 && st.games[0].title === "Halo 3");
check("settings novos com padrao", st.settings.skin === "classico" && st.settings.fontSize === "normal");
check("nome da v1 preservado", st.settings.name === "Genys");
check("catalogo 7527", A.CAT.length === 7527, String(A.CAT.length));
// busca com erro
const s1 = A.searchCatalog("assasins creed", 5);
check("busca corrige erro", s1.length && /Assassin/i.test(s1[0].title), s1[0] && s1[0].title);
// importacao em massa
const names = A.parseBulkList("1. Halo 3\nassasins creed 2\nForza Motorsport 4, Gears of War 3\nzzzz qqqq xxxx\n- Red Dead Redemption (2010)");
check("parse da lista", names.length === 6, JSON.stringify(names));
const bulk = A.bulkAnalyze(names);
check("bulk: ja tem detectado", bulk[0].status === "owned", bulk[0].status);
check("bulk: erro de escrita casa", bulk[1].chosen && /Assassin/i.test(bulk[1].chosen.title),
  bulk[1].status + " " + (bulk[1].chosen && bulk[1].chosen.title));
check("bulk: nao encontrado", bulk[4].status === "none", bulk[4].status);
check("bulk: ano entre parenteses removido", bulk[5].chosen && /Red Dead/i.test(bulk[5].chosen.title),
  bulk[5].status + " " + (bulk[5].chosen && bulk[5].chosen.title));
// sorteio
const pool = A.rouletteCandidates("");
check("sorteio so Tenho/Jogando", pool.length === 2 && pool.every(g => g.status === "tenho" || g.status === "jogando"));
check("sorteio filtro genero", A.rouletteCandidates("Corrida").length === 1);
const pick = A.pickRoulette(pool, 0.999, pool[0].id);
check("sorteio evita repetir", pick && pick.id !== pool[0].id, pick && pick.title);
check("sorteio vazio", A.pickRoulette([], 0.5) === null);
// conquistas
const gs = A.gamerscore();
check("gamerscore soma", gs.points > 0 && gs.done >= 2 && gs.total > gs.points,
  gs.points + "G " + gs.done + "/" + gs.count);
check("conquista primeiro zerado", A.achievementsList().some(a => a.id === "zerado1" && a.done));
// explorar
const ex = A.exploreCatalog("Corrida", "2010", "popular", false, false);
check("explorar genero+decada", ex.length > 0 && ex.every(c => c.genre === "Corrida" && c.year >= 2010 && c.year < 2020),
  String(ex.length));
const exTU = A.exploreCatalog("", "", "nome", false, true);
check("explorar so TU", exTU.length > 0 && exTU.every(c => (c.flags & 2) !== 0), String(exTU.length));
// parecidos / estatisticas / compartilhar
const sims = A.similarGames({title:"Halo 3",genre:"Tiro",year:2007}, 10);
check("parecidos da franquia", sims.some(c => /Halo/i.test(c.title)), sims.map(c=>c.title).join(", "));
check("stats de generos", A.genreStats()[0].genre === "Tiro" && A.genreStats()[0].count === 2);
const txt = A.shareCollectionText("colecao");
check("compartilhar texto", /Halo 3/.test(txt) && /Coleção 360/.test(txt));
// capas: falha recente nao repete
st.coverFail["ABC123"] = Date.now();
check("capa recem-falhada nao repete", A.coverRecentlyFailed("ABC123") === true);
st.coverFail["ABC123"] = Date.now() - 7 * 60 * 60 * 1000;
check("capa falhada antiga tenta de novo", A.coverRecentlyFailed("ABC123") === false);
// duplicado nao duplica
const before = st.games.length;
A.addGame({title:"halo 3", status:"tenho"}, true);
check("duplicado nao duplica", st.games.length === before);

// ===== v1.2 =====
// ports
check("ports marcados", A.PORTS.length >= 150, String(A.PORTS.length));
check("hollow knight e port", A.PORTS.some(c => /Hollow Knight/i.test(c.title)));
const exPorts = A.exploreCatalog("", "", "nome", false, false, true);
check("explorar so ports", exPorts.length === A.PORTS.length && exPorts.every(c => c.port),
  String(exPorts.length));
check("busca acha port", A.searchCatalog("hollow knight", 3).some(c => c.port));
// descoberta: diferente do obvio, sem franquia famosa/popular, embaralha
const gems1 = A.hiddenGems(12, 0), gems2 = A.hiddenGems(12, 1);
check("joias escondidas geradas", gems1.length === 12, gems1.map(g=>g.c.title).join(", "));
check("joias sem os obvios", gems1.every(g => !g.c.pop || g.c.pop > 45));
check("joias com motivo natural", gems1.every(g => g.reason && !/porque voce zerou/i.test(g.reason)));
check("embaralhar muda a lista", gems1.map(g=>g.c.title).join() !== gems2.map(g=>g.c.title).join());
check("joias nao repetem colecao", gems1.every(g => !A.inCollection(g.c.title)));
// sinopse: validacao e fallback
const halo = {title:"Halo 3",genre:"Tiro",year:2007};
check("sinopse valida aceita", A.synopsisLooksRight(halo,
  {type:"standard",description:"2007 video game",
   extract:"Halo 3 is a 2007 first-person shooter video game developed by Bungie for the Xbox 360 console. ".repeat(2)}));
check("desambiguacao recusada", !A.synopsisLooksRight(halo,
  {type:"disambiguation",description:"",extract:"Halo 3 pode referir-se a varias coisas diferentes aqui listadas. ".repeat(3)}));
check("texto fora do jogo recusado", !A.synopsisLooksRight({title:"Forza Motorsport 4",genre:"Corrida",year:2011},
  {type:"standard",description:"cidade italiana",
   extract:"Forza e uma comuna italiana da provincia de Messina, na Sicilia, com historia antiga e igrejas. ".repeat(2)}));
const fb = A.fallbackSynopsis({title:"Jet Car Stunts",genre:"Corrida",year:2014});
check("fallback sem inventar enredo", /Corrida/i.test(fb) && /2014/.test(fb), fb);
let synGot = null;
A.fetchSynopsis({title:"Jogo Inexistente Xyz",genre:"Puzzle",year:2010}, e => { synGot = e; });
// v1.5: fallback pode vir async (carrega extras); conferido no fim
// apoio / onde conseguir / compartilhar app
check("pix do Genys no card", A.supportCardHTML().includes("3558592a-f37e-4af5-b19a-79a5c0443a5f"));
check("onde conseguir so loja/busca", /xbox\.com/.test(A.whereToGetHTML({title:"Grand Theft Auto V"})) &&
  !/download.*(jogo|game).*gratis|site-pirata/i.test(A.whereToGetHTML({title:"Grand Theft Auto V"})));
check("compartilhar app sem link inventado", !/https?:\/\//.test(A.shareAppText()));
// home nova renderiza com perfil/hero/fileiras
const home = A.viewInicio();
// v1.5: modo simples sem cartao de perfil duplicado nem pontos na cara
check("home simples sem repeticao", !/profile-card/.test(home) && !/PONTOS NO APP/.test(home));
check("home com descoberta", /Diferente pra variar/.test(home) && /gemShuffle/.test(home));
// desempenho: busca e recomendacoes
function bench(label, fn, n) {
  const t0 = Date.now(); for (let i = 0; i < n; i++) fn();
  const ms = (Date.now() - t0) / n;
  console.log("bench " + label + ": " + ms.toFixed(2) + " ms/chamada");
  return ms;
}
const queries = ["assasins creed","halo reach","forza","gta 5","jet car","resident evil","fifa 14","zzzz qqqq"];
let qi = 0;
const searchMs = bench("busca", () => A.searchCatalog(queries[qi++ % queries.length], 24), 80);
check("busca rapida (<25ms)", searchMs < 25, searchMs.toFixed(2) + "ms");
const gemsMs = bench("joias escondidas", () => A.hiddenGems(12, qi++), 20);
check("descoberta rapida (<60ms)", gemsMs < 60, gemsMs.toFixed(2) + "ms");

setTimeout(() => {
  check("sem ponte nativa usa fallback", !!synGot && /Puzzle/i.test(synGot.text));
  console.log(fails ? ("\n" + fails + " teste(s) falharam") : "\nTodos os testes passaram");
  process.exit(fails ? 1 : 0);
}, 3000);
