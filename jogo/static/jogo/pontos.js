// Conferir ponto por ponto. Tocar em quem ganhou guarda e já passa para o próximo. Dá para fazer tudo pelo teclado (no fim do arquivo).
const $ = id => document.getElementById(id), ler = id => JSON.parse($(id).textContent);
const COMO = {rede: "Rede", fora: "Fora", nao_alcancou: "Não alcançou", winner: "Winner"}, dele = ler("adversario");
const cabecalhos = {"X-CSRFToken": document.querySelector("meta[name=csrf]").content};
let pontos = ler("pontos"), atual = null, como = "", ocupado = false, espera = null, depois = null;

const falta = p => p.vale && !p.conferido, indice = () => pontos.findIndex(p => p.id === atual);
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
    history.replaceState(null, "", `?ponto=${id}`);
  }
  const valem = pontos.filter(q => q.vale);
  $("quantos-conferidos").textContent = `${valem.filter(q => q.conferido).length} de ${valem.length} conferidos`;
  $("conferencia").hidden = false;
  $("acabou").hidden = true;
  $("onde").textContent = p.vale ? `Set ${p.set}, ${p.placar[0]} a ${p.placar[1]}. Ponto ${n + 1} de ${pontos.filter(q => q.vale).length}` : "Fora da conta";
  const eu = p.ganhou, mostra = como || p.terminou;
  $("pergunta").textContent = !p.vale ? "Você disse que não foi ponto" : p.conferido ? (eu ? "Ponto seu" : `Ponto de ${dele}`) : eu === null ? "Quem fez este ponto?" : eu ? "Parece ponto seu" : `Parece ponto de ${dele}`;
  $("porque").textContent = !p.vale ? "Ele não entra no mapa nem no placar." : p.conferido ? (p.terminou ? `${p.frase}. Conferido por você.` : "Falta dizer como terminou. Se não souber, siga para o próximo.") : eu === null ? "A imagem não deixou dizer quem ganhou." : `${p.frase}. Palpite com certeza ${p.certeza}.`;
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
  $("antes").disabled = indice() === 0;
  $("depois").disabled = indice() === pontos.length - 1;
  for (const a of document.querySelectorAll("#fita a")) a.toggleAttribute("aria-current", +a.dataset.id === id);
}

async function salvar(campos) {
  if (ocupado) return false;
  ocupado = true;
  const p = pontos.find(q => q.id === atual), dados = new FormData();
  for (const k in campos) dados.set(k, campos[k]);
  try {
    const r = await fetch(p.salvar, {method: "POST", headers: cabecalhos, body: dados}), t = await r.json();
    if (!r.ok) throw new Error(t.erro);
    if (t.ponto) {                                               // só este mudou: o placar e os outros continuam iguais
      const novo = {...p, ...t.ponto}, a = $("fita").querySelector(`[data-id="${p.id}"]`);
      pontos = pontos.map(q => q.id === p.id ? novo : q);
      if (a) a.ariaLabel = `${a.ariaLabel.split(":")[0]}: ${novo.frase}${novo.conferido ? "" : ", sem conferir"}`;
    } else { pontos = t.pontos; $("fita").innerHTML = t.fita; }
    $("problema").hidden = true;
    mostrar(atual, false);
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
  const i = indice(), resto = [...pontos.slice(i + 1), ...pontos.slice(0, i)].find(falta);
  if (resto) return mostrar(resto.id);
  $("conferencia").hidden = true;
  $("clipe").pause();
  $("acabou").hidden = false;
  $("acabou").scrollIntoView({block: "center"});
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
$("antes").onclick = () => mostrar(pontos[indice() - 1].id);
$("depois").onclick = () => mostrar(pontos[indice() + 1].id);
$("lento").onclick = () => { const l = $("lento").ariaPressed !== "true"; $("lento").ariaPressed = l; $("clipe").playbackRate = l ? .4 : 1; };
$("clipe").onloadeddata = () => { $("clipe").playbackRate = $("lento").ariaPressed === "true" ? .4 : 1; };
$("fita").onclick = e => { const a = e.target.closest("a"); if (a) { e.preventDefault(); mostrar(+a.dataset.id); document.querySelector(".tela").scrollIntoView({block: "start"}); } };

// pelo teclado: a mão não sai do lugar numa partida de cem pontos
const TECLAS = {
  "1": () => dizer(true, true), "2": () => dizer(false, true),
  Enter: () => { const p = pontos.find(q => q.id === atual); if (p.conferido || !p.vale) seguir(); else if (p.palpite !== null) dizer(p.palpite, true); },
  ArrowLeft: () => $("antes").click(), ArrowRight: () => $("depois").click(),
  " ": () => { const v = $("clipe"); if (v.paused) v.play().catch(() => {}); else v.pause(); },
  l: () => $("lento").click(), x: () => $("vale").click(),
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

const pedido = +new URLSearchParams(location.search).get("ponto");
mostrar((pontos.find(p => p.id === pedido) || pontos.find(falta) || pontos[0]).id);
