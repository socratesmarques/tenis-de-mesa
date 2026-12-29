// Envia o vídeo em pedaços. Se a internet cair, espera e continua do ponto em que o servidor parou.
const $ = id => document.getElementById(id);
const caixa = $("soltar"), pedaco = +caixa.dataset.pedaco, limite = +caixa.dataset.limite;
const cabecalhos = {"X-CSRFToken": document.querySelector("meta[name=csrf]").content};
let enviando = false, atual = null, trava = null;

const espera = ms => new Promise(r => setTimeout(r, ms));
function falhar(texto) {
  enviando = false;
  if (trava) trava.release().catch(() => {});
  $("etapa").textContent = "O envio parou";
  $("detalhe").textContent = texto;
  $("parar").textContent = "Voltar";
}
function andar(feito, total) {
  atravessar(feito / total);
  $("barra").value = 100 * feito / total;
}

// XMLHttpRequest porque o fetch não conta quanto já subiu
function mandar(endereco, chave, corpo, aoAndar) {
  return new Promise(pronto => {
    const x = atual = new XMLHttpRequest();
    x.open("POST", endereco);
    x.timeout = 180000;
    x.setRequestHeader("X-CSRFToken", cabecalhos["X-CSRFToken"]);
    x.setRequestHeader("Content-Type", "application/octet-stream");
    x.setRequestHeader("X-Envio", chave);                      // se outra janela assumir este envio, a chave muda e esta para
    x.upload.onprogress = e => aoAndar(e.loaded);
    x.onload = () => { let r = {}; try { r = JSON.parse(x.responseText); } catch {} pronto({status: x.status, fora: x.responseURL.includes("/conta/"), ...r}); };
    x.onerror = x.ontimeout = x.onabort = () => pronto({status: 0});
    x.send(corpo);
  });
}

const tamanho = b => b > 1 << 30 ? (b / 2 ** 30).toFixed(1).replace(".", ",") + " GB" : Math.ceil(b / 2 ** 20) + " MB";
function falta(comeco, jaTinha, feito, total) {
  const s = (Date.now() - comeco) / 1000;
  if (s < 4 || feito <= jaTinha) return "";
  const resta = s / (feito - jaTinha) * (total - feito);
  return ` Faltam cerca de ${resta < 90 ? Math.ceil(resta) + " s" : Math.ceil(resta / 60) + " min"}.`;
}

async function reservar(arquivo, provas) {
  const dados = new FormData();
  dados.set("nome", arquivo.name);
  dados.set("tamanho", arquivo.size);
  if (provas) dados.set("provas", JSON.stringify(provas));
  return fetch(caixa.dataset.criar, {method: "POST", headers: cabecalhos, body: dados});
}
// Já há um envio parado com este nome e tamanho. O começo do arquivo escolhido é o mesmo que está lá? Lê um bloco por vez.
async function provar(arquivo, {incompletos, bloco}) {
  const inteiros = [], provas = [], maior = Math.max(...incompletos.map(i => i.recebido));
  const doTrecho = async (de, ate) => {
    andar(ate, maior);
    return resumir(new Uint8Array(await arquivo.slice(de, ate).arrayBuffer()));
  };
  for (const {id, recebido} of incompletos) {
    const blocos = [];
    for (let de = 0, k = 0; de < recebido; de += bloco, k++) {
      if (!enviando) return null;
      blocos.push(de + bloco <= recebido ? inteiros[k] ||= await doTrecho(de, de + bloco) : await doTrecho(de, recebido));
    }
    provas.push({id, ate: recebido, prova: await resumir(new TextEncoder().encode(blocos.join("")))});
  }
  return provas;
}

async function enviar(arquivo) {
  if (!arquivo || enviando) return;
  caixa.hidden = true;
  $("andamento").hidden = false;
  $("andamento").scrollIntoView({block: "center"});
  if (arquivo.size > limite) return falhar(`Esse vídeo tem ${tamanho(arquivo.size)}. O máximo é ${tamanho(limite)}.`);
  enviando = true;
  $("etapa").textContent = "Enviando";
  $("detalhe").textContent = "Deixe esta página aberta até o fim do envio.";
  try { trava = await navigator.wakeLock.request("screen"); } catch {}
  let r, video, provas = null;
  for (let vez = 0; vez < 4; vez++) {                          // se o envio andar enquanto o arquivo é conferido, confere de novo
    try { r = await reservar(arquivo, provas); }
    catch { return falhar("Sem conexão com o sistema. Confira a internet e tente de novo."); }
    if (r.redirected) return falhar("Você saiu da sua conta. Recarregue a página, entre e escolha o arquivo de novo.");
    video = await r.json().catch(() => ({}));
    if (!r.ok || !video.incompletos) break;
    $("etapa").textContent = "Conferindo o arquivo";
    $("detalhe").textContent = "Já há um envio parado com este nome. Vejo se é o mesmo vídeo para continuar dali.";
    try { provas = await provar(arquivo, video); }
    catch { return falhar("Não consegui ler o arquivo. Confira se ele ainda está no aparelho e escolha de novo."); }
    if (!provas) return;
    video.erro = "Este vídeo está sendo enviado em outra janela. Continue por lá.";
  }
  if (!enviando) return;
  $("etapa").textContent = "Enviando";
  if (!r.ok || !video.id) return falhar(video.erro || "Não consegui começar o envio. Recarregue a página e tente de novo.");
  let feito = video.recebido, falhas = 0;
  const comeco = Date.now(), jaTinha = feito;
  while (enviando && feito < arquivo.size) {
    const de = feito;
    const resposta = await mandar(`/videos/${video.id}/parte/?de=${de}`, video.chave, arquivo.slice(de, de + pedaco), subiu => {
      andar(Math.min(de + subiu, arquivo.size), arquivo.size);
      $("detalhe").textContent = `${tamanho(de + subiu)} de ${tamanho(arquivo.size)}.${falta(comeco, jaTinha, de + subiu, arquivo.size)} Deixe esta página aberta.`;
    });
    if (!enviando) return;
    if (resposta.recebido !== undefined && (resposta.status === 200 || resposta.recebido !== de)) {
      feito = resposta.recebido;
      falhas = 0;
      $("etapa").textContent = "Enviando";
    } else if ((resposta.status === 0 || resposta.status >= 500) && ++falhas <= 60) {
      const s = Math.min(2 ** falhas, 30);
      $("etapa").textContent = "Sem conexão";
      $("detalhe").textContent = `O que já subiu está guardado. Tento de novo em ${s} s.`;
      await Promise.race([espera(s * 1000), new Promise(r => addEventListener("online", r, {once: true}))]);
    } else if (resposta.fora) return falhar("Você saiu da sua conta. Recarregue a página, entre e escolha o mesmo arquivo: o envio continua de onde parou.");
    else return falhar(resposta.erro || "Escolha o mesmo arquivo de novo para continuar de onde parou.");
  }
  if (enviando) { enviando = false; location.href = `/videos/${video.id}/`; }
}

$("arquivo").onchange = e => enviar(e.target.files[0]);
for (const ev of ["dragover", "dragleave", "drop"]) caixa.addEventListener(ev, e => {
  e.preventDefault();
  caixa.classList.toggle("sobre", ev === "dragover");
  if (ev === "drop") enviar(e.dataTransfer.files[0]);
});
$("parar").onclick = () => { enviando = false; if (atual) atual.abort(); location.reload(); };
addEventListener("beforeunload", e => { if (enviando) e.preventDefault(); });
