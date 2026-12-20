// Testes de logica da v1.4 (node tools/test_v14.js)
// Dados ricos, sinopses offline, fundos/sons, pacote Aurora, Play Protect.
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
// dados da v1.3 (sem os campos novos de settings)
store["colecao360_v1"] = JSON.stringify({
  games: [
    {id:"g1",title:"Halo 3",genre:"Tiro",year:2007,format:"fisico",status:"zerado",rating:5,notes:"",tid:"4D5307E6",cid:"225",flags:7,customCover:"",addedAt:1700000000000,updatedAt:1700000000000},
    {id:"g2",title:"Kinect Adventures!",genre:"Kinect",year:2010,format:"fisico",status:"tenho",rating:0,notes:"",tid:"",cid:"",flags:0,customCover:"",addedAt:1700000001000,updatedAt:1700000001000}
  ],
  settings: {name:"Genys",accent:"#7ac142",accent2:"#4c8a1d",view:"grid",sort:"nome",covers:true,skin:"classico",fontSize:"normal"},
  dismissed: [], coverCache: {}, coverFail: {}, achSeen: [], synCache: {}, xbox: null
});
store["colecao360_xbox_key"] = "CHAVE-SECRETA-NAO-PODE-VAZAR";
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
    body: Object.assign(makeEl(), { contains: () => false }),
    documentElement: { style: { setProperty(){} } }
  },
  Image: function(){}, FileReader: function(){}
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
for (const f of ["catalog.js", "meta.js", "synopses.js"]) {
  const fp = path.join(root, "assets", f);
  if (fs.existsSync(fp)) vm.runInContext(fs.readFileSync(fp, "utf8"), sandbox);
}
vm.runInContext(scripts[scripts.length - 1] +
  "\n;globalThis.__api={getState:function(){return state},CAT:CAT," +
  "metaFor:metaFor,metaHTML:metaHTML,offlineSynopsis:offlineSynopsis," +
  "fetchSynopsis:fetchSynopsis,exploreCatalog:exploreCatalog," +
  "buildZip:buildZip,crc32:crc32,textBytes:textBytes,auroraReadme:auroraReadme," +
  "cleanFileName:cleanFileName,artActionsHTML:artActionsHTML," +
  "shareAppText:shareAppText,viewAjuda:viewAjuda,viewConfig:viewConfig," +
  "backupText:backupText,searchCatalog:searchCatalog,viewInicio:viewInicio," +
  "offlineCoverUrls:offlineCoverUrls,fmtBytes:fmtBytes,BG_THEMES:BG_THEMES};",
  sandbox);
const A = sandbox.__api;
let fails = 0;
function check(name, cond, extra) {
  console.log((cond ? "ok   " : "FALHA") + " " + name + (extra ? " — " + extra : ""));
  if (!cond) fails++;
}

// compatibilidade + novos padroes
const st = A.getState();
check("dados anteriores lidos", st.games.length === 2);
check("novos padroes de settings", st.settings.bgTheme === "padrao" &&
  st.settings.sound === true && st.settings.avatarFrame === "nenhuma",
  JSON.stringify(st.settings));
check("catalogo intacto", A.CAT.length === 7527, String(A.CAT.length));

// meta alinhada e conteudo real
check("META alinhada ao catalogo", Array.isArray(sandbox.META) &&
  sandbox.META.length === A.CAT.length,
  sandbox.META ? String(sandbox.META.length) : "sem META");
const halo = A.CAT.find(c => c.title === "Halo 3");
const hm = A.metaFor(halo);
check("meta do Halo 3 (dev/pub/nota)", !!hm && /Bungie/i.test(hm.dev) &&
  /Microsoft/i.test(hm.pub) && hm.rating >= 4, JSON.stringify(hm));
check("metaHTML mostra desenvolvedora", /Bungie/i.test(A.metaHTML(halo)));
let comDev = 0, comNota = 0, comData = 0, kinect = 0, coop = 0;
for (const c of A.CAT) {
  const m = A.metaFor(c);
  if (!m) continue;
  if (m.dev) comDev++;
  if (m.rating) comNota++;
  if (m.date) comData++;
  if (m.kinect) kinect++;
  if (m.coop) coop++;
}
check("meta cobre milhares de jogos", comDev > 3000 && comNota > 3000,
  `dev=${comDev} nota=${comNota} data=${comData} kinect=${kinect} coop=${coop}`);

// filtros novos do Explorar
const kin = A.exploreCatalog("", "", "popular", false, false, false, "kinect");
check("filtro Kinect funciona", kin.length > 10 &&
  kin.every(c => { const m = A.metaFor(c); return (m && m.kinect) || c.genre === "Kinect"; }),
  String(kin.length));
