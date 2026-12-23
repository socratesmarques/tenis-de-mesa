// O modelo da bola feito direto na placa de vídeo (WebGPU), sem biblioteca. É a mesma rede do bola_leve.onnx, com os mesmos pesos.
// Quase todo o trabalho dela são filtros 3x3. Aqui eles saem pelo método de Winograd, F(4x4, 3x3): blocos de 4x4 pixels viram 36
// números em que o filtro é uma multiplicação só, e com isso são 4 vezes menos multiplicações para chegar no mesmo valor.
// Quem usa confere o resultado com a conta conhecida; se não bater, ou se a placa não der conta, o bola.js volta ao onnxruntime-web.
export const L = 512, A = 288, N = 4;
const PLANO = L * A, R = Math.SQRT2;

// [nome, entrada, saída, canais que entram, canais que saem, reduz a imagem quantas vezes, imagem ao lado (a que vem de antes, já no tamanho certo)]
// Com imagem ao lado, a entrada é ampliada 2 vezes, repetindo cada pixel, e as duas são empilhadas. "junta" fica com o maior de cada 2x2.
const REDE = [
  ["filtro", "quadros", "f1", 16, 64, 1], ["filtro", "f1", "f2", 64, 64, 1], ["junta", "f2", "h0", 64, 64, 2],
  ["filtro", "h0", "h1", 64, 128, 2], ["filtro", "h1", "h2", 128, 128, 2], ["junta", "h2", "q0", 128, 128, 4],
  ["filtro", "q0", "q1", 128, 256, 4], ["filtro", "q1", "q2", 256, 256, 4], ["filtro", "q2", "q1", 256, 256, 4], ["junta", "q1", "e0", 256, 256, 8],
  ["filtro", "e0", "e1", 256, 512, 8], ["filtro", "e1", "e2", 512, 512, 8], ["filtro", "e2", "e1", 512, 512, 8],
  ["filtro", "e1", "q2", 512, 256, 4, "q1", 256], ["filtro", "q2", "q3", 256, 256, 4], ["filtro", "q3", "q2", 256, 256, 4],
  ["filtro", "q2", "h1", 256, 128, 2, "h2", 128], ["filtro", "h1", "h3", 128, 128, 2],
  ["filtro", "h3", "f1", 128, 64, 1, "f2", 64], ["filtro", "f1", "f3", 64, 64, 1],
];

// As matrizes do método, com raiz de 2 para errar menos no arredondamento (as mesmas do ncnn).
const G = [[1, 0, 0], [-2 / 3, -R / 3, -1 / 3], [-2 / 3, R / 3, -1 / 3], [1 / 6, R / 6, 1 / 3], [1 / 6, -R / 6, 1 / 3], [0, 0, 1]];
const IDA = (d, a) => `{let p = ${a(4)} - 2.0 * ${a(2)}; let q = ${R} * (${a(1)} - 0.5 * ${a(3)}); let u = ${a(4)} - 0.5 * ${a(2)}; let w = ${R} * (0.5 * ${a(1)} - ${a(3)});
  let z = ${a(0)} - 2.5 * ${a(2)} + ${a(4)}; let f = ${a(1)} - 2.5 * ${a(3)} + ${a(5)};
  ${d(0)} = z; ${d(1)} = p - q; ${d(2)} = p + q; ${d(3)} = u - w; ${d(4)} = u + w; ${d(5)} = f;}`;
const VOLTA = (d, m) => `{let s1 = ${m(1)} + ${m(2)}; let d1 = ${m(1)} - ${m(2)}; let s2 = ${m(3)} + ${m(4)}; let d2 = ${m(3)} - ${m(4)};
  ${d(0)} = ${m(0)} + s1 + s2; ${d(1)} = ${R / 2} * d1 + ${R} * d2; ${d(2)} = 0.5 * s1 + 2.0 * s2; ${d(3)} = ${R / 4} * d1 + ${2 * R} * d2 + ${m(5)};}`;
const seis = [0, 1, 2, 3, 4, 5], ate = n => [...Array(n).keys()];

