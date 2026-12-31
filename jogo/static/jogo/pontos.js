// Conferir ponto por ponto. Tocar em quem ganhou guarda e já passa para o próximo. Dá para fazer tudo pelo teclado (no fim do arquivo).
const $ = id => document.getElementById(id), ler = id => JSON.parse($(id).textContent);
const COMO = {rede: "Rede", fora: "Fora", nao_alcancou: "Não alcançou", winner: "Winner"}, dele = ler("adversario");
const cabecalhos = {"X-CSRFToken": document.querySelector("meta[name=csrf]").content};
let pontos = ler("pontos"), atual = null, como = "", ocupado = false, espera = null, depois = null, filtro = "todos";

const falta = p => p.vale && !p.conferido, indice = () => pontos.findIndex(p => p.id === atual), duvida = tipo => p => p.motivos.some(m => m.tipo === tipo);
// o que cada filtro mostra. "suspeitos" é o botão de revisar: começa pelo que tem mais motivo de dúvida
const FILTROS = {todos: p => p.vale || p.vale_dito, pendentes: falta, confianca: duvida("confianca"), deteccao: duvida("deteccao"), placar: duvida("placar"), conferidos: p => p.conferido || !p.vale && p.vale_dito, suspeitos: p => p.suspeito};
const peso = p => p.motivos.reduce((s, m) => s + m.peso, 0);
const fila = () => { const l = pontos.filter(FILTROS[filtro]); return filtro === "suspeitos" ? l.sort((a, b) => peso(b) - peso(a) || a.ini - b.ini) : l; };
// o ponto na tela continua no caminho mesmo depois que a resposta o tirou do filtro
const caminho = () => { const l = fila(); return l.some(p => p.id === atual) ? l : [...l, pontos[indice()]].filter(Boolean).sort((a, b) => a.ini - b.ini); };
const botoes = [...document.querySelectorAll("[data-ganhei]")], mesa = document.querySelector(".mesao");
for (const c in COMO) { const b = document.createElement("button"); b.type = "button"; b.dataset.como = c; b.textContent = COMO[c]; $("fins").append(b); }

