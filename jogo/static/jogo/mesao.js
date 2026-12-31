// A mesa vista por mim: eu embaixo, o adversário em cima. u vai da esquerda à direita de quem joga daquele lado; v, da rede ao fundo.
const ESQUERDA_A_DIREITA = ["esquerda", "meio", "direita"], DA_REDE_AO_FUNDO = ["curta", "media", "longa"];

// lugar no lado de alguém -> posição no tampo inteiro, de 0 a 1
function noTampo({u, v}, meu) { return meu ? [u, .5 + v / 2] : [1 - u, .5 - v / 2]; }
// toque numa metade da mesa -> lugar no lado de quem joga ali
function doToque(e, metade, meu) {
  const r = metade.getBoundingClientRect(), x = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), y = Math.min(1, Math.max(0, (e.clientY - r.top) / r.height));
  return meu ? {u: x, v: y} : {u: 1 - x, v: 1 - y};
}
function zonaDe({u, v}) { return `${DA_REDE_AO_FUNDO[Math.min(2, Math.floor(v * 3))]}-${ESQUERDA_A_DIREITA[Math.min(2, Math.floor(u * 3))]}`; }

// O calor, em três desenhos da mesma conta: a mesa coberta de bolas, maiores e mais claras onde caíram mais pontos (o video.py desenha igual);
// de bolinhas, com mais detalhe; ou de manchas, em 5 degraus de cor. São [colunas, filas] do quadriculado em que o calor é medido.
const TIPOS = {bolas: [17, 30], bolinhas: [24, 44], manchas: [48, 86]}, ALCANCE = .15;
const CHEIO = 5;                                                  // com menos de 5 bolas juntas o calor não chega ao máximo: uma só não é ponto quente
const DEGRAUS = [[.12, 0x73, 0x5a, 0x31], [.3, 0xae, 0x7c, 0x1a], [.5, 0xf6, 0xaa, 0x03], [.7, 0xff, 0xcf, 0x62], [.87, 0xff, 0xf2, 0xd2]];      // as cores da legenda
// o tipo escolhido fica guardado neste aparelho e vale para todas as mesas do site
let tipoDeMapa = "bolas";
try { if (Object.hasOwn(TIPOS, localStorage.tipoDeMapa)) tipoDeMapa = localStorage.tipoDeMapa; } catch { /* navegador que não deixa guardar */ }
function escolherTipo(tipo) {
  tipoDeMapa = tipo;
  try { localStorage.tipoDeMapa = tipo; } catch { /* vale só até sair da página */ }
}
const CORES = [[0, 92, 78, 58], [.22, 156, 112, 32], [.55, 255, 176, 0], [1, 255, 242, 210]];
function corDoCalor(t) {
  const k = Math.max(1, CORES.findIndex(c => c[0] >= t)), a = CORES[k - 1], b = CORES[k], m = (t - a[0]) / (b[0] - a[0]);
  return `rgb(${[1, 2, 3].map(i => Math.round(a[i] + (b[i] - a[i]) * m))})`;
}
function medirCalor(bolas, [colunas, filas]) {
  const soma = new Float32Array(colunas * filas), perto = (n, i, onde, metros) => Math.exp(-((((i + .5) / n - onde) * metros) ** 2) / (2 * ALCANCE * ALCANCE));
  for (const b of bolas) {
    const [x, y] = noTampo(b.lugar, b.meu), naColuna = Float64Array.from({length: colunas}, (_, i) => perto(colunas, i, x, 1.525));
    for (let j = 0, k = 0; j < filas; j++) {
      const naFila = perto(filas, j, y, 2.74);
      for (let i = 0; i < colunas; i++) soma[k++] += naColuna[i] * naFila;
    }
  }
  const topo = Math.max(CHEIO, ...soma);
  return soma.map(v => v / topo);
}

