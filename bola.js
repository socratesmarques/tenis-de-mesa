// Segue a bola no computador de quem está usando a página (roda num Worker).
// Mesmas contas do tracknet.py: fundo + 4 quadros entram, sai um mapa de calor da bola.
const L = 512, A = 288, N = 4, PLANO = L * A, QUADRO = PLANO * 3;
const codigo = new URL(self.location).searchParams.get("c") || "";
const url = (rota, extra = {}) => rota + "?" + new URLSearchParams({...extra, c: codigo});

// Quem faz a conta: o motor próprio (placa.js), umas 3 vezes mais rápido, ou a biblioteca onnxruntime-web, se ele não servir para esta
// placa. Os dois são usados do mesmo jeito: `entra` põe um quadro na janela dos 4 últimos e `calcular` devolve o mapa de calor.
// `juntas`: quantas contas a placa pode ter na fila. Com duas, ela não fica parada enquanto o próximo quadro é preparado.
async function abrirMotor(direto) {
  // sem acesso à placa, a conta aqui levaria mais de 10 s por quadro: melhor deixar com o servidor
  if (!navigator.gpu || !await navigator.gpu.requestAdapter() || typeof VideoDecoder === "undefined") throw new Error("sem placa");
  if (direto) try {
    const {abrirPlaca} = await import("./placa.js");
    return await conferir(await abrirPlaca(await (await pedir(url("pesos"))).arrayBuffer()), 0.002);
  } catch (x) { console.warn("Vou usar a biblioteca.", x); }
  return conferir(await abrirBiblioteca(), 0.03);
}
const NORMAL = Float32Array.from({length: 256}, (_, i) => i / 255);

// Há placas e versões em que a conta sai errada sem avisar: compara com um resultado conhecido.
async function conferir(motor, tolera) {
  const prova = await (await pedir(url("prova"))).json(), valores = NORMAL.slice();
  valores[1] = 0.25; valores[2] = 0.35;                    // a mesma cena de navegador.py: fundo com faixas e uma bola clara andando
  motor.tabela(valores);
  for (let k = 0; k <= N; k++) {
    const cena = new Uint8ClampedArray(PLANO * 4);
    for (let y = 0; y < A; y++) for (let x = 0; x < L; x++) {
      const bola = k && (x - 200 - 14 * (k - 1)) ** 2 + (y - 150 + 5 * (k - 1)) ** 2 <= 16;
      cena.fill(bola ? 255 : ((x >> 5) + (y >> 5)) % 2 ? 2 : 1, (y * L + x) * 4, (y * L + x) * 4 + 4);
    }
    if (k) motor.entra(cena); else motor.fundo(cena);
  }
  const mapa = await motor.calcular(), erro = Math.max(...prova.pontos.map((p, i) => Math.abs(mapa[p] - prova.saida[i])));
  motor.tabela(NORMAL);
  if (erro < tolera) return motor;
  motor.fechar();
  throw new Error("a placa errou a conta de conferência: " + erro.toFixed(4));
}
async function pedir(u) {
  const r = await fetch(u);
  if (!r.ok) throw new Error("não consegui baixar " + u.split("?")[0]);
  return r;
}