// Imagens: grupos de 4 canais, um depois do outro, cada um com a imagem inteira. Blocos: 36 números, para cada um os blocos de
// `JUNTOS` em `JUNTOS`, e em cada grupo todos os canais seguidos, na ordem em que a multiplicação lê.
const JUNTOS = 4;
// Medido numa RX 6600: cada chamada faz 4 blocos por 8 canais, em grupos de 8x8, e a imagem vai em faixas, para os blocos caberem na
// memória rápida da placa. Mudar isto só muda a velocidade.
const FILTROS = 2, GRUPO = 8, FAIXAS = {1: 8, 2: 4, 4: 2, 8: 1}, POR_VEZ = 24;
const lugar = (canais, blocos) => `fn lugar(k: u32, t: u32, c: u32) -> u32 { return ((k * ${blocos / JUNTOS}u + t / ${JUNTOS}u) * ${canais}u + c) * ${JUNTOS}u + t % ${JUNTOS}u; }`;

function idaDosBlocos({ci, cl, H, W, faixas}) {          // imagem -> blocos
  const tx = W / 4, ty = H / 4 / faixas, amplia = cl ? 1 : 0, h = H >> amplia, w = W >> amplia, grupos = (ci + cl) / 4;
  return `@group(0) @binding(0) var<storage, read> ent: array<vec4f>; @group(0) @binding(1) var<storage, read_write> sai: array<vec4f>;
@group(0) @binding(2) var<uniform> faixa: vec4u; ${cl ? "@group(0) @binding(3) var<storage, read> lado: array<vec4f>;" : ""}
${lugar(grupos, tx * ty)}
fn ler(c: u32, y: i32, x: i32) -> vec4f {
  if (y < 0 || x < 0 || y >= ${H} || x >= ${W}) { return vec4f(0.0); }
  ${cl ? `if (c >= ${ci / 4}u) { return lado[((c - ${ci / 4}u) * ${H}u + u32(y)) * ${W}u + u32(x)]; }` : ""}
  return ent[(c * ${h}u + (u32(y) >> ${amplia}u)) * ${w}u + (u32(x) >> ${amplia}u)];
}
@compute @workgroup_size(16, 4) fn main(@builtin(global_invocation_id) g: vec3u) {
  let t = g.x; let c = g.y; if (t >= ${tx * ty}u || c >= ${grupos}u) { return; }
  let y = i32((t / ${tx}u + faixa.x * ${ty}u) * 4u) - 1; let x = i32((t % ${tx}u) * 4u) - 1;
  ${seis.map(i => seis.map(j => `var a${i}${j} = ler(c, y + ${i}, x + ${j});`).join(" ")).join("\n  ")}
  ${seis.map(i => IDA(k => `a${i}${k}`, k => `a${i}${k}`)).join("\n  ")}
  ${seis.map(j => IDA(k => `a${k}${j}`, k => `a${k}${j}`)).join("\n  ")}
  ${seis.map(i => seis.map(j => `sai[lugar(${i * 6 + j}u, t, c)] = a${i}${j};`).join(" ")).join("\n  ")}
}`;
}

function multiplicar({ci, cl, co, H, W, faixas}) {       // blocos x filtros -> blocos
  const blocos = H * W / 16 / faixas, gi = (ci + cl) / 4, go = co / 4, n = FILTROS, ms = ate(JUNTOS), ns = ate(n);
  return `@group(0) @binding(0) var<storage, read> ent: array<vec4f>; @group(0) @binding(1) var<storage, read_write> sai: array<vec4f>;
@group(0) @binding(2) var<storage, read> peso: array<mat4x4f>;
@compute @workgroup_size(${GRUPO}, ${GRUPO}) fn main(@builtin(global_invocation_id) g: vec3u) {
  if (g.x >= ${blocos / JUNTOS}u || g.y >= ${go / n}u) { return; }
  var e = (g.z * ${blocos / JUNTOS}u + g.x) * ${gi * JUNTOS}u; var p = (g.z * ${go / n}u + g.y) * ${gi * n}u;
  ${ns.map(b => ms.map(m => `var s${b}${m} = vec4f(0.0);`).join(" ")).join("\n  ")}
  for (var c = 0u; c < ${gi}u; c++) {
    ${ms.map(m => `let v${m} = ent[e + ${m}u];`).join(" ")}
    ${ns.map(b => `{ let w = peso[p + ${b}u]; ${ms.map(m => `s${b}${m} += w * v${m};`).join(" ")} }`).join("\n    ")}
    e += ${JUNTOS}u; p += ${n}u;
  }
  let o = ((g.z * ${blocos / JUNTOS}u + g.x) * ${go}u + g.y * ${n}u) * ${JUNTOS}u;
  ${ns.map(b => ms.map(m => `sai[o + ${b * JUNTOS + m}u] = s${b}${m};`).join(" ")).join("\n  ")}
}`;
}