function mostrar(id, novo = true) {
  clearTimeout(espera);
  atual = id;
  const p = pontos.find(q => q.id === id), n = pontos.filter(q => q.vale).indexOf(p);
  if (novo) {
    como = "";
    $("clipe").hidden = !p.tem_clipe;
    $("sem-clipe").hidden = p.tem_clipe;
    if (p.tem_clipe) { $("clipe").poster = p.capa; $("clipe").src = p.clipe; $("clipe").playbackRate = $("lento").ariaPressed === "true" ? .4 : 1; $("clipe").play().catch(() => {}); }
    const url = new URL(location); url.searchParams.set("ponto", id); history.replaceState(null, "", url);
  }
  const valem = pontos.filter(q => q.vale);
  $("quantos-conferidos").textContent = `${valem.filter(q => q.conferido).length} de ${valem.length} conferidos`;
  for (const b of $("filtros").children) { b.lastElementChild.textContent = pontos.filter(FILTROS[b.dataset.filtro]).length; b.setAttribute("aria-pressed", b.dataset.filtro === filtro); b.disabled = !+b.lastElementChild.textContent && b.dataset.filtro !== filtro; }
  const suspeitos = pontos.filter(FILTROS.suspeitos).length;
  $("revisar").lastElementChild.textContent = suspeitos || "";
  $("revisar").disabled = !suspeitos;
  $("revisar").setAttribute("aria-pressed", filtro === "suspeitos");
  $("conferencia").hidden = false;
  $("acabou").hidden = true;
  $("onde").textContent = p.vale ? `Set ${p.set}, ${p.placar[0]} a ${p.placar[1]}. Ponto ${n + 1} de ${pontos.filter(q => q.vale).length}` : `Fora da conta, aos ${Math.floor(p.ini / 60)}:${String(Math.floor(p.ini % 60)).padStart(2, "0")}`;
  const eu = p.ganhou, mostra = como || p.terminou;
  $("pergunta").textContent = !p.vale ? (p.vale_dito ? "Você disse que não foi ponto" : "Acho que não foi ponto") : p.conferido ? (eu ? "Ponto seu" : `Ponto de ${dele}`) : eu === null ? "Quem fez este ponto?" : eu ? "Parece ponto seu" : `Parece ponto de ${dele}`;
  $("porque").textContent = !p.vale ? "Ele não entra no mapa nem no placar." : p.conferido ? (p.terminou ? `${p.frase}. Conferido por você.` : "Falta dizer como terminou. Se não souber, siga para o próximo.") : eu === null ? "A imagem não deixou dizer quem ganhou." : `${p.frase}. Palpite com certeza ${p.certeza}.`;
  $("duvidas").replaceChildren(...p.motivos.map(m => {
    const li = document.createElement("li"), t = document.createElement("span");
    t.textContent = m.texto;
    li.append(t);
    if (m.sugestao && (!m.sugestao.acao || $("unir"))) { const b = document.createElement("button"); b.type = "button"; b.className = "fraco"; b.textContent = m.sugestao.rotulo; b.onclick = () => aceitar(m.sugestao); li.append(b); }
    return li;
  }));
  $("duvidas").hidden = !p.motivos.length;
  for (const b of botoes) {
    const meu = b.dataset.ganhei === "1";
    b.setAttribute("aria-pressed", p.conferido && p.ganhei === meu);
    b.classList.toggle("palpite", !p.conferido && eu === meu);
    b.lastElementChild.textContent = p.conferido ? (p.ganhei === meu ? "conferido" : "") : eu === meu ? "confirmar palpite" : "";
    b.disabled = !p.vale;
  }
  for (const b of $("fins").children) {
    b.setAttribute("aria-pressed", b.dataset.como === (como || p.como));
    b.classList.toggle("palpite", !como && !p.como && b.dataset.como === mostra);
    b.disabled = !p.vale;
  }
  for (const b of $("sacou").children) {
    b.setAttribute("aria-pressed", p.saque_dito === b.dataset.sacou);
    b.classList.toggle("palpite", !p.saque_dito && p.saquei !== null && b.dataset.sacou === (p.saquei ? "eu" : "ele"));
    b.disabled = !p.vale;
  }
  $("ajuda-saque").textContent = p.saque_dito ? "Dito por você." : p.saquei === null ? "A imagem não mostrou quem sacou." : `Pela imagem, ${p.saquei ? "você" : dele} sacou.`;
  // a mesa mostra a metade de quem perdeu
  const saber = p.vale && eu !== null;
  document.querySelector(".caiu").hidden = !saber;
  if (saber) {
    mesa.dataset.lado = eu ? "ganhei" : "perdi";
    const tela = mesa.querySelector("canvas"), c = tela.getContext("2d");
    c.clearRect(0, 0, tela.width, tela.height);
    pintarBolas(c, tela.width, tela.height, p.caiu ? [{lugar: p.caiu, meu: !eu, conferido: true}] : [], tela.width / 30, "#ffb000");
    for (const b of mesa.querySelectorAll("button")) { b.ariaLabel = `Caiu aqui: ${b.dataset.zona.replace("-", ", ").replace("media", "média")}`; b.tabIndex = !!b.closest(".minha") !== eu ? 0 : -1; }
    $("ajuda-lugar").textContent = (p.lugar_do_outro ? "A sua marca era do outro lado da mesa e saiu da conta; se o ponto voltar a ser de quem era, ela volta. " : "") + (p.caiu ? (p.lugar_meu ? "Lugar marcado por você." : "Medido na imagem.") : "Não deu para ver.") + ` Toque na mesa para ${p.caiu ? "corrigir" : "marcar"}. ${eu ? `É o lado de ${dele}, em cima.` : "É o seu lado, embaixo."}`;
  }
  $("vale").textContent = p.vale ? "Não foi ponto" : "Foi ponto, sim";
  $("abre").textContent = p.abre_set ? "O set não começa aqui" : "Um set novo começa aqui";
  $("abre").hidden = !p.vale || n === 0;
  if ($("unir")) { $("unir").hidden = !p.vale || n === valem.length - 1; $("dividir").hidden = !p.vale; }
  const l = caminho(), i = l.findIndex(q => q.id === id), mostrados = new Set(fila().map(q => q.id));
  $("antes").disabled = i <= 0;
  $("depois").disabled = i === l.length - 1;
  for (const a of document.querySelectorAll("#fita a")) { a.toggleAttribute("aria-current", +a.dataset.id === id); a.classList.toggle("de-fora", !mostrados.has(+a.dataset.id)); }
}