async function abrirBiblioteca() {
  const ort = await import("./ort/ort.webgpu.min.mjs");
  ort.env.wasm.wasmPaths = new URL("./ort/", self.location).href;
  ort.env.wasm.numThreads = 1;
  const modelo = new Uint8Array(await (await pedir(url("modelo", {v: "leve"}))).arrayBuffer());
  const sessao = await ort.InferenceSession.create(modelo, {executionProviders: ["webgpu"]});
  // duas entradas: enquanto a placa faz a conta com uma, o próximo quadro é preparado na outra
  const entradas = [0, 1].map(() => new Float32Array(QUADRO * (N + 1)));
  let vez = 0, valores = NORMAL;
  // azul, verde e vermelho em planos separados, de 0 a 1, como o modelo aprendeu
  const planos = (rgba, destino) => {
    for (let i = 0, p = 0; i < PLANO; i++, p += 4) {
      destino[i] = valores[rgba[p + 2]]; destino[i + PLANO] = valores[rgba[p + 1]]; destino[i + 2 * PLANO] = valores[rgba[p]];
    }
  };
  return {
    juntas: 1,
    tabela(v) { valores = v; },
    fundo(rgba) { for (const e of entradas) planos(rgba, e.subarray(0, QUADRO)); },
    entra(rgba) {
      const antes = entradas[vez], agora = entradas[vez = 1 - vez];
      agora.set(antes.subarray(QUADRO * 2), QUADRO);
      planos(rgba, agora.subarray(QUADRO * N));
    },
    async calcular() {
      const saida = await sessao.run({x: new ort.Tensor("float32", entradas[vez], [1, 3 * (N + 1), A, L])});
      const mapa = (await saida.y.getData()).slice((N - 1) * PLANO, N * PLANO);
      saida.y.dispose();
      return mapa;
    },
    fechar: () => sessao.release(),
  };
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

async function seguir(id, direto) {
  const info = await (await pedir(url("bola_info", {id}))).json();
  const motor = await abrirMotor(direto);
  const cru = new Uint8Array(await (await pedir(url("bola_fundo", {id}))).arrayBuffer()), fundo = new Uint8ClampedArray(PLANO * 4);
  for (let i = 0; i < PLANO; i++) for (let k = 0; k < 3; k++) fundo[i * 4 + k] = cru[i * 3 + 2 - k];
  motor.fundo(fundo);

  const prontos = [];
  let falha = null, avisar = () => {};
  const decod = new VideoDecoder({output: q => { prontos.push(q); avisar(); }, error: e => { falha = e; avisar(); }});
  decod.configure({codec: "avc1.64001F", optimizeForLatency: true});
  const tela = new OffscreenCanvas(L, A), g = tela.getContext("2d", {willReadFrequently: true});
  const posicoes = {}, candidatas = {}, naPlaca = [], inicio = performance.now();
  let novas = {}, novasCandidatas = {}, lidos = 0, lugares = [], mostrei = 0;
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
    const px = g.getImageData(0, 0, L, A).data;
    for (let k = i === Math.max(0, feito - N) ? N : 1; k; k--) motor.entra(px);       // o primeiro enche a janela sozinho
    if (i < feito) return;                                     // só enche a janela de 4 quadros
    const mostrar = performance.now() - mostrei > 60;          // umas 15 vezes por segundo a página mostra o que está passando aqui
    if (mostrar) mostrei = performance.now();
    const imagem = mostrar ? createImageBitmap(tela) : null, anterior = naPlaca.length === motor.juntas ? naPlaca.shift() : null;
    const mapa = anterior && await anterior.mapa, conta = motor.calcular();
    conta.catch(() => {});                                     // se falhar, quem reclama é o await de cima, daqui a pouco
    naPlaca.push({i, imagem, mapa: conta});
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
  for (const p of naPlaca) await contar(p, await p.mapa);
  if (lidos !== info.quadros) throw new Error(`li ${lidos} de ${info.quadros} quadros`);
  const r = await fetch(url("bola", {id}), {method: "POST", headers: {"X-Rali": "1"}, body: JSON.stringify({posicoes, candidatas})});
  if (!r.ok) throw new Error("não consegui entregar o resultado");
  postMessage({tipo: "pronto", segundos: (performance.now() - inicio) / 1000});
}
// se a placa parar no meio, continua com a biblioteca de onde estava guardado
onmessage = e => seguir(e.data, true).catch(x => { if (!x.daPlaca) throw x; return seguir(e.data, false); })
  .catch(x => postMessage({tipo: "erro", texto: String(x && x.message || x)}));