function voltaDosBlocos({co, H, W, faixas}) {             // blocos -> imagem, com a soma final e sem os negativos
  const tx = W / 4, ty = H / 4 / faixas, qs = ate(4);
  return `@group(0) @binding(0) var<storage, read> ent: array<vec4f>; @group(0) @binding(1) var<storage, read_write> sai: array<vec4f>;
@group(0) @binding(2) var<uniform> faixa: vec4u; @group(0) @binding(3) var<storage, read> soma: array<vec4f>;
${lugar(co / 4, tx * ty)}
@compute @workgroup_size(16, 4) fn main(@builtin(global_invocation_id) g: vec3u) {
  let t = g.x; let c = g.y; if (t >= ${tx * ty}u || c >= ${co / 4}u) { return; }
  ${seis.map(i => seis.map(j => `let m${i}${j} = ent[lugar(${i * 6 + j}u, t, c)];`).join(" ")).join("\n  ")}
  ${seis.map(i => qs.map(j => `var b${i}${j}: vec4f;`).join(" ")).join(" ")}
  ${qs.map(i => qs.map(j => `var r${i}${j}: vec4f;`).join(" ")).join(" ")}
  ${seis.map(i => VOLTA(j => `b${i}${j}`, k => `m${i}${k}`)).join("\n  ")}
  ${qs.map(j => VOLTA(i => `r${i}${j}`, k => `b${k}${j}`)).join("\n  ")}
  let s = soma[c]; let o = (c * ${H}u + (t / ${tx}u + faixa.x * ${ty}u) * 4u) * ${W}u + (t % ${tx}u) * 4u;
  ${qs.map(i => qs.map(j => `sai[o + ${i * W + j}u] = max(r${i}${j} + s, vec4f(0.0));`).join(" ")).join("\n  ")}
}`;
}

const JUNTA = ({ci, H, W}) => `@group(0) @binding(0) var<storage, read> ent: array<vec4f>; @group(0) @binding(1) var<storage, read_write> sai: array<vec4f>;
@compute @workgroup_size(8, 8) fn main(@builtin(global_invocation_id) g: vec3u) {
  if (g.x >= ${W}u || g.y >= ${H}u || g.z >= ${ci / 4}u) { return; }
  let i = (g.z * ${2 * H}u + g.y * 2u) * ${2 * W}u + g.x * 2u;
  sai[(g.z * ${H}u + g.y) * ${W}u + g.x] = max(max(ent[i], ent[i + 1u]), max(ent[i + ${2 * W}u], ent[i + ${2 * W + 1}u]));
}`;

// O fundo e os 4 últimos quadros, guardados como vieram (um byte por cor), viram 15 canais de 0 a 1: azul, verde e vermelho de cada um.
// A tabela tem o valor de cada byte já dividido por 255, igual ao que o modelo recebia antes.
const ENTRADA = `@group(0) @binding(0) var<storage, read> px: array<u32>; @group(0) @binding(1) var<storage, read_write> sai: array<vec4f>;
@group(0) @binding(2) var<uniform> faixa: vec4u; @group(0) @binding(3) var<storage, read> tabela: array<f32>;
fn cor(i: u32, canal: u32) -> f32 {
  let k = canal / 3u; if (k > ${N}u) { return 0.0; }
  let onde = select(1u + (faixa.x + k - 1u) % ${N}u, 0u, k == 0u);
  return tabela[(px[onde * ${PLANO}u + i] >> (16u - 8u * (canal % 3u))) & 255u];
}
@compute @workgroup_size(64) fn main(@builtin(global_invocation_id) g: vec3u) {
  let i = g.y * 16384u + g.x; if (i >= ${PLANO}u) { return; }
  for (var c = 0u; c < 4u; c++) { sai[c * ${PLANO}u + i] = vec4f(cor(i, 4u * c), cor(i, 4u * c + 1u), cor(i, 4u * c + 2u), cor(i, 4u * c + 3u)); }
}`;

// Dos 4 mapas do modelo só o último presta: os outros nem são calculados.
const MAPA = `@group(0) @binding(0) var<storage, read> ent: array<vec4f>; @group(0) @binding(1) var<storage, read_write> sai: array<f32>;
@group(0) @binding(2) var<storage, read> peso: array<vec4f, 17>;
@compute @workgroup_size(64) fn main(@builtin(global_invocation_id) g: vec3u) {
  let i = g.y * 16384u + g.x; if (i >= ${PLANO}u) { return; }
  var s = peso[16].x; for (var c = 0u; c < 16u; c++) { s += dot(peso[c], ent[c * ${PLANO}u + i]); }
  sai[i] = 1.0 / (1.0 + exp(-s));
}`;

