// Testes de logica da v1.3 (node tools/test_v13.js)
// Conta Xbox via OpenXBL com respostas SIMULADAS (sem chave real).
"use strict";
const fs = require("fs"), vm = require("vm"), path = require("path");
const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "assets/index.html"), "utf8");
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
if (!scripts.length) { console.error("sem script inline"); process.exit(1); }

function makeEl() {
  return {
    style: {}, children: [], _attrs: {}, innerHTML: "", textContent: "", value: "",
    classList: { _s: new Set(),
      add(c){this._s.add(c)}, remove(c){this._s.delete(c)},
      toggle(c,f){f?this._s.add(c):this._s.delete(c)}, contains(c){return this._s.has(c)} },
    setAttribute(k,v){this._attrs[k]=String(v)}, getAttribute(k){return this._attrs[k]||null},
    querySelectorAll(){return []}, querySelector(){return null},
    appendChild(c){this.children.push(c); return c}, removeChild(){},
    focus(){}, click(){}, select(){}, setSelectionRange(){},
  };
}
const els = {}, store = {};
// dados v1.2 (sem campo xbox)
store["colecao360_v1"] = JSON.stringify({
  games: [
    {id:"g1",title:"Halo 3",genre:"Tiro",year:2007,format:"fisico",status:"zerado",rating:5,notes:"obra-prima",tid:"4D5307E6",cid:"225",flags:3,customCover:"",addedAt:1700000000000,updatedAt:1700000000000},
    {id:"g2",title:"Forza Motorsport 4",genre:"Corrida",year:2011,format:"fisico",status:"jogando",rating:4,notes:"",tid:"",cid:"",flags:0,customCover:"",addedAt:1700000001000,updatedAt:1700000001000}
  ],
  settings: {name:"Genys",accent:"#7ac142",accent2:"#4c8a1d",view:"grid",sort:"nome",covers:true,skin:"classico",fontSize:"normal"},
  dismissed: [], coverCache: {}, coverFail: {}, achSeen: [], synCache: {}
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
  "\n;globalThis.__api={getState:function(){return state},CAT:CAT," +
  "parseXboxProfile:parseXboxProfile,parseXboxTitles:parseXboxTitles," +
  "mergeXboxTitles:mergeXboxTitles,matchXboxGames:matchXboxGames," +
  "applyXboxImport:applyXboxImport,storeXboxSummaries:storeXboxSummaries," +
  "xboxSummaryFor:xboxSummaryFor,parseX360Achievements:parseX360Achievements," +
  "xboxErrorMessage:xboxErrorMessage,titleIdToHex:titleIdToHex,titleIdToDec:titleIdToDec," +
  "xboxCardHTML:xboxCardHTML,xboxStepsHTML:xboxStepsHTML,backupText:backupText," +
  "shareCollectionText:shareCollectionText,shareAppText:shareAppText," +
  "XboxProvider:XboxProvider,xboxConnected:xboxConnected,viewInicio:viewInicio," +
  "xboxDetailHTML:xboxDetailHTML,inCollection:inCollection,searchCatalog:searchCatalog};",
  sandbox);
const A = sandbox.__api;
let fails = 0;
function check(name, cond, extra) {
  console.log((cond ? "ok   " : "FALHA") + " " + name + (extra ? " — " + extra : ""));
  if (!cond) fails++;
}
const envelope = payload => ({ content: payload, code: 200 });

// compatibilidade: dados da v1.2 sem xbox
const st = A.getState();
check("dados anteriores lidos", st.games.length === 2 && st.xbox === null);
check("catalogo intacto", A.CAT.length === 7527, String(A.CAT.length));

// TitleID decimal <-> hex do catalogo (Halo 3 = 4D5307E6)
const haloDec = String(parseInt("4D5307E6", 16));
check("decimal vira hex", A.titleIdToHex(haloDec) === "4D5307E6", haloDec);
check("hex continua hex", A.titleIdToHex("5841144f") === "5841144F");
check("hex vira decimal", A.titleIdToDec("4D5307E6") === haloDec);
check("lixo vira vazio", A.titleIdToHex("abc-xyz") === "" && A.titleIdToHex("") === "");

// perfil: formato real (profileUsers + settings), com e sem envelope
const account = envelope({ profileUsers: [{ id: "2535473210914202", settings: [
  { id: "GameDisplayPicRaw", value: "https://images-eds-ssl.xboxlive.com/image?url=abc&format=png" },
  { id: "Gamerscore", value: "19165" },
  { id: "Gamertag", value: "GenysBR" },
  { id: "AccountTier", value: "Gold" } ] }] });
const prof = A.parseXboxProfile(account);
check("perfil parseado", prof && prof.xuid === "2535473210914202" &&
  prof.gamertag === "GenysBR" && prof.gamerscore === 19165 && /https:/.test(prof.avatar),
  JSON.stringify(prof));
check("perfil sem envelope tambem", A.parseXboxProfile(account.content).gamertag === "GenysBR");
check("perfil vazio recusado", A.parseXboxProfile(envelope({ profileUsers: [] })) === null ||
  !A.parseXboxProfile(envelope({ profileUsers: [] })).xuid);

// historico + conquistas simulados
const jetDec = String(parseInt("5841144F", 16));
const history = envelope({ titles: [
  { titleId: haloDec, name: "Halo 3", type: "Game", devices: ["Xbox360"],
    titleHistory: { lastTimePlayed: "2026-12-01T20:00:00Z", visible: true } },
  { titleId: jetDec, name: "Jet Car Stunts", type: "Game",
    titleHistory: { lastTimePlayed: "2026-11-20T20:00:00Z" } },
  { titleId: "1777860928", name: "Halo Infinite", type: "Game" },
  { titleId: "999000111", name: "Netflix", type: "App" },
  { titleId: "555000222", name: "Jogo Obscuro Sem Catalogo XYZ", type: "Game" }
]});
const achTitles = envelope({ titles: [
  { titleId: haloDec, name: "Halo 3", type: "Game",
    achievement: { currentAchievements: 40, totalAchievements: 79,
      currentGamerscore: 900, totalGamerscore: 1750, progressPercentage: 50.6 } },
  { titleId: jetDec, name: "Jet Car Stunts", type: "Game",
    achievement: { currentAchievements: 3, totalAchievements: 20,
      currentGamerscore: 60, totalGamerscore: 400 } },
  // nome levemente diferente, sem titleId util: casa pelo nome/fuzzy
  { titleId: "", name: "Forza Motorsport 4", type: "Game",
    achievement: { currentAchievements: 10, totalAchievements: 48,
      currentGamerscore: 200, totalGamerscore: 1000 } }
]});
const histList = A.parseXboxTitles(history);
const achList = A.parseXboxTitles(achTitles);
check("apps fora da lista", histList.length === 4 && !histList.some(t => t.name === "Netflix"),
  histList.map(t => t.name).join(", "));
check("resumo de conquistas parseado", achList[0].cur === 40 && achList[0].totalG === 1750);
const merged = A.mergeXboxTitles(histList, achList);
check("merge sem duplicar titulo", merged.filter(t => t.name === "Halo 3").length === 1 &&
  merged.length === 5, merged.map(t => t.name).join(", "));
const haloMerged = merged.find(t => t.name === "Halo 3");
check("merge junta historico + conquistas",
  haloMerged.lastPlayed.startsWith("2026-12-01") && haloMerged.cur === 40);

// casamento com catalogo/colecao
const review = A.matchXboxGames(merged);
const byName = n => review.find(r => r.src.name === n);
check("ja tem detectado por TitleID", byName("Halo 3").kind === "owned");
check("ja tem detectado por nome", byName("Forza Motorsport 4").kind === "owned");
check("novo casado por TitleID", byName("Jet Car Stunts").kind === "new" &&
  byName("Jet Car Stunts").cat.title === "Jet Car Stunts");
check("moderno fora do catalogo 360", byName("Halo Infinite").kind === "unknown",
  byName("Halo Infinite").kind);
check("desconhecido marcado", byName("Jogo Obscuro Sem Catalogo XYZ").kind === "unknown");

// importar: so selecionados, sem duplicar nem sobrescrever
st.xbox = { xuid: prof.xuid, gamertag: prof.gamertag, gamerscore: prof.gamerscore,
  avatar: prof.avatar, tier: "Gold", lastSync: 0, totalPlayed: 0, games: {} };
A.storeXboxSummaries(review);
check("resumos guardados", !!A.xboxSummaryFor({ title: "Halo 3", tid: "4D5307E6" }) &&
  A.xboxSummaryFor({ title: "Halo 3", tid: "4D5307E6" }).cur === 40);
check("total jogados + sync", st.xbox.totalPlayed === 5 && st.xbox.lastSync > 0);
const sel = {};
review.forEach((r, i) => { sel[i] = r.kind === "new"; }); // desconhecidos fora
const res1 = A.applyXboxImport(review, "jogando", sel);
check("importa so o novo selecionado", res1.added === 1 &&
  A.inCollection("Jet Car Stunts").status === "jogando", JSON.stringify(res1));
check("nao sobrescreve quem ja tinha",
  A.inCollection("Halo 3").rating === 5 && A.inCollection("Halo 3").notes === "obra-prima" &&
  A.inCollection("Halo 3").status === "zerado");
const review2 = A.matchXboxGames(merged);
check("segunda sincronizacao nao duplica",
  review2.find(r => r.src.name === "Jet Car Stunts").kind === "owned");
const res2 = A.applyXboxImport(review2, "tenho", null);
check("reimportar nao adiciona de novo", res2.added === 2, // os 2 desconhecidos, se selecionados
  JSON.stringify(res2));
check("desconhecido entra como digitado", !!A.inCollection("Halo Infinite"));

// conquistas x360 sob demanda (formato legado)
const x360 = A.parseX360Achievements(envelope({ achievements: [
  { id: 1, titleId: +haloDec, name: "Landfall", gamerscore: 20, unlocked: true },
  { id: 2, titleId: +haloDec, name: "Holdout", gamerscore: 10, unlockedOnline: true },
  { id: 3, titleId: +haloDec, name: "Campaign Complete: Legendary", gamerscore: 125, unlocked: false },
  { id: 4, titleId: +haloDec, name: "Moderno", progressState: "Achieved",
    rewards: [{ type: "Gamerscore", value: "50" }] }
]}));
check("x360 conquistas somadas", x360.cur === 3 && x360.total === 4 &&
  x360.curG === 80 && x360.totalG === 205, JSON.stringify(x360));
check("x360 vazio tolerado", A.parseX360Achievements(envelope({})).total === 0 &&
  A.parseX360Achievements(null).total === 0);

// erros humanos
check("401 chave invalida", /chave/i.test(A.xboxErrorMessage(401)));
check("429 limite", /limite|espere/i.test(A.xboxErrorMessage(429)));
check("0 sem rede", /internet|conex/i.test(A.xboxErrorMessage(0)));
check("500 servico", /fora do ar|instável/i.test(A.xboxErrorMessage(503)));

// chave: fora do backup e de textos compartilhados
const FAKE_KEY = "chave-fake-de-teste-1234567890";
A.XboxProvider.setKey(FAKE_KEY);
check("chave guardada separada", store["colecao360_xbox_key"] === FAKE_KEY &&
  !(store["colecao360_v1"] || "").includes(FAKE_KEY));
check("chave fora do backup", !A.backupText().includes(FAKE_KEY));
check("chave fora do compartilhar", !A.shareCollectionText("colecao").includes(FAKE_KEY) &&
  !A.shareAppText().includes(FAKE_KEY));
check("conectado com chave+perfil", A.xboxConnected() === true);
A.XboxProvider.clearKey();
check("desconectar apaga chave", !store["colecao360_xbox_key"] && !A.xboxConnected());

// assistente guiado: etapas e textos
const steps = A.xboxStepsHTML(2);
check("progresso das etapas", /Passo 2 de 3/.test(steps) && /Abrir o xbl\.io/.test(steps) &&
  /Colar e conectar/.test(steps));
st.xbox = null;
const cardOff = A.xboxCardHTML();
check("card desconectado convida sem obrigar",
  /Conectar minha conta Xbox/.test(cardOff) && /opcional/i.test(cardOff) &&
  /nunca pedimos sua senha/i.test(cardOff));
check("sem botao falso de SSO", !/SSO|login com a Microsoft aqui/i.test(cardOff));

// home diferencia gamerscore da conta x pontos do app
st.xbox = { xuid: prof.xuid, gamertag: "GenysBR", gamerscore: 19165,
  avatar: prof.avatar, lastSync: Date.now(), totalPlayed: 5, games: {} };
A.XboxProvider.setKey(FAKE_KEY);
st.settings.mode = "completo"; // v1.4.1: home simples esconde numeros; completo mostra
const home = A.viewInicio();
check("home mostra conta e diferencia pontos",
  /Gamerscore da conta/.test(home) && /19\.165 G/.test(home) &&
  /PONTOS NO APP/.test(home) && /Da sua conta Xbox/.test(home));
const det = A.xboxDetailHTML({ title: "Halo 3", tid: "4D5307E6" });
check("detalhe sem resumo oferece buscar", /Buscar conquistas na conta/.test(det));
A.XboxProvider.clearKey();

// busca continua rapida
const t0 = Date.now();
for (let i = 0; i < 40; i++) A.searchCatalog("assasins creed", 24);
const ms = (Date.now() - t0) / 40;
console.log("bench busca: " + ms.toFixed(2) + " ms/chamada");
check("busca rapida (<25ms)", ms < 25, ms.toFixed(2) + "ms");

console.log(fails ? ("\n" + fails + " teste(s) falharam") : "\nTodos os testes passaram");
process.exit(fails ? 1 : 0);
