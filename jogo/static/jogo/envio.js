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
function mandar(endereco, corpo, aoAndar) {
  return new Promise(pronto => {
    const x = atual = new XMLHttpRequest();
    x.open("POST", endereco);
    x.timeout = 180000;
    x.setRequestHeader("X-CSRFToken", cabecalhos["X-CSRFToken"]);
    x.setRequestHeader("Content-Type", "application/octet-stream");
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
  const dados = new FormData();
  dados.set("nome", arquivo.name);
  dados.set("tamanho", arquivo.size);
  let r;
  try { r = await fetch(caixa.dataset.criar, {method: "POST", headers: cabecalhos, body: dados}); }
  catch { return falhar("Sem conexão com o sistema. Confira a internet e tente de novo."); }
  if (r.redirected) return falhar("Você saiu da sua conta. Recarregue a página, entre e escolha o arquivo de novo.");
  const video = await r.json().catch(() => ({}));
  if (!r.ok || !video.id) return falhar(video.erro || "Não consegui começar o envio. Recarregue a página e tente de novo.");
  let feito = video.recebido, falhas = 0;
  const comeco = Date.now(), jaTinha = feito;
  while (enviando && feito < arquivo.size) {
    const de = feito;
    const resposta = await mandar(`/videos/${video.id}/parte/?de=${de}`, arquivo.slice(de, de + pedaco), subiu => {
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
