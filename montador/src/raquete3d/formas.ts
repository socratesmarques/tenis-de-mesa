// As formas da raquete, em milímetros: o contorno da madeira e da borracha, o cabo e a pilha de camadas.
import * as THREE from "three";
import type {Borracha, Espessura, Madeira} from "../modelo/tipos.ts";

/** O contorno da cabeça, do topo para a direita até o pescoço, com o centro da cabeça em (0, 0). */
function metade(altura: number, largura: number, forma: string): THREE.Vector2[] {
  const h = altura / 2, w = largura / 2, p = new THREE.Path();
  if (forma === "hexagonal") {                                           // lados retos e cantos redondos
    p.moveTo(0, h); p.lineTo(w * .52, h); p.quadraticCurveTo(w * .66, h, w * .72, h * .9); p.lineTo(w * .97, h * .16);
    p.quadraticCurveTo(w * 1.03, 0, w * .97, -h * .16); p.lineTo(w * .6, -h * .82);
  } else {
    p.moveTo(0, h); p.bezierCurveTo(w * .56, h, w, h * .6, w, h * .07); p.bezierCurveTo(w, -h * .46, w * .78, -h * .74, w * .52, -h * .9);
  }
  p.bezierCurveTo(w * .36, -h * .99, 17, -h * 1.0, 13.5, -h * 1.1);
  return p.getPoints(28);
}
const fechar = (direita: THREE.Vector2[]) => new THREE.Shape([...direita, ...direita.slice().reverse().filter(p => p.x > .01).map(p => new THREE.Vector2(-p.x, p.y))]);
export function contornoDaMadeira(m: Madeira): THREE.Shape {
  const [altura, largura] = m.face.valor, d = metade(altura, largura, m.forma);
  return fechar([...d, new THREE.Vector2(11.5, -altura / 2 - 60), new THREE.Vector2(11.5, -altura / 2 - 97)]);
}
/** A borracha cobre a cabeça e para num corte reto, um pouco acima do cabo. */
export function contornoDaBorracha(m: Madeira): THREE.Shape {
  const [altura, largura] = m.face.valor, corte = -altura / 2 + 15, d = metade(altura, largura, m.forma), dentro = d.filter(p => p.y > corte), fora = d.find(p => p.y <= corte)!, ultimo = dentro.at(-1)!;
  const x = ultimo.x + (fora.x - ultimo.x) * (ultimo.y - corte) / (ultimo.y - fora.y);
  return fechar([...dentro, new THREE.Vector2(x, corte)].map(p => new THREE.Vector2(p.x * .994, p.y * .994)));
}
export function chapa(forma: THREE.Shape, grossura: number, quina = 0): THREE.BufferGeometry {
  const g = new THREE.ExtrudeGeometry(forma, {depth: Math.max(.05, grossura - 2 * quina), bevelEnabled: quina > 0, bevelThickness: quina, bevelSize: quina, bevelOffset: -quina, bevelSegments: 2, curveSegments: 1});
  g.translate(0, 0, quina);
  return g;
}

/** Metade do cabo (um lado da madeira): côncavo, com seção arredondada, afinando na ponta que encosta na cabeça. */
export function meioCabo(topo: number): THREE.BufferGeometry {
  const ANEIS = 26, LADOS = 18, COMPRIDO = 100, pos: number[] = [], uv: number[] = [], idx: number[] = [];
  for (let i = 0; i <= ANEIS; i++) {
    const s = i / ANEIS, largura = 12.4 + 4.6 * Math.max(0, (s - .45) / .55) ** 1.7 - .7 * Math.sin(Math.PI * Math.min(1, s / .8)), alto = 8.6 * Math.min(1, (s / .16 + .02)) ** .5 * (1 + .12 * s) * (s > .985 ? .8 : 1);
    for (let j = 0; j <= LADOS; j++) {
      const a = Math.PI * j / LADOS, c = Math.cos(a), t = Math.sin(a), n = .72;
      pos.push(Math.sign(c) * Math.abs(c) ** n * largura, topo - s * COMPRIDO, t ** n * alto);
      uv.push(j / LADOS, s);
      if (i < ANEIS && j < LADOS) { const k = i * (LADOS + 1) + j; idx.push(k, k + LADOS + 1, k + 1, k + 1, k + LADOS + 1, k + LADOS + 2); }
    }
  }
  const base = ANEIS * (LADOS + 1), centro = pos.length / 3;            // a tampa de baixo
  pos.push(0, topo - COMPRIDO, 0); uv.push(.5, 1);
  for (let j = 0; j < LADOS; j++) idx.push(base + j, centro, base + j + 1);
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); g.computeVertexNormals();
  return g;
}

export type Camada = {tipo: "folha" | "esponja" | "madeira" | "fibra"; nome: string; mm: number; cor: string; lado?: "fh" | "bh"; borracha?: Borracha};
const FOLHA: Record<Borracha["tipo"], number> = {lisa: 1.7, "pinos-curtos": 1.0, "pinos-medios": 1.0, "pinos-longos": .9, anti: 1.5};
const ESPONJA = {tensor: "#f3b73a", hibrida: "#e6792b", pegajosa: "#3f8fd0", classica: "#f0d488"};
/** De frente para trás. As grossuras das lâminas são uma divisão típica da espessura total: os fabricantes não publicam cada uma. */
export function camadasDa(m: Madeira, fh: [Borracha, Espessura] | null, bh: [Borracha, Espessura] | null, cores: {fh: string; bh: string}): Camada[] {
  const total = m.espessura.valor, fibra = m.fibra ? .22 : 0, n = m.camadas, externa = m.externa === "dura" ? "#c99a5b" : m.externa === "macia" ? "#edd7ab" : "#e2bd84";
  const fora: Camada = {tipo: "madeira", nome: `Lâmina externa${m.externa ? ` ${m.externa}` : ""}`, mm: .6, cor: externa}, f: Camada = {tipo: "fibra", nome: /^(Carbono|Aramida)/.test(m.fibra ?? "") ? `Fibra de ${m.fibra!.replace(/^./, c => c.toLowerCase())}` : /^Fibra/.test(m.fibra ?? "") ? m.fibra! : `Fibra ${m.fibra}`, mm: fibra, cor: "#3b4a55"}, meio: Camada = {tipo: "madeira", nome: "Lâmina do meio", mm: n >= 7 ? .75 : .85, cor: "#d3a468"};
  const meia = [fora, ...(m.fibra && m.posicaoDaFibra === "externa" ? [f] : []), ...Array.from({length: Math.max(0, (n - 3) / 2)}, () => meio), ...(m.fibra && m.posicaoDaFibra === "interna" ? [f] : [])];
  const miolo: Camada = {tipo: "madeira", nome: "Miolo", mm: Math.max(1.2, total - 2 * meia.reduce((s, c) => s + c.mm, 0)), cor: "#f0dcb6"};
  const lado = (x: [Borracha, Espessura] | null, l: "fh" | "bh"): Camada[] => x ? [{tipo: "folha", nome: `Folha da ${x[0].nome}`, mm: FOLHA[x[0].tipo], cor: cores[l], lado: l, borracha: x[0]}, ...(x[1].mm ? [{tipo: "esponja" as const, nome: `Esponja ${x[1].rotulo}`, mm: x[1].mm, cor: ESPONJA[x[0].familia], lado: l}] : [])] : [];
  return [...lado(fh, "fh"), ...meia, miolo, ...meia.slice().reverse(), ...lado(bh, "bh").reverse()];
}
