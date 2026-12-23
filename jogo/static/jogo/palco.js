// O palco da tela de espera mostra o trabalho de verdade: a imagem do próprio vídeo, com o que a análise acabou de ver.
// A rede varre a tela de uma imagem para a outra, como no vídeo pronto. Se a próxima demora, a rede percorre a imagem de um
// lado para o outro, como um raio-x. Enquanto não há imagem nenhuma, a mesa joga sozinha.
// `calmo`: sem movimento, para quem pediu isso ao aparelho ou parou a animação no botão da tela.
function abrirPalco(tela, calmo) {
  const c = tela.getContext("2d"), OURO = "255,176,0", PAPEL = "246,244,241", VARRER = 800;
  const camada = () => Object.assign(document.createElement("canvas"), {width: tela.width, height: tela.height});
  const suave = t => t < .5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2;
  let k = 1, atual = null, antiga = null, virou = 0, laco = 0, mesa = null, fonte = null, vivo = null, rastro = [], fechando = null, carregando = false, chegou = 0;

  // ---- a imagem inteira, com as sobras preenchidas por ela mesma, bem desfocada
  function por(d, img) {
    const W = tela.width, H = tela.height, w = img.width, h = img.height, cabe = Math.min(W / w, H / h), enche = Math.max(W / w, H / h);
    const e = enche / cabe < 1.16 ? enche : cabe, lugar = {x: (W - w * e) / 2, y: (H - h * e) / 2, w: w * e, h: h * e};
    if (e === cabe && enche > cabe) {
      const pouco = Object.assign(document.createElement("canvas"), {width: 16, height: 9});
      pouco.getContext("2d").drawImage(img, 0, 0, 16, 9);
      d.imageSmoothingQuality = "high";
      d.drawImage(pouco, -W * .06, -H * .06, W * 1.12, H * 1.12);
      d.fillStyle = "rgba(17,27,52,.62)";
      d.fillRect(0, 0, W, H);
    }
    d.drawImage(img, lugar.x, lugar.y, lugar.w, lugar.h);
    return lugar;
  }
  function trocar(nova) {
    if (!calmo) {
      antiga = camada();
      antiga.getContext("2d").drawImage(tela, 0, 0);
      virou = performance.now();
    }
    atual = nova;
    chegou = performance.now();
    andar();
  }
  function raioX(ha) {                                                  // ha: há quanto tempo esta imagem está na tela, em ms
    const W = tela.width, H = tela.height, volta = ha / 3400 % 2, indo = volta < 1, x = W * (.04 + .92 * suave(indo ? volta : 2 - volta));
    const forca = Math.min(1, ha / 700), para = indo ? -1 : 1, largo = W * .2;
    const luz = c.createLinearGradient(x, 0, x + para * largo, 0);
    luz.addColorStop(0, `rgba(${OURO},${.24 * forca})`); luz.addColorStop(1, `rgba(${OURO},0)`);
    c.fillStyle = luz; c.fillRect(Math.min(x, x + para * largo), 0, largo, H);
    c.fillStyle = `rgba(${PAPEL},${.85 * forca})`; c.fillRect(x - 1.5 * k, 0, 3 * k, H);
    c.globalAlpha = forca;
    bolinha(x, H * (.86 - .3 * Math.abs(Math.sin(ha / 1000 * Math.PI))), 9 * k);
    c.globalAlpha = 1;
  }

  // ---- a mesa jogando sozinha
  const COMP = 2.74, MEIA = COMP / 2, LADO = 1.525 / 2, T1 = .5, T2 = .32, T = T1 + T2, giro = -.98, subida = .56;
  const sorte = n => { const s = Math.sin(n * 12.9898 + 4.1) * 43758.5453; return s - Math.floor(s); };
  function ver([x, y, z]) {
    const X = x * Math.cos(giro) - y * Math.sin(giro), Y = x * Math.sin(giro) + y * Math.cos(giro);
    const e = Math.min(tela.width * .3, tela.height * .46) * 5.4 / (5.4 + Y * Math.cos(subida) - z * Math.sin(subida));
    return [tela.width / 2 + X * e, tela.height * .49 - (z * Math.cos(subida) + Y * Math.sin(subida)) * e, e];
  }
  const caminho = (d, pontos) => { d.beginPath(); pontos.map(ver).forEach(([x, y], i) => i ? d.lineTo(x, y) : d.moveTo(x, y)); };
  function montarMesa() {
    const fundo = camada(), rede = camada(), d = fundo.getContext("2d"), r = rede.getContext("2d");
    const luz = d.createRadialGradient(tela.width / 2, tela.height * .5, 0, tela.width / 2, tela.height * .5, tela.width * .6);
    luz.addColorStop(0, "#1e2c58"); luz.addColorStop(1, "#0d152b");
    d.fillStyle = luz; d.fillRect(0, 0, tela.width, tela.height);
    const cantos = [[-MEIA, -LADO, 0], [MEIA, -LADO, 0], [MEIA, LADO, 0], [-MEIA, LADO, 0]];
    d.save(); d.shadowColor = "rgba(3,6,16,.75)"; d.shadowBlur = 46 * k; d.shadowOffsetY = 26 * k;
    caminho(d, cantos); d.closePath(); d.fillStyle = "#22326a"; d.fill(); d.restore();
    d.fillStyle = `rgba(${PAPEL},.13)`;
    for (let i = 1; i < 22; i++) for (let j = 1; j < 12; j++) { const [x, y, e] = ver([-MEIA + COMP * i / 22, -LADO + 2 * LADO * j / 12, 0]); d.beginPath(); d.arc(x, y, e * .008, 0, 7); d.fill(); }
    d.strokeStyle = `rgb(${PAPEL})`; d.lineWidth = 4 * k; d.lineJoin = "round";
    caminho(d, cantos); d.closePath(); d.stroke();
    d.globalAlpha = .5; d.lineWidth = 1.6 * k; caminho(d, [[-MEIA, 0, 0], [MEIA, 0, 0]]); d.stroke();
    const F = LADO + .15, A = .1525;
    r.strokeStyle = `rgba(${PAPEL},.34)`; r.lineWidth = .8 * k;
    for (let i = 0; i <= 46; i++) { const y = -F + 2 * F * i / 46; caminho(r, [[0, y, 0], [0, y, A]]); r.stroke(); }
    for (let i = 0; i < 5; i++) { caminho(r, [[0, -F, A * i / 5], [0, F, A * i / 5]]); r.stroke(); }
    r.strokeStyle = `rgb(${PAPEL})`; r.lineWidth = 3.4 * k; r.lineCap = "round";
    caminho(r, [[0, -F, 0], [0, -F, A], [0, F, A], [0, F, 0]]); r.stroke();
    return {fundo, rede};
  }
  function golpe(n) {
    const s = n % 2 ? 1 : -1, y = m => (sorte(m) - .5) * 1.25;
    return {de: [s * 1.6, y(n), .34], quique: [-s * (.55 + .7 * sorte(n + 50)), y(n + 90) * .95, 0], ate: [-s * 1.6, y(n + 1), .34], cor: s < 0 ? OURO : PAPEL};
  }
  function onde(t) {
    const n = Math.floor(t / T), g = golpe(n), f = t - n * T, voa = f < T1, u = voa ? f / T1 : (f - T1) / T2;
    const [a, b] = voa ? [g.de, g.quique] : [g.quique, g.ate];
    return [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u + (voa ? 1.25 : .62) * u * (1 - u), g.cor];
  }
  function jogar(t) {
    mesa = mesa || montarMesa();
    c.drawImage(mesa.fundo, 0, 0);
    const n = Math.floor(t / T);
    for (let m = Math.max(0, n - 6); m <= n; m++) {                     // onde ela quicou: um anel que abre e um ponto que fica um pouco
      const g = golpe(m), idade = t - m * T - T1;
      if (idade < 0) continue;
      const [x, y, e] = ver(g.quique), some = Math.max(0, 1 - idade / 4.2);
      c.fillStyle = `rgba(${g.cor},${some})`; c.beginPath(); c.ellipse(x, y, e * .034, e * .024, 0, 0, 7); c.fill();
      if (idade < .6) { const a = idade / .6; c.strokeStyle = `rgba(${g.cor},${.9 * (1 - a)})`; c.lineWidth = 2.6 * k * (1 - a) + .4; c.beginPath(); c.ellipse(x, y, e * (.05 + .2 * a), e * (.034 + .135 * a), 0, 0, 7); c.stroke(); }
    }
    const bola = onde(t), sombra = Math.abs(bola[0]) < MEIA && ver([bola[0], bola[1], 0]);
    if (sombra) { c.fillStyle = "rgba(4,7,16,.4)"; c.beginPath(); c.ellipse(sombra[0], sombra[1], sombra[2] * .042, sombra[2] * .026, 0, 0, 7); c.fill(); }
    const longe = Math.sin(giro) * bola[0] > 0, desenhar = () => {
      risco(Array.from({length: 15}, (_, i) => onde(Math.max(0, t - .3 * (1 - i / 14)))).map(p => { const v = ver(p); return [v[0], v[1], p[3]]; }), 11 * k);
      bolinha(...ver(bola).slice(0, 2), ver(bola)[2] * .052);
    };
    if (longe) desenhar();
    c.drawImage(mesa.rede, 0, 0);
    if (!longe) desenhar();
  }
  function risco(p, grosso, d = c) {                                    // o rastro: afina e apaga para trás
    const lado = i => {                                                 // para que lado a fita se abre em cada ponto
      const [a, b] = [p[Math.max(0, i - 1)], p[Math.min(p.length - 1, i + 1)]], x = b[0] - a[0], y = b[1] - a[1], m = Math.hypot(x, y) || 1;
      return [-y / m, x / m];
    };
    for (const [g, forca] of [[3, .16], [1, .9]]) for (let i = 1; i < p.length; i++) {
      const [ax, ay] = p[i - 1], [bx, by, cor] = p[i], u = (i - 1) / (p.length - 1), v = i / (p.length - 1), [px, py] = lado(i - 1), [qx, qy] = lado(i), r = grosso * g * u / 2, s = grosso * g * v / 2;
      d.fillStyle = `rgba(${cor},${forca * v * v})`;
      d.beginPath(); d.moveTo(ax + px * r, ay + py * r); d.lineTo(bx + qx * s, by + qy * s); d.lineTo(bx - qx * s, by - qy * s); d.lineTo(ax - px * r, ay - py * r); d.fill();
    }
  }
  function bolinha(x, y, r, d = c) {
    const luz = d.createRadialGradient(x, y, 0, x, y, r * 4.5);
    luz.addColorStop(0, `rgba(${OURO},.5)`); luz.addColorStop(1, `rgba(${OURO},0)`);
    d.fillStyle = luz; d.beginPath(); d.arc(x, y, r * 4.5, 0, 7); d.fill();
    d.fillStyle = `rgb(${OURO})`; d.beginPath(); d.arc(x, y, r, 0, 7); d.fill();
    d.fillStyle = "#ffe8b0"; d.beginPath(); d.arc(x - r * .3, y - r * .34, r * .3, 0, 7); d.fill();
  }

  // ---- um quadro da tela
  function passo(agora) {
    laco = 0;
    const W = tela.width, H = tela.height;
    if (!atual) jogar(calmo ? 1.05 : agora / 1000);
    else c.drawImage(atual, 0, 0);
    const varrendo = atual && !vivo && !calmo && !fechando, ha = agora - chegou - VARRER - 900;
    if (varrendo && ha > 0) raioX(ha);
    const v = antiga ? (agora - virou) / VARRER : 1;
    if (v < 1) {
      const x = Math.round(-30 * k + (W + 60 * k) * suave(Math.max(0, v))), corte = Math.min(W, Math.max(0, x));
      if (corte < W) c.drawImage(antiga, corte, 0, W - corte, H, corte, 0, W - corte, H);
      const escuro = c.createLinearGradient(x, 0, x + 70 * k, 0);
      escuro.addColorStop(0, "rgba(6,10,22,.5)"); escuro.addColorStop(1, "rgba(6,10,22,0)");
      c.fillStyle = escuro; c.fillRect(x, 0, 70 * k, H);
      c.fillStyle = `rgb(${PAPEL})`; c.fillRect(x - 2.5 * k, 0, 5 * k, H);
      bolinha(x, H * .42, 11 * k);
    } else antiga = null;
    if (fechando) {                                                     // acabou: a bola vem até a tela e cobre tudo
      const f = Math.min(1, (agora - fechando.desde) / 620);
      c.fillStyle = `rgb(${OURO})`; c.beginPath(); c.arc(W / 2, H / 2, 12 * k + f ** 2.4 * Math.hypot(W, H) * .56, 0, 7); c.fill();
      if (f >= 1) return fechando.pronto();
    }
    if (antiga || fechando || varrendo || !atual && !calmo) andar();
  }
  const andar = () => { laco = laco || requestAnimationFrame(passo); };

  function medir() {
    k = Math.min(devicePixelRatio || 1, 2);
    const w = Math.round(tela.clientWidth * k), h = Math.round(tela.clientHeight * k);
    if (!w || w === tela.width && h === tela.height) return;
    Object.assign(tela, {width: w, height: h});
    mesa = antiga = vivo = null;
    if (atual && fonte) { atual = camada(); por(atual.getContext("2d"), fonte); }
    andar();
  }
  new ResizeObserver(medir).observe(tela);
  medir();

  return {
    animar(sim) { calmo = !sim; antiga = null; andar(); },
    // a imagem que o servidor está olhando
    async foto(endereco) {
      if (carregando || fechando) return;
      carregando = true;
      const img = new Image();
      img.src = endereco;
      try { await img.decode(); } catch { return; } finally { carregando = false; }
      const nova = camada();
      por(nova.getContext("2d"), fonte = img);
      vivo = null;
      trocar(nova);
    },
    // um quadro que acabou de passar pela placa de vídeo daqui, com os lugares [quadro, x, y] (0 a 1) em que a bola apareceu desde o anterior
    vista(img, n, lugares) {
      rastro = [...rastro, ...lugares].filter(p => n - p[0] < 16);
      if (document.hidden || fechando) return img.close();
      const primeira = !vivo;
      vivo = vivo || camada();
      const d = vivo.getContext("2d"), l = por(d, img), aqui = ([m, x, y]) => [l.x + x * l.w, l.y + y * l.h, OURO, m];
      if (fonte && fonte.close) fonte.close();
      fonte = img;
      let trecho = [];
      for (const p of rastro.map(aqui)) {                               // pulou longe ou sumiu por muito tempo: é outra bola, ou outro golpe
        const a = trecho.at(-1);
        if (a && (p[3] - a[3] > 4 || Math.hypot(p[0] - a[0], p[1] - a[1]) > l.w * .16 * (p[3] - a[3]))) trecho = [];
        trecho.push(p);
      }
      const b = trecho.at(-1);                                          // três vezes seguidas num caminho que faz sentido; antes disso pode ser qualquer coisa branca
      if (trecho.length > 2) risco(trecho, l.w * .011, d);
      if (trecho.length > 2 && n - b[3] < 4) { d.strokeStyle = `rgb(${OURO})`; d.lineWidth = Math.max(2, l.w * .0042); d.beginPath(); d.arc(b[0], b[1], l.w * .014, 0, 7); d.stroke(); }
      if (primeira) trocar(vivo); else { atual = vivo; andar(); }
    },
    fechar: () => calmo || document.hidden ? Promise.resolve() : new Promise(pronto => { fechando = {desde: performance.now(), pronto}; andar(); setTimeout(pronto, 1500); }),
  };
}
