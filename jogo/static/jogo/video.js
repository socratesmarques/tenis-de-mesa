// Andamento da análise. A bola é seguida aqui, na placa de vídeo de quem está usando.
const $ = id => document.getElementById(id), caixa = $("andamento"), acao = $("dados").dataset.acao;
const cabecalhos = {"X-CSRFToken": document.querySelector("meta[name=csrf]").content};

async function pedir(campos) {
  const dados = new FormData();
  for (const k in campos) dados.set(k, campos[k]);
  try {
    const r = await fetch(acao, {method: "POST", headers: cabecalhos, body: dados});
    if (r.ok) return true;
    $("problema").textContent = (await r.json().catch(() => ({}))).erro || "Não consegui fazer isso. Recarregue a página.";
  } catch { $("problema").textContent = "Sem conexão com o sistema. Tente de novo."; }
  $("problema").hidden = false;
  return false;
}
for (const f of document.querySelectorAll("form[data-acao]")) f.onsubmit = async e => {
  e.preventDefault();
  if (await pedir({...Object.fromEntries(new FormData(f)), qual: f.dataset.acao})) location.href = location.pathname;
};

// mandar o vídeo ou a imagem pelo próprio celular; onde não dá, fica só o botão de baixar
for (const b of document.querySelectorAll("[data-compartilhar]")) {
  const tipo = b.dataset.nome.endsWith("png") ? "image/png" : "video/mp4", texto = b.textContent;
  b.hidden = !(navigator.canShare && navigator.canShare({files: [new File([""], b.dataset.nome, {type: tipo})]}));
  let arquivo = null;
  b.onclick = async () => {
    try {
      if (!arquivo) {
        b.disabled = true;
        b.textContent = "Preparando";
        arquivo = new File([await (await fetch(b.dataset.compartilhar)).blob()], b.dataset.nome, {type: tipo});
        b.disabled = false;
        b.textContent = texto;
      }
      await navigator.share({files: [arquivo]});
    } catch (e) {
      b.disabled = false;
      b.textContent = e.name === "NotAllowedError" ? "Pronto. Toque para mandar" : texto;     // demorou a baixar: o navegador pede outro toque
    }
  };
}