const bem = A.exploreCatalog("", "", "popular", false, false, false, "bemavaliados");
check("filtro bem avaliados", bem.length > 100 &&
  bem.every(c => { const m = A.metaFor(c); return m && m.rating >= 4; }),
  String(bem.length));
const xbla = A.exploreCatalog("", "", "popular", false, false, false, "xbla");
check("filtro XBLA", xbla.length > 100, String(xbla.length));

// sinopses offline
const synCount = sandbox.SYNOPSES ? Object.keys(sandbox.SYNOPSES).length : 0;
check("sinopses offline embutidas (>=500)", synCount >= 500, String(synCount));
const off = A.offlineSynopsis(halo);
check("sinopse offline do Halo 3", !!off && off.text.length >= 70 &&
  /Halo/i.test(off.text) && /offline/i.test(off.src),
  off ? off.text.slice(0, 80) : "sem sinopse");
let synGot = null;
A.fetchSynopsis(halo, e => { synGot = e; });
check("fetchSynopsis usa offline primeiro", !!synGot && /offline/i.test(synGot.src));

// ZIP do pacote Aurora: estrutura e CRC
const zip = A.buildZip([
  {name: "LEIAME.txt", data: A.textBytes(A.auroraReadme(["Halo 3"]))},
  {name: "Aurora/User/Import/4D5307E6/cover.png", data: new Uint8Array([137,80,78,71,1,2,3])},
  {name: "Aurora/User/Import/4D5307E6/titlename.txt", data: A.textBytes("Halo 3\r\n")}
]);
const zipText = Buffer.from(zip).toString("latin1");
check("zip com assinatura PK", zip[0] === 0x50 && zip[1] === 0x4B);
check("zip tem pasta TitleID da Aurora",
  zipText.includes("Aurora/User/Import/4D5307E6/cover.png") &&
  zipText.includes("Aurora/User/Import/4D5307E6/titlename.txt"));
check("LEIAME explica importacao", /Settings > Assets > Import/.test(A.auroraReadme(["Halo 3"])) &&
  /User\\Import/.test(A.auroraReadme(["Halo 3"])));
check("crc32 confere (vetor conhecido)",
  A.crc32(A.textBytes("123456789")) === 0xCBF43926);
check("nome de arquivo limpo",
  A.cleanFileName('Halo: Reach / GOTY?', " - capa", "png") === "Halo- Reach - GOTY- - capa.png",
  A.cleanFileName('Halo: Reach / GOTY?', " - capa", "png"));

// botoes de arte nos detalhes
const art = A.artActionsHTML(halo);
check("detalhes tem baixar capa/fundo/aurora/alternativas",
  /Baixar capa/.test(art) && /Baixar fundo/.test(art) &&
  /Pacote pra Aurora/.test(art) && /capas alternativas/i.test(art) &&
  /fundo do app/i.test(art));

// Play Protect: FAQ + texto de divulgacao
const ajuda = A.viewAjuda();
check("FAQ explica aviso do Play Protect",
  /Play Protect/.test(ajuda) && /Instalar sem análise/.test(ajuda) &&
  /Coleção 360/.test(ajuda));
check("FAQ explica pacote Aurora e offline",
  /Pacote pra Aurora/.test(ajuda) && /capas embutidas/.test(ajuda) &&
  /CC BY-SA/.test(ajuda));
const share = A.shareAppText();
check("divulgacao avisa do Play Protect sem link inventado",
  /Play Protect/.test(share) && /Instalar sem análise/.test(share) &&
  !/https?:\/\//.test(share));

// configuracoes novas + backup sem chave
const cfg = A.viewConfig();
check("config tem fundo/sons/moldura/offline",
  /Fundo do app/.test(cfg) && /Sons da interface/.test(cfg) &&
  /Moldura do avatar/.test(cfg) && /Capas offline/.test(cfg) &&
  /versão 1\.5/.test(cfg));
check("backup nao vaza chave OpenXBL",
  !A.backupText().includes("CHAVE-SECRETA"));
check("temas de fundo definidos", A.BG_THEMES.length >= 8);
check("urls offline da colecao", A.offlineCoverUrls().length >= 1,
  A.offlineCoverUrls().join(" "));
check("fmtBytes", A.fmtBytes(1536) === "2 KB" && /MB/.test(A.fmtBytes(3*1024*1024)));

// busca continua rapida com dados novos
const t0 = Date.now();
for (let i = 0; i < 30; i++) A.searchCatalog("assasins creed", 24);
const per = (Date.now() - t0) / 30;
console.log("bench busca: " + per.toFixed(2) + " ms/chamada");
check("busca rapida (<25ms)", per < 25, per.toFixed(2) + "ms");

if (fails) { console.log(fails + " teste(s) falharam"); process.exit(1); }
console.log("Todos os testes passaram");
process.exit(0);
