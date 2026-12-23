// Conferir ponto por ponto. Tocar em quem ganhou guarda e já passa para o próximo.
const $ = id => document.getElementById(id), ler = id => JSON.parse($(id).textContent);
const COMO = {rede: "Rede", fora: "Fora", nao_alcancou: "Não alcançou", winner: "Winner"}, dele = ler("adversario");
const cabecalhos = {"X-CSRFToken": document.querySelector("meta[name=csrf]").content};
let pontos = ler("pontos"), atual = null, como = "", ocupado = false, espera = null;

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
  // a mesa mostra a metade de quem perdeu
  const saber = p.vale && eu !== null;
  document.querySelector(".caiu").hidden = !saber;
  if (saber) {
    mesa.dataset.lado = eu ? "ganhei" : "perdi";
    const tela = mesa.querySelector("canvas"), c = tela.getContext("2d");
    c.clearRect(0, 0, tela.width, tela.height);
    pintarBolas(c, tela.width, tela.height, p.caiu ? [{lugar: p.caiu, meu: !eu, conferido: true}] : [], tela.width / 30, "#ffb000");
    for (const b of mesa.querySelectorAll("button")) { b.ariaLabel = `Caiu aqui: ${b.dataset.zona.replace("-", ", ").replace("media", "média")}`; b.tabIndex = !!b.closest(".minha") !== eu ? 0 : -1; }
    $("ajuda-lugar").textContent = (p.caiu ? (p.lugar_meu ? "Lugar marcado por você." : "Medido na imagem.") : "Não deu para ver.") + ` Toque na mesa para ${p.caiu ? "corrigir" : "marcar"}. ${eu ? `É o lado de ${dele}, em cima.` : "É o seu lado, embaixo."}`;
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
    pontos = t.pontos;
    $("fita").innerHTML = t.fita;
    $("problema").hidden = true;
    mostrar(atual, false);
    return true;
  } catch (e) {
    $("problema").textContent = e instanceof TypeError || e instanceof SyntaxError || !e.message ? "Não consegui guardar. Confira a conexão e toque de novo." : e.message;
    $("problema").hidden = false;
    return false;
  } finally { ocupado = false; }
}
function seguir() {
  const i = indice(), resto = [...pontos.slice(i + 1), ...pontos.slice(0, i)].find(falta);
  if (resto) return mostrar(resto.id);
  $("conferencia").hidden = true;
  $("clipe").pause();
  $("acabou").hidden = false;
  $("acabou").scrollIntoView({block: "center"});
}

for (const b of botoes) b.onclick = async () => {
  const p = pontos.find(q => q.id === atual), meu = b.dataset.ganhei === "1";
  if (p.conferido && p.ganhei === meu) return salvar({ganhei: "", como: ""});             // tocar de novo desfaz
  const fim = como || (meu === p.palpite ? p.como_visto : "");
  if (!await salvar({ganhei: b.dataset.ganhei, como: fim})) return;
  como = "";
  if (fim) espera = setTimeout(seguir, 650);
  else $("fins").querySelector("button").focus({preventScroll: true});                      // falta só dizer como terminou
};
for (const b of $("fins").children) b.onclick = async () => {
  const p = pontos.find(q => q.id === atual);
  if (!p.conferido) { como = como === b.dataset.como ? "" : b.dataset.como; return mostrar(atual, false); }
  if (await salvar({como: b.dataset.como === p.como ? "" : b.dataset.como}) && !p.como) espera = setTimeout(seguir, 650);
};
montarZonas(mesa, ({meu, lugar}) => { if (meu !== pontos.find(q => q.id === atual).ganhou) salvar({u: lugar.u.toFixed(3), v: lugar.v.toFixed(3)}); });
$("vale").onclick = async () => { const tira = pontos.find(q => q.id === atual).vale; if (await salvar({vale: tira ? 0 : 1}) && tira) espera = setTimeout(seguir, 650); };
$("abre").onclick = () => salvar({abre_set: pontos.find(q => q.id === atual).abre_set ? 0 : 1});
$("antes").onclick = () => mostrar(pontos[indice() - 1].id);
$("depois").onclick = () => mostrar(pontos[indice() + 1].id);
$("lento").onclick = () => { const l = $("lento").ariaPressed !== "true"; $("lento").ariaPressed = l; $("clipe").playbackRate = l ? .4 : 1; };
$("clipe").onloadeddata = () => { $("clipe").playbackRate = $("lento").ariaPressed === "true" ? .4 : 1; };
$("fita").onclick = e => { const a = e.target.closest("a"); if (a) { e.preventDefault(); mostrar(+a.dataset.id); $("conferencia").scrollIntoView({block: "start"}); } };
const pedido = +new URLSearchParams(location.search).get("ponto");
mostrar((pontos.find(p => p.id === pedido) || pontos.find(falta) || pontos[0]).id);