const parado = matchMedia("(prefers-reduced-motion:reduce)");
// bolas: [{lugar, meu, conferido}]. `metade`: a que está em jogo (true é a minha). `foco`: a zona aberta, com as bolas de verdade por cima.
function pintarCalor(tela, bolas, {metade = null, foco = null, crescer = false} = {}) {
  const tipo = bolas.length ? tipoDeMapa : "bolas";               // sem nenhum ponto a mancha seria só a mesa lisa
  const [COLUNAS, FILAS] = TIPOS[tipo], c = tela.getContext("2d"), L = tela.width, A = tela.height, passo = L / COLUNAS, calor = medirCalor(bolas, TIPOS[tipo]), comeco = performance.now();
  const mancha = tipo === "manchas" && desenharManchas(calor, L, A, metade), raio = L / TIPOS.bolas[0] * .46;
  const vez = tela.vez = (tela.vez || 0) + 1;                     // um desenho novo interrompe o anterior
  function quadro(agora) {
    if (vez !== tela.vez) return;
    const t = crescer && !parado.matches ? (agora - comeco) / 420 : 9;
    c.clearRect(0, 0, L, A);
    let falta = false;
    if (mancha) {
      const aberto = 1 - (1 - Math.min(1, t / 1.6)) ** 3;          // abre a partir da rede
      falta = aberto < 1;
      c.save();
      c.beginPath();
      c.rect(0, A / 2 * (1 - aberto), L, A * aberto);
      c.clip();
      c.globalAlpha = foco ? .3 : 1;
      c.drawImage(mancha, 0, 0);
      c.restore();
    } else calor.forEach((v, k) => {
      const col = k % COLUNAS, fila = Math.floor(k / COLUNAS), meu = fila >= FILAS / 2;
      if (metade !== null && meu !== metade) return;
      const daRede = Math.abs(fila + .5 - FILAS / 2) / (FILAS / 2);
      const solta = Math.min(1, Math.max(0, t - daRede * .9)), pulo = solta < 1 ? solta * (1 + .5 * Math.sin(solta * Math.PI)) : 1;      // caem a partir da rede e passam um pouco do tamanho
      falta ||= solta < 1;
      c.beginPath();
      c.arc((col + .5) * passo, (fila + .5) * A / FILAS, passo * (v < .04 ? .06 : .09 + .4 * Math.sqrt(v) * pulo), 0, 7);
      c.fillStyle = v < .04 ? "rgba(255,255,255,.2)" : corDoCalor(v);
      c.globalAlpha = foco && v >= .04 ? .3 : 1;                  // com uma zona aberta quem aparece são as bolas dela
      c.fill();
    });
    c.globalAlpha = 1;
    if (foco) pintarBolas(c, L, A, bolas.filter(b => zonaDe(b.lugar) === foco), raio);
    if (falta) requestAnimationFrame(quadro);
  }
  quadro(comeco);
}
// o calor em degraus, como as curvas de um mapa de relevo: entre um quadrado medido e outro, o valor é o do meio do caminho
function desenharManchas(calor, L, A, metade) {
  const [colunas, filas] = TIPOS.manchas, tela = document.createElement("canvas"), de = metade === true ? A / 2 : 0, ate = metade === false ? A / 2 : A;
  tela.width = L;
  tela.height = A;
  const c = tela.getContext("2d"), imagem = c.createImageData(L, ate - de), pontos = new Uint32Array(imagem.data.buffer);
  const cores = DEGRAUS.map(([, r, g, b]) => (255 << 24 | b << 16 | g << 8 | r) >>> 0);
  const entre = (n, tamanho) => Array.from({length: tamanho}, (_, i) => { const x = Math.min(n - 1, Math.max(0, (i + .5) / tamanho * n - .5)), a = Math.min(n - 2, Math.floor(x)); return [a, x - a]; });
  const colunaDe = entre(colunas, L), filaDe = entre(filas, A);
  for (let y = de, k = 0; y < ate; y++) {
    const [j, q] = filaDe[y];
    for (let x = 0; x < L; x++, k++) {
      const [i, p] = colunaDe[x], n = j * colunas + i, v = (calor[n] * (1 - p) + calor[n + 1] * p) * (1 - q) + (calor[n + colunas] * (1 - p) + calor[n + colunas + 1] * p) * q;
      let d = 0;
      while (d < DEGRAUS.length && v >= DEGRAUS[d][0]) d++;
      if (d) pontos[k] = cores[d - 1];
    }
  }
  c.putImageData(imagem, 0, de);
  return tela;
}
// as bolas uma a uma: cheia é a que a pessoa conferiu, só o contorno é palpite
function pintarBolas(c, L, A, bolas, raio, cor = "#f6f9ff") {
  for (const b of bolas) {
    const [x, y] = noTampo(b.lugar, b.meu);
    c.beginPath();
    c.arc(x * L, y * A, raio, 0, 7);
    c.lineWidth = raio * .42;
    c.strokeStyle = "#f6f9ff";
    c.fillStyle = b.conferido ? cor : "#1646bd";
    c.fill();
    c.stroke();
  }
}

// as 9 zonas de cada metade, como botões. Na metade do adversário a esquerda dele fica à minha direita e o fundo fica em cima.
function montarZonas(mesa, aoTocar) {
  for (const meu of [false, true]) {
    const metade = mesa.querySelector(meu ? ".minha" : ".dele"), fundos = meu ? DA_REDE_AO_FUNDO : [...DA_REDE_AO_FUNDO].reverse(), alas = meu ? ESQUERDA_A_DIREITA : [...ESQUERDA_A_DIREITA].reverse();
    for (const f of fundos) for (const a of alas) {
      const b = document.createElement("button");
      b.type = "button";
      b.dataset.zona = `${f}-${a}`;
      b.ariaLabel = `${meu ? "Meu lado" : "Lado do adversário"}: ${f.replace("media", "média")}, ${a}`;       // cada tela troca pelo que o toque faz nela
      b.onclick = e => aoTocar({zona: b.dataset.zona, meu, botao: b, lugar: e.detail ? doToque(e, metade, meu) :      // pelo teclado: o meio da zona
        {u: (ESQUERDA_A_DIREITA.indexOf(a) + .5) / 3, v: (DA_REDE_AO_FUNDO.indexOf(f) + .5) / 3}});
      metade.append(b);
    }
  }
}

// mesas só de olhar (entrada, partida, adversário, evolução): os lugares vêm da página
for (const mesa of document.querySelectorAll(".mesao[data-calor]")) {
  const {lugares, zona} = JSON.parse(document.getElementById(mesa.dataset.calor).textContent), minha = mesa.dataset.lado === "perdi";
  pintarCalor(mesa.querySelector("canvas"), lugares.map(lugar => ({lugar, meu: minha})), {metade: minha, crescer: true});
  if (zona && zona !== "saque") {                                 // o contorno liga a frase ao lugar da mesa
    const [f, a] = zona.split("-"), marca = document.createElement("i"), i = DA_REDE_AO_FUNDO.indexOf(f), j = ESQUERDA_A_DIREITA.indexOf(a);
    marca.className = "zona-marcada";
    marca.style.gridArea = minha ? `${i + 1}/${j + 1}` : `${3 - i}/${3 - j}`;
    mesa.querySelector(minha ? ".minha" : ".dele").append(marca);
  }
}
