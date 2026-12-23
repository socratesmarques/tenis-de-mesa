// A mesa vista por mim: eu embaixo, o adversário em cima. u vai da esquerda à direita de quem joga daquele lado; v, da rede ao fundo.
const ESQUERDA_A_DIREITA = ["esquerda", "meio", "direita"], DA_REDE_AO_FUNDO = ["curta", "media", "longa"];

// lugar no lado de alguém -> posição no tampo inteiro, de 0 a 1
function noTampo({u, v}, meu) { return meu ? [u, .5 + v / 2] : [1 - u, .5 - v / 2]; }
// toque numa metade da mesa -> lugar no lado de quem joga ali
function doToque(e, metade, meu) {
  const r = metade.getBoundingClientRect(), x = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), y = Math.min(1, Math.max(0, (e.clientY - r.top) / r.height));
  return meu ? {u: x, v: y} : {u: 1 - x, v: 1 - y};
}

// cor do calor: uma só, o laranja da bola, mais clara e mais cheia onde caem mais bolas
const ESCALA = [[0, 196, 92, 30, 0], [.18, 214, 104, 30, .5], [.5, 255, 140, 40, .84], [1, 255, 206, 140, .97]];
function corDoCalor(t) {
  const k = ESCALA.findIndex(e => e[0] >= t), a = ESCALA[Math.max(0, k - 1)], b = ESCALA[k], m = b[0] === a[0] ? 0 : (t - a[0]) / (b[0] - a[0]);
  return [1, 2, 3, 4].map(i => a[i] + (b[i] - a[i]) * m);
}

// bolas: [{lugar, meu, conferido}]. Com menos de 5 bolas juntas a cor não chega ao máximo: uma bola só não é ponto quente.
function pintarCalor(tela, bolas, calor = true) {
  const c = tela.getContext("2d"), L = tela.width, A = tela.height, raio = 40, cheio = 5;
  c.clearRect(0, 0, L, A);
  const onde = bolas.map(b => { const [x, y] = noTampo(b.lugar, b.meu); return [x * L, y * A, b.conferido]; });
  if (calor && onde.length) {
    const soma = new Float32Array(L * A);
    for (const [x, y] of onde)
      for (let j = Math.max(0, Math.floor(y - 2.6 * raio)); j < Math.min(A, y + 2.6 * raio); j++)
        for (let i = Math.max(0, Math.floor(x - 2.6 * raio)); i < Math.min(L, x + 2.6 * raio); i++)
          soma[j * L + i] += Math.exp(-((i - x) ** 2 + (j - y) ** 2) / (2 * raio * raio / 2.2));
    const topo = Math.max(cheio, soma.reduce((a, b) => Math.max(a, b), 0)), img = c.createImageData(L, A);
    for (let k = 0; k < soma.length; k++) {
      if (soma[k] < .02) continue;
      const [r, g, b, a] = corDoCalor(Math.min(1, soma[k] / topo));
      img.data.set([r, g, b, a * 255], k * 4);
    }
    c.putImageData(img, 0, 0);
  }
  for (const [x, y, conferido] of onde) {
    c.beginPath();
    c.arc(x, y, calor ? 4.5 : 9, 0, 7);
    c.lineWidth = calor ? 2 : 3;
    c.strokeStyle = "#fff";
    if (conferido || !calor) { c.fillStyle = calor ? "#fff" : "#ff9628"; c.fill(); }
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
      b.onclick = e => aoTocar({zona: b.dataset.zona, meu, botao: b, lugar: e.detail ? doToque(e, metade, meu) :      // pelo teclado: o meio da zona
        {u: (ESQUERDA_A_DIREITA.indexOf(a) + .5) / 3, v: (DA_REDE_AO_FUNDO.indexOf(f) + .5) / 3}});
      metade.append(b);
    }
  }
}
