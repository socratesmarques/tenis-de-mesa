// Conferir a mesa (arrastar os 4 cantos, ver a rede) e dizer quem sou eu.
const $ = id => document.getElementById(id);
const olhar = JSON.parse($("olhar").textContent), adversario = JSON.parse($("adversario").textContent);
const L = olhar.largura, A = olhar.altura, SVG = "http://www.w3.org/2000/svg";
let cantos = olhar.cantos || [[L * .3, A * .7], [L * .3, A * .5], [L * .7, A * .5], [L * .7, A * .7]];

// quadrado de lado 1 -> a mesa na imagem, com perspectiva
function projetar([[x0, y0], [x1, y1], [x2, y2], [x3, y3]]) {
  const a1 = x1 - x2, a2 = x3 - x2, b1 = y1 - y2, b2 = y3 - y2, sx = x0 - x1 + x2 - x3, sy = y0 - y1 + y2 - y3;
  const d = a1 * b2 - a2 * b1, g = (sx * b2 - a2 * sy) / d, h = (a1 * sy - sx * b1) / d;
  return (u, v) => {
    const w = g * u + h * v + 1;
    return [((x1 - x0 + g * x1) * u + (x3 - x0 + h * x3) * v + x0) / w, ((y1 - y0 + g * y1) * u + (y3 - y0 + h * y3) * v + y0) / w];
  };
}
const el = (tag, props) => { const e = document.createElementNS(SVG, tag); for (const k in props) e.setAttribute(k, props[k]); return e; };
const meio = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const pontas = () => [meio(cantos[0], cantos[1]), meio(cantos[2], cantos[3])];       // o meio de cada lado de 1,525 m

const desenho = $("desenho"), borda = el("polygon", {class: "borda-mesa"}), linha = el("line", {class: "meio"}), rede = el("line", {class: "rede-mesa"});
desenho.append(borda, linha, rede);
const ligar = (e, a, b) => { e.setAttribute("x1", a[0]); e.setAttribute("y1", a[1]); e.setAttribute("x2", b[0]); e.setAttribute("y2", b[1]); };
const alcas = cantos.map((_, i) => {
  const g = el("g", {class: "alca", tabindex: 0, role: "button", "aria-label": `Canto ${i + 1} da mesa. Use as setas para mover.`});
  g.append(el("circle", {class: "toque"}), el("circle", {class: "miolo"}));
  desenho.append(g);
  g.onpointerdown = e => { g.setPointerCapture(e.pointerId); g.focus({preventScroll: true}); ampliar(i); };
  g.onpointermove = e => {
    if (!g.hasPointerCapture(e.pointerId)) return;
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(desenho.getScreenCTM().inverse());
    mover(i, p.x, p.y);
    ampliar(i);
  };
  g.onpointerup = g.onpointercancel = () => { $("lupa").hidden = true; enquadrar(); };
  g.onkeydown = e => {
    const passo = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[e.key];
    if (!passo) return;
    e.preventDefault();
    mover(i, cantos[i][0] + passo[0] * (e.shiftKey ? 10 : 1), cantos[i][1] + passo[1] * (e.shiftKey ? 10 : 1));
  };
  return g;
});
function mover(i, x, y) { cantos[i] = [Math.max(-L * .15, Math.min(L * 1.15, x)), Math.max(-A * .15, Math.min(A * 1.15, y))]; desenhar(); }

// abre perto da mesa: na imagem toda, em tela de celular, os cantos ficam grudados
let perto = !!olhar.cantos, janela = [0, 0, L, A];
function enquadrar() {
  const xs = cantos.map(c => c[0]), ys = cantos.map(c => c[1]), x = Math.min(...xs), y = Math.min(...ys), l = Math.max(...xs) - x, a = Math.max(...ys) - y;
  const w = Math.min(Math.max(l * 1.4, a * 2.6), L * 1.3), h = w * 10 / 16;
  janela = perto ? [x + l / 2 - w / 2, y + a / 2 - h / 2, w, h] : [0, 0, L, A];
  desenho.setAttribute("viewBox", janela.join(" "));
  $("aproximar").textContent = perto ? "Ver a imagem toda" : "Aproximar da mesa";
  desenhar();
}
$("aproximar").onclick = () => { perto = !perto; enquadrar(); };