// Os números do arquivo vêm em 16 bits, como no modelo original. A conta toda é em 32.
function de16(u) {
  const f = new Float32Array(u.length);
  for (let i = 0; i < u.length; i++) {
    const v = u[i], e = (v >> 10) & 31, m = v & 1023;
    f[i] = (v & 32768 ? -1 : 1) * (e ? 2 ** (e - 25) * (1024 + m) : 2 ** -24 * m);
  }
  return f;
}

// Cada filtro 3x3 já transformado nos seus 36 números, em matrizes de 4 canais que entram por 4 que saem.
function transformar(w, entram, ci, co) {
  const n = FILTROS, gi = ci / 4, go = co / 4, saida = new Float32Array(36 * ci * co), meio = new Float64Array(18);
  for (let o = 0; o < co; o++) for (let c = 0; c < entram; c++) {
    const de = (o * entram + c) * 9, bloco = o >> 2, dentro = (c & 3) * 4 + (o & 3);
    for (let i = 0; i < 6; i++) for (let j = 0; j < 3; j++) meio[i * 3 + j] = G[i][0] * w[de + j] + G[i][1] * w[de + 3 + j] + G[i][2] * w[de + 6 + j];
    for (let i = 0; i < 6; i++) for (let j = 0; j < 6; j++) {
      const mat = (((i * 6 + j) * (go / n) + Math.floor(bloco / n)) * gi + (c >> 2)) * n + bloco % n;
      saida[mat * 16 + dentro] = meio[i * 3] * G[j][0] + meio[i * 3 + 1] * G[j][1] + meio[i * 3 + 2] * G[j][2];
    }
  }
  return saida;
}

// `pesos`: o bola_pesos.bin, os filtros na ordem da REDE e o do mapa no fim; de cada um, os pesos em 16 bits e as somas em 32.
export async function abrirPlaca(pesos) {
  const adaptador = await navigator.gpu.requestAdapter({powerPreference: "high-performance"});
  const placa = await adaptador.requestDevice();
  try { return await montar(placa, pesos); } catch (x) { placa.destroy(); throw x; }
}

