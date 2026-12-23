// O rali da página inicial: por cima do vídeo, o que a análise viu nele. Sem vídeo escolhido, desenha também a mesa.
// As silhuetas dos jogadores são recortadas do próprio quadro, para eles passarem na frente do título.
const vitrine = document.querySelector("[data-rali]");
const OURO = "255,176,0", CLARO = "246,244,241", RASTRO = .5;

async function ligar(caixa) {
  const rali = await (await fetch(caixa.dataset.rali)).json(), video = caixa.querySelector("video"), tela = caixa.querySelector("canvas"), c = tela.getContext("2d");
  const mesinha = caixa.querySelector(".mesinha"), conta = caixa.querySelector("[data-golpes]"), palavra = caixa.querySelector("[data-palavra]"), pausa = caixa.querySelector(".pausa");
  const pausado = localStorage.vitrine === "parada";      // a escolha de quem pausou vale na próxima visita
  const bolinhas = rali.quiques.map((q, n) => {
    const i = document.createElement("i");
    i.textContent = n + 1;
    i.className = (q.lado ? "la" : "ca") + (q.visto ? "" : " conta-de-cabeca");
    i.style.left = 100 * q.c + "%";
    i.style.top = 100 * q.l + "%";
    mesinha.append(i);
    return i;
  });
  let L = 0, A = 0, escala = 1, dx = 0, dy = 0, andando = !pausado, comeco = performance.now(), guardado = 0;

  // o vídeo cobre a caixa cortando o que sobra; o desenho precisa cair no mesmo lugar
  function medir() {
    const r = tela.getBoundingClientRect(), fino = Math.min(2, devicePixelRatio || 1), [px, py] = getComputedStyle(video || tela).objectPosition.split(" ").map(v => parseFloat(v) / 100);
    tela.width = Math.round(r.width * fino);
    tela.height = Math.round(r.height * fino);
    L = r.width; A = r.height;
    escala = Math.max(L / rali.largura, A / rali.altura);
    dx = (L - rali.largura * escala) * px;
    dy = (A - rali.altura * escala) * py;
    c.setTransform(fino * escala, 0, 0, fino * escala, fino * dx, fino * dy);
  }
  const caminho = pontos => { c.beginPath(); for (let k = 0; k < pontos.length; k += 2) c.lineTo(pontos[k], pontos[k + 1]); c.closePath(); };

  function mesa() {
    const [a, b, d, e, r1, r2] = rali.mesa, perna = (p, h) => { c.beginPath(); c.moveTo(...p); c.lineTo(p[0], p[1] + h); c.stroke(); };
    c.strokeStyle = "#33416a"; c.lineWidth = 5;
    perna([a[0] - 24, a[1] + 8], 150); perna([e[0] + 26, e[1] + 8], 140); perna([b[0] - 14, b[1] + 8], 100);
    c.beginPath(); for (const p of [a, b, d, e]) c.lineTo(...p); c.closePath();
    c.fillStyle = "#22346a"; c.fill();
    c.strokeStyle = `rgb(${CLARO})`; c.lineWidth = 4; c.lineJoin = "round"; c.stroke();
    const meio = (p, q) => [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2];
    c.lineWidth = 1.5; c.beginPath(); c.moveTo(...meio(a, b)); c.lineTo(...meio(d, e)); c.stroke();
    c.beginPath(); c.moveTo(...r1); c.lineTo(...r2); c.lineTo(r2[0], r2[1] - 26); c.lineTo(r1[0], r1[1] - 22); c.closePath();
    c.fillStyle = `rgba(${CLARO},.16)`; c.fill(); c.lineWidth = 2.5; c.stroke();
  }

  function desenhar(t) {
    c.save(); c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, tela.width, tela.height); c.restore();
    if (video) {
      const quem = rali.pessoas[Math.min(rali.pessoas.length - 1, Math.round(t * rali.fps))] || [];
      for (const p of quem) { c.save(); caminho(p); c.clip(); c.drawImage(video, 0, 0, rali.largura, rali.altura); c.restore(); }
    } else mesa();
    for (const q of rali.quiques) {                    // o anel que se abre onde a bola quicou
      const s = t - q.t, onde = rali.bola.find(b => b[0] >= q.t - .001);
      if (s < 0 || s > .7 || !onde) continue;
      c.strokeStyle = `rgba(${CLARO},${1 - s / .7})`; c.lineWidth = 2.5;
      c.beginPath(); c.ellipse(onde[1], onde[2], 8 + 44 * s, 3.5 + 20 * s, 0, 0, 7); c.stroke();
    }
    const perto = rali.bola.filter(b => b[0] <= t + .001 && b[0] > t - RASTRO);
    c.lineCap = "round";
    for (const [grossura, forca] of [[11, .22], [4, .95]]) for (let k = 1; k < perto.length; k++) {
      const [ta, xa, ya] = perto[k - 1], [tb, xb, yb] = perto[k], novo = 1 - (t - tb) / RASTRO;
      if (tb - ta > .22) continue;                     // a bola sumiu atrás de alguém: não invento o caminho
      c.strokeStyle = `rgba(${OURO},${forca * novo})`; c.lineWidth = grossura * (.3 + .7 * novo);
      c.beginPath(); c.moveTo(xa, ya); c.lineTo(xb, yb); c.stroke();
    }
    const bola = perto.at(-1);
    if (bola && t - bola[0] < .1) {
      c.fillStyle = "#fff"; c.beginPath(); c.arc(bola[1], bola[2], 5, 0, 7); c.fill();
      c.strokeStyle = `rgb(${OURO})`; c.lineWidth = 3; c.beginPath(); c.arc(bola[1], bola[2], 11, 0, 7); c.stroke();
    }
    rali.quiques.forEach((q, n) => bolinhas[n].classList.toggle("marcou", t >= q.t));
    const golpes = rali.golpes.filter(g => g <= t).length;
    conta.textContent = golpes;
    palavra.textContent = golpes === 1 ? "golpe" : "golpes";
  }

  const agora = () => video ? video.currentTime : andando ? (performance.now() - comeco) / 1000 % rali.dura : guardado;
  function seguir() {
    desenhar(agora());
    if (andando) requestAnimationFrame(seguir);
  }
  // com o aviso de cada quadro do vídeo, o desenho cai exatamente no quadro que está na tela
  function seguirVideo(_, q) {
    desenhar(q.mediaTime);
    video.requestVideoFrameCallback(seguirVideo);
  }
  function parar(sim) {
    if (sim) { guardado = agora(); video?.pause(); }
    else { comeco = performance.now() - guardado * 1000; video?.play().catch(() => {}); }
    andando = !sim;
    pausa.setAttribute("aria-label", sim ? "Tocar o vídeo de fundo" : "Pausar o vídeo de fundo");
    pausa.classList.toggle("parada", sim);
    if (!sim && !video?.requestVideoFrameCallback) seguir();
  }
  medir();
  addEventListener("resize", () => { medir(); desenhar(agora()); });
  pausa.hidden = false;
  pausa.onclick = () => { parar(andando); if (andando) delete localStorage.vitrine; else localStorage.vitrine = "parada"; };
  if (video?.requestVideoFrameCallback) video.requestVideoFrameCallback(seguirVideo);
  if (pausado) {                                       // parado, mostra o fim do rali
    guardado = rali.golpes.at(-1);
    if (video) { video.autoplay = false; video.pause(); video.currentTime = guardado; video.addEventListener("seeked", () => desenhar(guardado), {once: true}); }
    parar(true);
    desenhar(guardado);
  } else {
    video?.play().catch(() => parar(true));            // celular economizando bateria não deixa tocar sozinho
    if (!video?.requestVideoFrameCallback) seguir();
  }
}
if (vitrine) ligar(vitrine);
