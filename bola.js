// Segue a bola no computador de quem está usando a página (roda num Worker).
// Mesmas contas do tracknet.py: fundo + 4 quadros entram, sai um mapa de calor da bola.
const L = 512, A = 288, N = 4, PLANO = L * A, QUADRO = PLANO * 3;
const codigo = new URL(self.location).searchParams.get("c") || "";
const url = (rota, extra = {}) => rota + "?" + new URLSearchParams({...extra, c: codigo});

async function abrirModelo() {
  // sem acesso à placa, a conta aqui levaria mais de 10 s por quadro: melhor deixar com o servidor
  if (!navigator.gpu || !await navigator.gpu.requestAdapter() || typeof VideoDecoder === "undefined") throw new Error("sem placa");
  const ort = await import("./ort/ort.webgpu.min.mjs");
  ort.env.wasm.wasmPaths = new URL("./ort/", self.location).href;
  ort.env.wasm.numThreads = 1;
  const modelo = new Uint8Array(await (await pedir(url("modelo", {v: "leve"}))).arrayBuffer());
  const sessao = await ort.InferenceSession.create(modelo, {executionProviders: ["webgpu"]});
  // há placas e versões em que a conta sai errada sem avisar: compara com um resultado conhecido
  const prova = await (await pedir(url("prova"))).json();
  const cena = new Float32Array(QUADRO * (N + 1));       // a mesma cena de navegador.py
  for (let k = 0; k <= N; k++) for (let y = 0; y < A; y++) for (let x = 0; x < L; x++) {
    const bola = k && (x - 200 - 14 * (k - 1)) ** 2 + (y - 150 + 5 * (k - 1)) ** 2 <= 16;
    const v = bola ? 1 : ((x >> 5) + (y >> 5)) % 2 ? 0.35 : 0.25;
    for (let c = 0; c < 3; c++) cena[k * QUADRO + c * PLANO + y * L + x] = v;
  }
  const mapa = await calcular(ort, sessao, cena);
  const erro = Math.max(...prova.pontos.map((p, i) => Math.abs(mapa[p] - prova.saida[i])));
  if (!(erro < 0.03)) throw new Error("a placa errou a conta de conferência: " + erro.toFixed(3));
  return {ort, sessao};
}
async function pedir(u) {
  const r = await fetch(u);
  if (!r.ok) throw new Error("não consegui baixar " + u.split("?")[0]);
  return r;
}
async function calcular(ort, sessao, dados) {
  const saida = await sessao.run({x: new ort.Tensor("float32", dados, [1, 3 * (N + 1), A, L])});
  const mapa = (await saida.y.getData()).slice((N - 1) * PLANO, N * PLANO);
  saida.y.dispose();
  return mapa;
}

// A maior mancha do mapa de calor é a bola.
const pilha = new Int32Array(PLANO), visto = new Uint8Array(PLANO);
function acharBola(mapa) {
  visto.fill(0);
  let melhor = null, area = 0;
  for (let i = 0; i < PLANO; i++) {
    if (visto[i] || mapa[i] <= 0.5) continue;
    let topo = 0, x1 = L, x2 = 0, y1 = A, y2 = 0;
    pilha[topo++] = i; visto[i] = 1;
    while (topo) {
      const p = pilha[--topo], x = p % L, y = (p - x) / L;
      if (x < x1) x1 = x; if (x > x2) x2 = x; if (y < y1) y1 = y; if (y > y2) y2 = y;
      for (let b = Math.max(0, y - 1); b <= Math.min(A - 1, y + 1); b++)
        for (let a = Math.max(0, x - 1); a <= Math.min(L - 1, x + 1); a++) {
          const v = b * L + a;
          if (!visto[v] && mapa[v] > 0.5) { visto[v] = 1; pilha[topo++] = v; }
        }
    }
    const l = x2 - x1 + 1, h = y2 - y1 + 1;
    if (l * h > area) { area = l * h; melhor = [x1 + l / 2, y1 + h / 2]; }
  }
  return melhor;
}