async function montar(placa, pesos) {
  let parou = null;
  placa.lost.then(x => { parou = x.message || "sem explicação"; });
  placa.pushErrorScope("validation"); placa.pushErrorScope("out-of-memory");
  const USO = GPUBufferUsage, cria = (tam, uso) => placa.createBuffer({size: Math.ceil(tam / 16) * 16, usage: uso});
  const cheio = (dados, uso = USO.STORAGE) => { const b = cria(dados.byteLength, uso | USO.COPY_DST); placa.queue.writeBuffer(b, 0, dados); return b; };
  let onde = 0;
  const pega16 = n => { const v = de16(new Uint16Array(pesos.slice(onde, onde + 2 * n))); onde += 2 * n; return v; };
  const pega32 = n => { const v = new Float32Array(pesos.slice(onde, onde + 4 * n)); onde += 4 * n; return v; };

  const numeros = ate(8).map(i => cheio(new Uint32Array([i, 0, 0, 0]), USO.UNIFORM)), imagens = {}, passos = [], prontos = new Map();
  const quadros = cria(PLANO * 4 * (N + 1), USO.STORAGE | USO.COPY_DST), vez = cheio(new Uint32Array(4), USO.UNIFORM);
  const tabela = cria(1024, USO.STORAGE | USO.COPY_DST);
  const programa = codigo => {
    if (!prontos.has(codigo)) {
      prontos.set(codigo, placa.createComputePipelineAsync({layout: "auto", compute: {module: placa.createShaderModule({code: codigo}), entryPoint: "main"}}));
      prontos.get(codigo).catch(() => {});               // quem reclama é o await lá embaixo
    }
    return prontos.get(codigo);
  };
  const passo = (codigo, buffers, vezes) => passos.push({vezes, buffers, programa: programa(codigo)});
  const imagem = (nome, canais, H, W) => imagens[nome] ??= cria(canais * H * W * 4, USO.STORAGE);

  // os blocos de uma camada só servem até a próxima: todas usam os mesmos dois lugares. Por faixas da imagem, cabem na memória rápida
  const planos = REDE.filter(c => c[0] === "filtro").map(([, , , ci, co, d, , cl = 0]) => ({ci, cl, co, H: A / d, W: L / d, faixas: FAIXAS[d]}));
  const porBloco = p => p.H * p.W / 16 / p.faixas * 36 * 4;
  const antes = cria(Math.max(...planos.map(p => porBloco(p) * (p.ci + p.cl))), USO.STORAGE), depois = cria(Math.max(...planos.map(p => porBloco(p) * p.co)), USO.STORAGE);

  passo(ENTRADA, [quadros, imagem("quadros", 16, A, L), vez, tabela], [256, 9, 1]);
  let qual = 0;
  for (const [tipo, de, para, ci, co, d, ladoNome, ladoCanais = 0] of REDE) {
    const H = A / d, W = L / d;
    if (tipo === "junta") { passo(JUNTA({ci, H, W}), [imagens[de], imagem(para, co, H, W)], [W / 8, Math.ceil(H / 8), ci / 4]); continue; }
    const p = planos[qual++], entram = de === "quadros" ? 15 : ci + ladoCanais, total = ci + ladoCanais;
    const w = cheio(transformar(pega16(entram * co * 9), entram, total, co)), soma = cheio(pega32(co));
    const saida = imagem(para, co, H, W), blocos = H * W / 16 / p.faixas;
    for (let f = 0; f < p.faixas; f++) {
      passo(idaDosBlocos(p), [imagens[de], antes, numeros[f], ...(ladoNome ? [imagens[ladoNome]] : [])], [Math.ceil(blocos / 16), Math.ceil(total / 16), 1]);
      passo(multiplicar(p), [antes, depois, w], [Math.ceil(blocos / JUNTOS / GRUPO), Math.ceil(co / 4 / FILTROS / GRUPO), 36]);
      passo(voltaDosBlocos(p), [depois, saida, numeros[f], soma], [Math.ceil(blocos / 16), Math.ceil(co / 16), 1]);
    }
  }
  const fim = new Float32Array(68), wm = pega16(256), sm = pega32(4);
  fim.set(wm.subarray(192)); fim[64] = sm[3];
  const mapa = cria(PLANO * 4, USO.STORAGE | USO.COPY_SRC);
  passo(MAPA, [imagens.f3, mapa, cheio(fim)], [256, 9, 1]);
  if (onde !== pesos.byteLength) throw new Error("os pesos do modelo não conferem");

  for (const p of passos) {
    p.programa = await p.programa;
    p.grupo = placa.createBindGroup({layout: p.programa.getBindGroupLayout(0), entries: p.buffers.map((buffer, binding) => ({binding, resource: {buffer}}))});
  }
  const erro = await placa.popErrorScope() || await placa.popErrorScope();
  if (erro) throw new Error("a placa não aceitou o modelo: " + erro.message);

  const livres = ate(3).map(() => cria(PLANO * 4, USO.MAP_READ | USO.COPY_DST));
  let proximo = 0;                                       // o lugar do quadro que vai entrar, que é também o do mais antigo

  return {
    juntas: 2,
    // quanto vale cada byte de cor
    tabela: valores => placa.queue.writeBuffer(tabela, 0, valores),
    // as imagens chegam como o navegador as dá: vermelho, verde, azul e transparência, um byte cada
    fundo: rgba => placa.queue.writeBuffer(quadros, 0, rgba),
    entra(rgba) { placa.queue.writeBuffer(quadros, (1 + proximo) * PLANO * 4, rgba); proximo = (proximo + 1) % N; },
    async calcular() {
      placa.queue.writeBuffer(vez, 0, new Uint32Array([proximo, 0, 0, 0]));
      const volta = livres.pop();
      // em pedaços: numa placa fraca, um pedido único e longo travaria a tela do computador
      for (let i = 0; i < passos.length; i += POR_VEZ) {
        const c = placa.createCommandEncoder(), etapa = c.beginComputePass();
        for (const p of passos.slice(i, i + POR_VEZ)) { etapa.setPipeline(p.programa); etapa.setBindGroup(0, p.grupo); etapa.dispatchWorkgroups(...p.vezes); }
        etapa.end();
        if (i + POR_VEZ >= passos.length) c.copyBufferToBuffer(mapa, 0, volta, 0, PLANO * 4);
        placa.queue.submit([c.finish()]);
      }
      try { await volta.mapAsync(GPUMapMode.READ); } catch (x) { parou ??= x.message; }
      if (parou) throw Object.assign(new Error("a placa parou: " + parou), {daPlaca: true});
      const pronto = new Float32Array(volta.getMappedRange().slice(0));
      volta.unmap(); livres.push(volta);
      return pronto;
    },
    fechar: () => placa.destroy(),
  };
}