// marcar um ponto que a análise não achou
const inteiro = $("inteiro"), marca = {};
if (inteiro) {
  const hora = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`, guardar = $("guardar-ponto");
  const marcar = (qual, botao, texto) => { marca[qual] = inteiro.currentTime; botao.textContent = `${texto} em ${hora(inteiro.currentTime)}`; guardar.disabled = !(marca.fim > marca.ini); };
  $("marca-ini").onclick = () => marcar("ini", $("marca-ini"), "Começa");
  $("marca-fim").onclick = () => { inteiro.pause(); marcar("fim", $("marca-fim"), "Acaba"); };
  guardar.onclick = async () => {
    guardar.disabled = true;
    guardar.textContent = "Recortando o ponto";
    const dados = new FormData();
    dados.set("ini", marca.ini);
    dados.set("fim", marca.fim);
    try {
      const r = await fetch(guardar.dataset.novo, {method: "POST", headers: cabecalhos, body: dados}), t = await r.json();
      if (r.ok) return void (location.href = t.ir);
      $("problema").textContent = t.erro;
    } catch { $("problema").textContent = "Não consegui guardar. Confira a conexão e tente de novo."; }
    $("problema").hidden = false;
    guardar.disabled = false;
    guardar.textContent = "Guardar este ponto";
  };
}

if (caixa) {
  const id = caixa.dataset.id;
  // como o fundo da página inicial, começa em movimento e tem um botão para parar, que o navegador lembra.
  // Para quem pediu menos movimento ao aparelho, o botão vem com o nome escrito
  let animado = localStorage.animacao !== "nao";
  caixa.classList.toggle("pediu-calma", matchMedia("(prefers-reduced-motion: reduce)").matches);
  const palco = abrirPalco($("palco"), !animado);
  function mostrarSeAnima() {
    caixa.classList.toggle("animado", animado);
    caixa.classList.toggle("calmo", !animado);
    $("animar").querySelector("span").textContent = animado ? "Parar a animação" : "Ligar a animação";
  }
  $("animar").onclick = () => { animado = !animado; if (animado) delete localStorage.animacao; else localStorage.animacao = "nao"; palco.animar(animado); mostrarSeAnima(); };
  mostrarSeAnima();
  let bola = null, trava = null, situacao = null, ritmo = {}, longe = 0, paradas = 0, vista = null;

  // a tela apagada para a placa de vídeo do celular
  async function acordado() { try { if (bola && !bola.fim && !document.hidden) trava = await navigator.wakeLock.request("screen"); } catch {} }
  document.addEventListener("visibilitychange", acordado);

  function seguirBola(horas) {
    if (bola) return;
    const obra = new Worker(caixa.dataset.obra, {type: "module"});
    bola = {obra, progresso: null};
    acordado();
    const acabar = falhou => {
      clearTimeout(vigia);
      obra.terminate();
      bola.fim = true;
      if (trava) trava.release().catch(() => {});
      if (!falhou) return;
      // caiu a rede ou a placa engasgou: o que já foi seguido está guardado, então continua dali. Só desiste se não sair do lugar
      const ate = bola.progresso ? bola.progresso[0] : 0;
      paradas = ate > longe ? 0 : paradas + 1;
      longe = Math.max(longe, ate);
      if (paradas < 2) return setTimeout(() => { bola = null; }, 5000);
      if (horas <= 1) return pedir({qual: "bola_aqui"});       // vídeo curto: o servidor assume sozinho
      $("sem-placa").hidden = false;
      $("sem-placa").querySelector("p").textContent = `Este aparelho não conseguiu seguir a bola. Abra esta página num computador com placa de vídeo, no Chrome ou no Edge, ou deixe o servidor fazer: cerca de ${horas} horas.`;
    };
    let vigia;                                                 // placa travada não avisa: sem notícia por 90 s, desiste
    const esperar = () => { clearTimeout(vigia); vigia = setTimeout(() => acabar(true), 90000); };
    esperar();
    obra.onerror = () => acabar(true);
    obra.onmessage = e => {
      esperar();
      if (e.data.tipo === "vista") palco.vista(e.data.imagem, e.data.quadro, e.data.lugares);
      else if (e.data.tipo === "progresso") bola.progresso = [e.data.feito, e.data.total];
      else { if (e.data.tipo === "erro") console.warn(e.data.texto); acabar(e.data.tipo === "erro"); }
    };
    obra.postMessage(id);
  }
  addEventListener("beforeunload", e => { if (bola && !bola.fim) e.preventDefault(); });
  $("servidor").onclick = async () => { if (await pedir({qual: "bola_aqui"})) $("sem-placa").hidden = true; };

  function andar(feito, total) {
    escrever("quanto", total ? Math.floor(100 * feito / total) + "%" : "");
    if (total) { atravessar(feito / total); $("barra").max = total; $("barra").value = feito; return; }
    document.querySelector(".travessia").classList.add("sem");
    $("barra").removeAttribute("value");
  }
  function restante(etapa, feito, total) {
    if (!total) return "Pode levar alguns minutos.";
    const agora = Date.now();
    if (ritmo.etapa !== etapa || feito < ritmo.feito) ritmo = {etapa, feito, quando: agora};
    // o começo de uma etapa é sempre mais lento do que o resto: só arrisca depois de ver um pedaço de verdade
    if (agora - ritmo.quando < 5000 || feito - ritmo.feito < total * .03 && agora - ritmo.quando < 60000 || feito === ritmo.feito) return "Calculando o tempo.";
    const s = (agora - ritmo.quando) / (feito - ritmo.feito) * (total - feito) / 1000;
    return `Faltam cerca de ${s < 90 ? Math.ceil(s) + " s" : s < 5400 ? Math.ceil(s / 60) + " min" : (s / 3600).toFixed(1).replace(".", ",") + " h"} nesta etapa.`;
  }
  // em que passo está: o que já foi, o de agora e o que falta
  const PASSOS = ["Preparando o vídeo", "Analisando o jogo", "Seguindo a bola neste aparelho", "Separando os pontos", "Montando o vídeo", "Recortando os pontos"].filter(p => p !== "Montando o vídeo" || caixa.dataset.monta);
  function marcarPassos(etapa) {
    const agora = PASSOS.indexOf(etapa);
    $("passos").hidden = agora < 0 && $("passos").hidden;
    if (agora >= 0) {                                          // a bola pula para o passo de agora
      const li = $("passos").children[agora];
      $("passos").style.setProperty("--x", li.offsetLeft + "px");
      $("passos").style.setProperty("--y", li.offsetTop + "px");
      requestAnimationFrame(() => $("passos").classList.add("anda"));
    }
    if (agora >= 0) [...$("passos").children].forEach((li, i) => { li.className = i < agora ? "feito" : i === agora ? "agora" : ""; li.toggleAttribute("aria-current", i === agora); });
  }
  const escrever = (onde, texto) => { if ($(onde).textContent !== texto) $(onde).textContent = texto; };

  async function acompanhar() {
    let t;
    try {
      const r = await fetch(caixa.dataset.estado);
      if (r.redirected || r.status === 404) { if (bola) bola.fim = true; return location.reload(); }     // saiu da conta ou apagou o vídeo
      t = await r.json();
    } catch { escrever("detalhe", "Sem conexão com o sistema. Tentando de novo."); return setTimeout(acompanhar, 4000); }
    if (situacao === null) situacao = t.situacao;
    if (["pronto", "erro", "cancelado", "mesa"].includes(t.situacao)) {
      if (bola) { bola.obra.terminate(); bola.fim = true; }
      if (t.situacao === "pronto") await palco.fechar();
      return location.reload();
    }
    if (t.pede_bola) seguirBola(t.horas_da_bola);
    const aqui = bola && !bola.fim;
    if (!aqui && t.agora && t.agora !== vista) palco.foto(`${caixa.dataset.agora}?v=${vista = t.agora}`);
    $("pode-sair").hidden = aqui || !$("sem-placa").hidden;
    if (t.situacao === "fila" || (t.situacao === "olhar" && t.na_frente)) {
      escrever("etapa", "Na fila");
      escrever("detalhe", t.na_frente ? `${t.na_frente} ${t.na_frente > 1 ? "vídeos" : "vídeo"} na frente.` : "Já vai começar.");
      andar();
    } else if (t.situacao === "olhar") {
      escrever("etapa", "Procurando a mesa");
      escrever("detalhe", "Leva menos de um minuto. Depois você confere.");
      andar();
    } else {
      const [feito, total] = aqui ? bola.progresso || [0, 0] : [t.feito, t.total], etapa = aqui ? "Seguindo a bola neste aparelho" : t.etapa || "Preparando a bola";
      escrever("etapa", etapa);
      marcarPassos(etapa);
      escrever("detalhe", restante(etapa, feito, total) + (aqui ? " Deixe esta página aberta. Se ela fechar, abra de novo para continuar de onde parou." : ""));
      andar(feito, total);
    }
    setTimeout(acompanhar, 1500);
  }
  acompanhar();
  $("cancelar").onclick = async () => {
    if (bola && !bola.fim) { bola.obra.terminate(); bola.fim = true; }
    if (await pedir({qual: "cancelar"})) $("cancelar").disabled = true;
  };
}