// Todas as manchas do mapa, mesmo as fracas: [x, y, pico, tamanho]. Com outras mesas em volta a maior pode não ser a
// nossa bola; quem escolhe é o trajeto.py, olhando o caminho inteiro. O centro é ponderado, mais fino que um pixel do mapa.
const FRACA = 0.15, MAXIMO = 8;
function manchas(mapa) {
  visto.fill(0);
  const achadas = [];
  for (let i = 0; i < PLANO; i++) {
    if (visto[i] || mapa[i] <= FRACA) continue;
    let topo = 0, soma = 0, sx = 0, sy = 0, pico = 0, area = 0;
    pilha[topo++] = i; visto[i] = 1;
    while (topo) {
      const p = pilha[--topo], x = p % L, y = (p - x) / L, m = mapa[p];
      soma += m; sx += m * x; sy += m * y; area++;
      if (m > pico) pico = m;
      for (let b = Math.max(0, y - 1); b <= Math.min(A - 1, y + 1); b++)
        for (let a = Math.max(0, x - 1); a <= Math.min(L - 1, x + 1); a++) {
          const v = b * L + a;
          if (!visto[v] && mapa[v] > FRACA) { visto[v] = 1; pilha[topo++] = v; }
        }
    }
    achadas.push([sx / soma + 0.5, sy / soma + 0.5, pico, area]);
  }
  return achadas.sort((a, b) => b[2] - a[2]).slice(0, MAXIMO);
}

// Azul, verde e vermelho em planos separados, de 0 a 1, como o modelo aprendeu.
function planos(rgba, destino) {
  for (let i = 0, p = 0; i < PLANO; i++, p += 4) {
    destino[i] = rgba[p + 2] / 255; destino[i + PLANO] = rgba[p + 1] / 255; destino[i + 2 * PLANO] = rgba[p] / 255;
  }
  return destino;
}

// Separa o H.264 cru em quadros: cada um começa com a marca 00 00 01 09.
async function* quadrosH264(corpo) {
  const leitor = corpo.getReader();
  let resto = new Uint8Array(0), de = 4;
  const marca = (b, i) => b[i] === 0 && b[i + 1] === 0 && b[i + 2] === 1 && (b[i + 3] & 31) === 9;
  while (true) {
    const {done, value} = await leitor.read();
    if (done) { if (resto.length) yield resto; return; }
    const b = new Uint8Array(resto.length + value.length);
    b.set(resto); b.set(value, resto.length);
    let ini = 0;
    for (let i = de; i + 3 < b.length; i++) if (marca(b, i)) {
      const corte = b[i - 1] === 0 ? i - 1 : i;
      yield b.slice(ini, corte);
      ini = corte; i += 4;
    }
    resto = b.slice(ini);
    de = Math.max(4, resto.length - 3);
  }
}
const chave = b => { for (let i = 0; i + 3 < b.length; i++) if (b[i] === 0 && b[i + 1] === 0 && b[i + 2] === 1 && (b[i + 3] & 31) === 5) return true; return false; };