// o dedo cobre o canto: a lupa mostra o que está embaixo
const imagem = desenho.querySelector("image"), limpa = new Image();
let foto = limpa;
limpa.src = imagem.getAttribute("href");
function ampliar(i) {
  const c = $("lupa"), g = c.getContext("2d"), [x, y] = cantos[i], lado = janela[2] / 9;
  c.hidden = false;
  c.classList.toggle("direita", x < janela[0] + janela[2] / 2);
  g.fillStyle = "#000"; g.fillRect(0, 0, 132, 132);
  const e = foto.naturalWidth / L;                             // os momentos vêm menores que a foto principal
  g.drawImage(foto, (x - lado / 2) * e, (y - lado / 2) * e, lado * e, lado * e, 0, 0, 132, 132);
  g.fillStyle = "#ffb000"; g.fillRect(65, 46, 2, 40); g.fillRect(46, 65, 40, 2);
}

// passar pelos momentos do vídeo, com as linhas da mesa por cima
const momentos = olhar.momentos || [], hora = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
if ($("momentos")) {
  const barra = $("momento"), tocar = $("tocar"), fotos = [];
  let querendo = 0, relogio = null;
  const buscar = n => fotos[n] ||= fetch(momentos[n].url).then(r => r.ok ? r.blob() : Promise.reject()).then(async b => {
    const f = new Image();
    f.src = URL.createObjectURL(b);
    await f.decode();
    return f;
  }).catch(() => { fotos[n] = null; });
  async function ir(n) {
    querendo = +(barra.value = n);
    barra.style.setProperty("--ate", 100 * n / (momentos.length - 1) + "%");
    $("hora").textContent = hora(momentos[n].t);
    barra.setAttribute("aria-valuetext", hora(momentos[n].t));
    const f = await buscar(n);
    if (!f || querendo !== +n) return;                         // já pediu outro
    foto = f;
    imagem.setAttribute("href", f.src);
  }
  function parar() {
    clearTimeout(relogio);
    relogio = null;
    tocar.classList.remove("tocando");
    tocar.setAttribute("aria-label", "Passar o vídeo");
  }
  async function passar(n) {
    await ir(n);
    if (!relogio) return;
    relogio = n + 1 < momentos.length ? setTimeout(() => passar(n + 1), 320) : setTimeout(parar, 320);
  }
  tocar.onclick = () => {
    if (relogio) return parar();
    relogio = -1;
    tocar.classList.add("tocando");
    tocar.setAttribute("aria-label", "Parar");
    passar(querendo + 1 < momentos.length ? querendo : 0);
  };
  barra.oninput = () => { parar(); ir(barra.value); };
  $("hora").textContent = hora(momentos[0].t);
  // busca os outros aos poucos, para a barra responder na hora
  addEventListener("load", async () => { for (let n = 0; n < momentos.length; n++) await buscar(n); });
}

function nomesDosLados() {
  const [a, b] = pontas();
  return Math.abs(a[1] - b[1]) >= Math.abs(a[0] - b[0]) ? (a[1] > b[1] ? ["Perto da câmera", "No fundo"] : ["No fundo", "Perto da câmera"])
                                                        : (a[0] < b[0] ? ["Esquerda", "Direita"] : ["Direita", "Esquerda"]);
}
function desenhar() {
  const p = projetar(cantos), k = 1 / desenho.getScreenCTM().a;         // tamanho de 1 pixel da tela na imagem
  borda.setAttribute("points", cantos.map(c => c.join()).join(" "));
  ligar(linha, p(.5, 0), p(.5, 1));
  ligar(rede, p(0, .5), p(1, .5));
  alcas.forEach((g, i) => {
    g.setAttribute("transform", `translate(${cantos[i]})`);
    g.children[0].setAttribute("r", 24 * k);
    g.children[1].setAttribute("r", 9 * k);
  });
  nomesDosLados().forEach((n, i) => { $("nome-" + i).textContent = n; });
  pintarJogadores();
}