async function salvar(campos, para = pontos.find(q => q.id === atual).salvar) {
  if (ocupado) return false;
  ocupado = true;
  clearTimeout(espera);
  const p = pontos.find(q => q.id === atual), dados = new FormData();
  for (const k in campos) dados.set(k, campos[k]);
  try {
    const r = await fetch(para, {method: "POST", headers: cabecalhos, body: dados}), t = await r.json();
    if (!r.ok) throw new Error(t.erro);
    if (t.ponto) {                                               // só este mudou: o placar e os outros continuam iguais
      const novo = {...p, ...t.ponto}, a = $("fita").querySelector(`[data-id="${p.id}"]`);
      pontos = pontos.map(q => q.id === p.id ? novo : q);
      if (a) a.ariaLabel = `${a.ariaLabel.split(":")[0]}: ${novo.frase}${novo.conferido ? "" : ", sem conferir"}`;
    } else { pontos = t.pontos; $("fita").innerHTML = t.fita; }
    $("desfazer").disabled = t.desfaz === false;
    $("problema").hidden = true;
    const outro = t.foco && t.foco !== atual || !pontos.some(q => q.id === atual);
    if (outro) mostrar((pontos.find(q => q.id === t.foco) || pontos[Math.min(pontos.length - 1, pontos.findIndex(q => q.ini >= p.ini))] || pontos[0]).id);
    else mostrar(atual, false);
    return true;
  } catch (e) {
    $("problema").textContent = e instanceof TypeError || e instanceof SyntaxError || !e.message ? "Não consegui guardar. Confira a conexão e toque de novo." : e.message;
    $("problema").hidden = false;
    return false;
  } finally {
    ocupado = false;
    if (depois) { setTimeout(depois); depois = null; }           // a tecla apertada enquanto guardava
  }
}
function seguir() {
  const i = indice(), depois = p => pontos.indexOf(p) > i, resto = (filtro === "todos" || filtro === "conferidos" ? pontos.filter(falta) : fila()).filter(p => p.id !== atual && (falta(p) || !p.vale && !p.vale_dito));
  const proximo = filtro === "suspeitos" ? resto[0] : resto.find(depois) || resto[0];
  if (proximo) return mostrar(proximo.id);
  const faltam = pontos.filter(falta).length;
  $("acabou-o-que").textContent = !faltam ? "Tudo conferido" : filtro === "suspeitos" ? "Nenhum suspeito por conferir" : "Este filtro acabou";
  $("faltam").hidden = !faltam;
  $("faltam").textContent = `Conferir os ${faltam} pendentes`;
  $("conferencia").hidden = true;
  $("clipe").pause();
  $("acabou").hidden = false;
  $("acabou").scrollIntoView({block: "center"});
}

