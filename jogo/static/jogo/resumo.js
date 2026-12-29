// SHA-256 de um bloco, em hexadecimal. O navegador só empresta a conta dele em https ou no próprio computador; no celular pelo Wi-Fi de casa
// (http) a conta é feita aqui, um pouco mais devagar e com o mesmo resultado.
const RAIZES = new Uint32Array(64), COMECO = new Uint32Array(8);
{
  let n = 0;
  const fracao = x => (x - Math.floor(x)) * 2 ** 32;           // os números da conta são pedaços das raízes dos primeiros primos
  for (let p = 2; n < 64; p++) {
    let primo = true;
    for (let d = 2; d * d <= p; d++) if (p % d === 0) { primo = false; break; }
    if (!primo) continue;
    if (n < 8) COMECO[n] = fracao(Math.sqrt(p));
    RAIZES[n++] = fracao(Math.cbrt(p));
  }
}
function resumirAqui(dados) {
  const h = COMECO.slice(), w = new Uint32Array(64), inteiros = dados.length >> 6 << 6;
  const passar = (b, i) => {
    for (let t = 0; t < 16; t++, i += 4) w[t] = b[i] << 24 | b[i + 1] << 16 | b[i + 2] << 8 | b[i + 3];
    for (let t = 16; t < 64; t++) {
      const x = w[t - 15], y = w[t - 2];
      w[t] = w[t - 16] + ((x >>> 7 | x << 25) ^ (x >>> 18 | x << 14) ^ x >>> 3) + w[t - 7] + ((y >>> 17 | y << 15) ^ (y >>> 19 | y << 13) ^ y >>> 10);
    }
    let a = h[0], b1 = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], k = h[7];
    for (let t = 0; t < 64; t++) {
      const um = k + ((e >>> 6 | e << 26) ^ (e >>> 11 | e << 21) ^ (e >>> 25 | e << 7)) + (e & f ^ ~e & g) + RAIZES[t] + w[t] | 0;
      const dois = ((a >>> 2 | a << 30) ^ (a >>> 13 | a << 19) ^ (a >>> 22 | a << 10)) + (a & b1 ^ a & c ^ b1 & c) | 0;
      k = g; g = f; f = e; e = d + um | 0; d = c; c = b1; b1 = a; a = um + dois | 0;
    }
    h[0] += a; h[1] += b1; h[2] += c; h[3] += d; h[4] += e; h[5] += f; h[6] += g; h[7] += k;
  };
  for (let i = 0; i < inteiros; i += 64) passar(dados, i);
  const resto = dados.length - inteiros, fim = new Uint8Array(resto < 56 ? 64 : 128), v = new DataView(fim.buffer);
  fim.set(dados.subarray(inteiros));
  fim[resto] = 128;
  v.setUint32(fim.length - 8, Math.floor(dados.length / 2 ** 29));
  v.setUint32(fim.length - 4, dados.length << 3 >>> 0);
  for (let i = 0; i < fim.length; i += 64) passar(fim, i);
  return [...h].map(x => x.toString(16).padStart(8, "0")).join("");
}
async function resumir(dados) {
  if (!globalThis.crypto?.subtle) return resumirAqui(dados);
  return [...new Uint8Array(await crypto.subtle.digest("SHA-256", dados))].map(x => x.toString(16).padStart(2, "0")).join("");
}