async function seguir(id) {
  const info = await (await pedir(url("bola_info", {id}))).json();
  const {ort, sessao} = await abrirModelo();
  const cru = new Uint8Array(await (await pedir(url("bola_fundo", {id}))).arrayBuffer());
  // duas entradas: enquanto a placa faz a conta com uma, o próximo quadro é preparado na outra
  const entradas = [0, 1].map(() => new Float32Array(QUADRO * (N + 1)));
  for (const e of entradas) for (let i = 0; i < PLANO; i++) for (let k = 0; k < 3; k++) e[k * PLANO + i] = cru[i * 3 + k] / 255;

  const prontos = [];
  let falha = null, avisar = () => {};
  const decod = new VideoDecoder({output: q => { prontos.push(q); avisar(); }, error: e => { falha = e; avisar(); }});
  decod.configure({codec: "avc1.64001F", optimizeForLatency: true});
  const tela = new OffscreenCanvas(L, A), g = tela.getContext("2d", {willReadFrequently: true});
  const posicoes = {}, candidatas = {}, inicio = performance.now();
  let novas = {}, novasCandidatas = {}, lidos = 0, naPlaca = null, lugares = [], mostrei = 0;
  // partida longa: a cada 300 quadros guarda no servidor; se a página fechou, recomeça dali com o mesmo resultado
  const antes = await fetch(url("bola_parcial", {id})).then(r => r.ok ? r.json() : null).catch(() => null);
  const feito = antes ? antes.feito : 0;
  if (antes) { Object.assign(posicoes, antes.posicoes); Object.assign(candidatas, antes.candidatas); }
  let salvo = feito, n = feito;                                // n: quantos já têm resultado
  const guardar = async () => {
    const r = await fetch(url("bola_parcial", {id}), {method: "POST", headers: {"X-Rali": "1"},
                          body: JSON.stringify({de: salvo, feito: n, posicoes: novas, candidatas: novasCandidatas})}).catch(() => null);
    if (r && r.ok) { salvo = n; novas = {}; novasCandidatas = {}; }                  // se falhou, vai junto na próxima vez
  };

  async function processar(q) {
    const i = lidos++;
    if (i < feito - N) return q.close();                       // já feito, e longe do ponto de retomada
    g.drawImage(q, 0, 0, L, A);
    q.close();
    const px = g.getImageData(0, 0, L, A).data, entrada = entradas[i % 2];
    if (i === Math.max(0, feito - N)) for (let k = 1; k <= N; k++) planos(px, entrada.subarray(QUADRO * k, QUADRO * (k + 1)));
    else {
      entrada.set(entradas[1 - i % 2].subarray(QUADRO * 2), QUADRO);
      planos(px, entrada.subarray(QUADRO * N));
    }
    if (i < feito) return;                                     // só enche a janela de 4 quadros
    const mostrar = performance.now() - mostrei > 60;          // umas 15 vezes por segundo a página mostra o que está passando aqui
    if (mostrar) mostrei = performance.now();
    const imagem = mostrar ? createImageBitmap(tela) : null, anterior = naPlaca, mapa = anterior && await anterior.mapa;
    naPlaca = {i, imagem, mapa: calcular(ort, sessao, entrada)};
    naPlaca.mapa.catch(() => {});                              // se falhar, quem reclama é o await de cima, no próximo quadro
    if (anterior) await contar(anterior, mapa);
  }
  async function contar({i, imagem}, mapa) {
    const bola = acharBola(mapa), todas = manchas(mapa);
    const naImagem = (x, y) => [+(x * info.largura / L).toFixed(2), +(y * info.altura / A).toFixed(2)];
    if (bola) posicoes[i] = novas[i] = naImagem(bola[0], bola[1]);
    if (todas.length) candidatas[i] = novasCandidatas[i] = todas.map(([x, y, pico, area]) => [...naImagem(x, y), +pico.toFixed(3), area]);
    if (bola) lugares.push([i, bola[0] / L, bola[1] / A]);
    if (imagem) {
      const pronta = await imagem;
      postMessage({tipo: "vista", imagem: pronta, quadro: i, lugares}, [pronta]);
      lugares = [];
    }
    n = i + 1;
    if (n % 5 === 0) postMessage({tipo: "progresso", feito: n, total: info.quadros});
    if (antes && n % 300 === 0) await guardar();
  }
  let t = 0;
  for await (const b of quadrosH264((await pedir(url("bola_video", {id}))).body)) {
    decod.decode(new EncodedVideoChunk({type: chave(b) ? "key" : "delta", timestamp: t++ * 33333, data: b}));
    while (!falha && (prontos.length || decod.decodeQueueSize > 8)) {      // poucos quadros na memória
      if (prontos.length) await processar(prontos.shift());
      else await new Promise(r => { avisar = r; });
    }
    if (falha) throw falha;
  }
  await decod.flush();
  while (prontos.length) await processar(prontos.shift());
  if (naPlaca) await contar(naPlaca, await naPlaca.mapa);
  if (lidos !== info.quadros) throw new Error(`li ${lidos} de ${info.quadros} quadros`);
  const r = await fetch(url("bola", {id}), {method: "POST", headers: {"X-Rali": "1"}, body: JSON.stringify({posicoes, candidatas})});
  if (!r.ok) throw new Error("não consegui entregar o resultado");
  postMessage({tipo: "pronto", segundos: (performance.now() - inicio) / 1000});
}
onmessage = e => seguir(e.data).catch(x => postMessage({tipo: "erro", texto: String(x && x.message || x)}));