// uma sugestão só vale quando a pessoa toca nela
async function aceitar(s) {
  if (s.acao === "unir") return salvar({}, pontos.find(q => q.id === s.de).unir);
  if (s.acao === "dividir") return salvar({t: s.t}, pontos.find(q => q.id === atual).dividir);
  if (await salvar(s.campos) && s.campos.vale === 0) espera = setTimeout(seguir, 650);
}
function filtrar(qual) {
  filtro = qual;
  const l = fila();
  const url = new URL(location);
  if (qual === "suspeitos") url.searchParams.set("revisar", "suspeitos"); else url.searchParams.delete("revisar");
  history.replaceState(null, "", url);
  mostrar(l.length && (qual === "suspeitos" || !l.some(p => p.id === atual)) ? l[0].id : atual, l.length > 0);
}
// `sem_foco`: veio do dedo, do mouse ou de um atalho. Quem anda pela tela com o Tab é levado ao próximo passo
async function dizer(meu, sem_foco) {
  const p = pontos.find(q => q.id === atual);
  if (p.conferido && p.ganhei === meu) return salvar({ganhei: "", como: ""});             // tocar de novo desfaz
  const fim = como || (meu === p.palpite ? p.como_visto : "");
  if (!await salvar({ganhei: meu ? 1 : 0, como: fim})) return;
  como = "";
  if (fim && !pontos.find(q => q.id === atual).lugar_do_outro) espera = setTimeout(seguir, 650);      // com a marca do outro lado, fica para a pessoa ver
  else if (!sem_foco) $("fins").querySelector("button").focus({preventScroll: true});          // falta só dizer como terminou
}
for (const b of botoes) b.onclick = e => dizer(b.dataset.ganhei === "1", e.detail > 0);
for (const b of $("fins").children) b.onclick = async () => {
  const p = pontos.find(q => q.id === atual);
  if (!p.conferido) { como = como === b.dataset.como ? "" : b.dataset.como; return mostrar(atual, false); }
  if (await salvar({como: b.dataset.como === p.como ? "" : b.dataset.como}) && !p.como) espera = setTimeout(seguir, 650);
};
for (const b of $("sacou").children) b.onclick = () => salvar({saque_dito: b.dataset.sacou});
montarZonas(mesa, ({meu, lugar}) => { if (meu !== pontos.find(q => q.id === atual).ganhou) salvar({u: lugar.u.toFixed(3), v: lugar.v.toFixed(3)}); });
$("vale").onclick = async () => { const tira = pontos.find(q => q.id === atual).vale; if (await salvar({vale: tira ? 0 : 1}) && tira) espera = setTimeout(seguir, 650); };
$("abre").onclick = () => salvar({abre_set: pontos.find(q => q.id === atual).abre_set ? 0 : 1});
for (const b of $("filtros").children) b.onclick = () => filtrar(b.dataset.filtro);
$("revisar").onclick = () => filtrar("suspeitos");
$("faltam").onclick = () => { $("acabou").hidden = true; filtrar("pendentes"); };
$("desfazer").onclick = () => salvar({}, $("desfazer").dataset.ir);
if ($("unir")) {
  $("unir").onclick = () => salvar({}, pontos.find(q => q.id === atual).unir);
  $("dividir").onclick = () => { const p = pontos.find(q => q.id === atual); $("clipe").pause(); salvar({t: (p.comeco + $("clipe").currentTime).toFixed(2)}, p.dividir); };
}
const andar = passo => { const l = caminho(), p = l[l.findIndex(q => q.id === atual) + passo]; if (p) mostrar(p.id); };
$("antes").onclick = () => andar(-1);
$("depois").onclick = () => andar(1);
$("lento").onclick = () => { const l = $("lento").ariaPressed !== "true"; $("lento").ariaPressed = l; $("clipe").playbackRate = l ? .4 : 1; };
$("clipe").onloadeddata = () => { $("clipe").playbackRate = $("lento").ariaPressed === "true" ? .4 : 1; };
$("fita").onclick = e => { const a = e.target.closest("a"); if (a) { e.preventDefault(); mostrar(+a.dataset.id); document.querySelector(".tela").scrollIntoView({block: "start"}); } };

// pelo teclado: a mão não sai do lugar numa partida de cem pontos
const TECLAS = {
  "1": () => dizer(true, true), "2": () => dizer(false, true),
  Enter: () => { const p = pontos.find(q => q.id === atual); if (p.conferido || !p.vale) seguir(); else if (p.palpite !== null) dizer(p.palpite, true); },
  ArrowLeft: () => $("antes").click(), ArrowRight: () => $("depois").click(),
  " ": () => { const v = $("clipe"); if (v.paused) v.play().catch(() => {}); else v.pause(); },
  l: () => $("lento").click(), x: () => $("vale").click(), z: () => $("desfazer").click(),
  r: () => terminou("rede"), f: () => terminou("fora"), n: () => terminou("nao_alcancou"), w: () => terminou("winner"),
};
const terminou = fim => $("fins").querySelector(`[data-como=${fim}]`).click();
// clicou com o mouse e foi para o teclado: sem isto o Enter apertaria de novo o último botão, e desfaria a resposta
$("conferencia").addEventListener("click", e => { if (e.detail > 0) document.activeElement.blur(); });
addEventListener("keydown", e => {
  const acao = TECLAS[e.key.length === 1 ? e.key.toLowerCase() : e.key], onde = e.target.closest("button,a,video,input,select,textarea,summary");
  if (!acao || e.ctrlKey || e.metaKey || e.altKey || e.repeat && !e.key.startsWith("Arrow") || $("conferencia").hidden) return;
  if (onde && (["Enter", " "].includes(e.key) || onde.matches("video,input,select,textarea"))) return;      // ali a tecla já tem o próprio serviço
  if (["1", "2"].includes(e.key) && !pontos.find(q => q.id === atual).vale) return;
  e.preventDefault();
  if (ocupado) depois = acao; else acao();
});

const url = new URLSearchParams(location.search), pedido = +url.get("ponto");
if (url.get("revisar") === "suspeitos" && pontos.some(FILTROS.suspeitos)) filtro = "suspeitos";
mostrar((pontos.find(p => p.id === pedido) || filtro === "suspeitos" && fila()[0] || pontos.find(falta) || pontos[0]).id);