// cada jogador fica com a ponta da mesa mais perto dos pés dele
const marcas = jogadores => jogadores.map(c => {
  const b = document.createElement("button"), s = document.createElement("span");
  b.type = "button"; b.className = "jogador"; b.append(s);
  Object.assign(b.style, {left: 100 * c[0] / L + "%", top: 100 * c[1] / A + "%", width: 100 * (c[2] - c[0]) / L + "%", height: 100 * (c[3] - c[1]) / A + "%"});
  $("cena-jogo").append(b);
  b.onclick = () => marcar(pontaDe()[caixas.indexOf(b)]);
  b.pe = [(c[0] + c[2]) / 2, c[3]];
  return b;
});
let caixas = marcas(olhar.jogadores || []), qual = 0;
if ($("outra-imagem")) $("outra-imagem").onclick = async () => {
  const n = qual = (qual + 1) % olhar.jogos.length, j = olhar.jogos[n], foto = new Image();
  foto.src = j.url;
  try { await foto.decode(); } catch { return; }
  if (n !== qual) return;                                      // já pediu outra
  $("cena-jogo").querySelector("img").src = j.url;
  if ($("jogo-em")) $("jogo-em").textContent = hora(j.t);
  for (const b of caixas) b.remove();
  caixas = marcas(j.jogadores);
  pintarJogadores();
};
function pontaDe() {
  const [a, b] = pontas();
  if (caixas.length === 2) {
    const [p, q] = caixas.map(c => c.pe);
    return dist(p, a) + dist(q, b) <= dist(p, b) + dist(q, a) ? [0, 1] : [1, 0];
  }
  return caixas.map(c => dist(c.pe, a) <= dist(c.pe, b) ? 0 : 1);
}
const escolhida = () => { const r = document.querySelector("[name=ponta]:checked"); return r ? +r.value : null; };
function marcar(ponta) { document.querySelector(`[name=ponta][value="${ponta}"]`).checked = true; pintarJogadores(); }
function pintarJogadores() {
  const minha = escolhida(), de = pontaDe();
  caixas.forEach((b, i) => {
    const eu = minha === de[i];
    b.className = "jogador" + (b.offsetLeft > b.parentNode.clientWidth / 2 ? " da-direita" : "") + (minha === null ? "" : eu ? " eu" : " outro");
    b.firstChild.textContent = minha === null ? "Sou eu" : eu ? "Você" : adversario;
    b.setAttribute("aria-pressed", String(minha !== null && eu));
  });
}
for (const r of document.querySelectorAll("[name=ponta]")) r.onchange = pintarJogadores;
$("virar").onclick = () => {
  cantos = [...cantos.slice(1), cantos[0]];                    // a outra dupla de lados vira ponta
  for (const r of document.querySelectorAll("[name=ponta]")) r.checked = false;
  desenhar();
};
addEventListener("resize", desenhar);
enquadrar();
if (olhar.meu_lado) {                                          // já tinha respondido: lado 1 é perto ou esquerda
  const nomes = nomesDosLados(), um = nomes.findIndex(n => n === "Perto da câmera" || n === "Esquerda");
  marcar(olhar.meu_lado === 1 ? um : 1 - um);
}

$("do_set").onchange = () => { if (+$("ate_set").value < +$("do_set").value) $("ate_set").value = $("do_set").value; };
$("conferir").onsubmit = async e => {
  e.preventDefault();
  const form = e.target, dados = new FormData(form), aviso = texto => { $("problema").textContent = texto; $("problema").hidden = false; $("analisar").disabled = false; };
  if (escolhida() === null) return aviso("Toque em quem é você no vídeo.");
  dados.set("cantos", JSON.stringify(cantos));
  $("analisar").disabled = true;
  try {
    const r = await fetch(form.dataset.enviar, {method: "POST", body: dados, headers: {"X-CSRFToken": document.querySelector("meta[name=csrf]").content}});
    const j = await r.json().catch(() => ({}));
    if (!r.ok) return aviso(j.erro || "Não consegui enviar. Recarregue a página e tente de novo.");
    location.href = form.dataset.pronto;
  } catch { aviso("Sem conexão com o sistema. Tente de novo."); }
};
