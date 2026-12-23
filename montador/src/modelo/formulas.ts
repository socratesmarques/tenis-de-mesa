/* Todas as contas do montador ficam aqui. São fórmulas próprias: o README explica cada uma e diz o que é medida, o que é
   estudo publicado e o que é escolha nossa. Nada aqui lê arquivo nem tela: entra uma borracha e uma madeira, saem números. */
import type {Borracha, Espessura, Madeira, Tipo, Valor} from "./tipos.ts";

export const ATRIBUTOS = ["velocidade", "efeito", "arco", "contato", "controle", "tolerancia", "elasticidade", "catapulta", "nitidez"] as const;
export type Atributo = (typeof ATRIBUTOS)[number];
export type Perfil = Record<Atributo, number>;

const entre = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v));
const nota = (v: number, de: number, ate: number) => entre((v - de) / (ate - de), 0, 1) * 100;

// ------------------------------------------------------------------ 1. uma régua só

/** Dureza da esponja na escala ESN (a alemã, de uns 30 a 60). A Nittaku publica a sua e a alemã lado a lado: a diferença é sempre 10.
 *  As outras conversões são aproximações: cada escala usa uma ponta diferente, e não existe tabela oficial. */
export const ESCALAS_DE_DUREZA: Record<string, {nome: string; para: (v: number) => number; de: (esn: number) => number}> = {
  esn: {nome: "ESN (alemã)", para: v => v, de: v => v},
  butterfly: {nome: "Butterfly", para: v => v + 10, de: v => v - 10},
  nittaku: {nome: "Nittaku (japonesa)", para: v => v + 10, de: v => v - 10},
  askerC: {nome: "Asker C", para: v => v, de: v => v},
  shoreO: {nome: "Shore O", para: v => v, de: v => v},
  shoreA: {nome: "Shore A (chinesa)", para: v => 42.5 + 1.4 * (v - 32.5), de: v => 32.5 + (v - 42.5) / 1.4},
};
export function durezaESN(d: Valor | null, tipo: Tipo): number {
  if (!d) return tipo === "pinos-longos" ? 38 : 45;                     // sem esponja, ou o fabricante não informa
  return ESCALAS_DE_DUREZA[d.escala ?? "esn"].para(d.valor);
}

/** As notas de cada fabricante, cada uma na sua régua, levadas para uma nota comum de 0 a 100. As retas foram ajustadas para que
 *  borrachas que se equivalem (clássicas de um lado, tensores de topo do outro) fiquem perto umas das outras. */
const REGUAS: Record<string, {velocidade: (v: number) => number; efeito: (v: number) => number; arco: (v: number) => number}> = {
  comum: {velocidade: v => v, efeito: v => v, arco: v => v},
  butterfly: {velocidade: v => 45 + .46 * v, efeito: v => 57 + .4 * v, arco: v => v},
  "butterfly-pinos": {velocidade: v => 52 + .4 * v, efeito: v => 25 + .4 * v, arco: v => .6 * v},
  nittaku: {velocidade: v => 28 + 3.55 * v, efeito: v => 10 + 5.8 * v, arco: v => v},
  yasaka: {velocidade: v => v < 80 ? 40 + (v - 38) * 2 / 3 : 68 + (v - 80) * 1.55, efeito: v => 25 + .7 * v, arco: v => v},
  tibhar: {velocidade: v => 18 + .535 * v, efeito: v => -9 + .8 * v, arco: v => v},
  spinlord: {velocidade: v => 34 + 3.3 * v, efeito: v => 15 + 5 * v, arco: v => v},
  palavra: {velocidade: v => v, efeito: v => v, arco: v => v},
};
export function notaComum(v: Valor, qual: "velocidade" | "efeito" | "arco"): number {
  return entre(REGUAS[v.escala ?? "comum"][qual](v.valor), 0, 100);
}

/** A reação da madeira na régua da Butterfly (de uns 5 a 13), que é a única marca com medida de laboratório publicada para muitas madeiras. */
const REACAO: Record<string, (v: number) => number> = {butterfly: v => v, palavra: v => v, yasaka: v => 7.6 + (v - 60) * .131, stiga: v => 6.4 + .585 * v, tibhar: v => 1.2 * v - .1};
/** O que a construção sozinha diz da reação: mais grossa, mais dura e com fibra perto da superfície devolve mais. */
export function reacaoPelaConstrucao(m: Madeira): number {
  return 4.2 + .95 * m.espessura.valor + (m.fibra ? m.posicaoDaFibra === "externa" ? 1.6 : .8 : 0) + (m.camadas >= 7 ? .4 : 0) + (m.externa === "dura" ? .5 : m.externa === "macia" ? -.5 : 0);
}
export function reacaoDa(m: Madeira): number {
  const dita = REACAO[m.reacao.escala ?? "butterfly"](m.reacao.valor);
  return m.reacao.escala === "butterfly" ? dita : .7 * dita + .3 * reacaoPelaConstrucao(m);       // nota de propaganda pesa menos do que medida
}

// ------------------------------------------------------------------ 2. do catálogo para a física

const BOLA = {massa: .0027, raio: .02, rigidez: 110e3};                  // a bola de 40 mm e 2,7 g; ela também amassa
export type Contato = {
  dureza: number; folga: number; mola: number; madeira: number;          // de onde sai a força para fora
  volta: number; perda: number;                                          // quanto devolve devagar, e quanto perde a mais por m/s
  atrito: number; cola: number; cansaco: number; cisalha: number;        // de onde sai a força de lado
};
const POR_TIPO: Record<Tipo, {folha: number; atrito: (e: number) => number; volta: (v: number) => number; cisalha: number}> = {
  lisa: {folha: .9, atrito: e => .32 + .0125 * e, volta: v => .70 + .0021 * v, cisalha: .62},
  "pinos-curtos": {folha: .8, atrito: e => .22 + .0085 * e, volta: v => .695 + .0021 * v, cisalha: .5},
  "pinos-medios": {folha: .9, atrito: e => .16 + .007 * e, volta: v => .68 + .002 * v, cisalha: .36},
  "pinos-longos": {folha: 1.1, atrito: e => .16 + .0045 * e, volta: v => .66 + .0018 * v, cisalha: .2},
  anti: {folha: .7, atrito: e => .16 + .0012 * e, volta: v => .50 + .0025 * v, cisalha: .4},      // atrito perto de 0,2 e rebote perto de 0,53, como no estudo de 2026
};
const POR_FAMILIA = {
  tensor: {perda: 0, cola: .05, cansaco: .010}, hibrida: {perda: .001, cola: .16, cansaco: .012},
  pegajosa: {perda: .002, cola: .24, cansaco: .017}, classica: {perda: .002, cola: 0, cansaco: .013},
};
export function contatoDe(b: Borracha, esponja: Espessura, m: Madeira): Contato {
  const tipo = POR_TIPO[b.tipo], familia = POR_FAMILIA[b.familia], dureza = durezaESN(b.dureza, b.tipo), reacao = reacaoDa(m);
  const grossura = (esponja.mm + tipo.folha) / 1000, elastico = 6.2e5 * Math.exp((dureza - 47) * .042);
  return {
    dureza, folga: .82 * grossura, mola: elastico * Math.PI * BOLA.raio / grossura, madeira: 60e3 + 15e3 * Math.max(0, reacao - 4),
    volta: entre((tipo.volta(notaComum(b.velocidade, "velocidade")) + .011 * (esponja.mm - 2)) * (.945 + .005 * reacao), .3, .97),
    perda: .0125 + familia.perda + .00115 * Math.max(0, 13 - reacao) + .00025 * Math.max(0, 48 - dureza),
    atrito: tipo.atrito(notaComum(b.efeito, "efeito")), cola: familia.cola, cansaco: familia.cansaco, cisalha: tipo.cisalha * (1 - .006 * (dureza - 47)),
  };
}

// ------------------------------------------------------------------ 3. a batida, passo a passo

export type Batida = {tempo: number; rebote: number; fundo: number; giro: number; empurrao: number; angulo: number};
const PASSO = 4e-6;
/** A bola chega na raquete a `reta` m/s de frente e `lado` m/s de raspão, com `giro` voltas por segundo. Três molas em série (borracha, bola e
 *  madeira) empurram de volta; a borracha endurece quando a esponja acaba. De lado, uma mola segura a bola até o limite do atrito; daí ela escorrega.
 *  Devolve: tempo de contato (ms), rebote (0 a 1), quanto a borracha afundou (mm), giro na saída (voltas/s), velocidade ganha de lado e ângulo (graus). */
export function bater(c: Contato, reta: number, lado: number, giro = 0): Batida {
  const {massa, raio} = BOLA, brando = 1 / BOLA.rigidez + 1 / c.madeira;
  let x = 0, v = reta, u = lado, w = giro * 2 * Math.PI, y = 0, borracha = 0, fundo = 0, t = 0;
  const forcaDaBorracha = (z: number) => c.mola * z * z * (1 + 2.5 * (z / c.folga) ** 4);
  for (; t < .004; t += PASSO) {
    x += v * PASSO;
    if (x <= 0) break;
    // quanto do amassado é da borracha: x = borracha + força × (bola e madeira). Duas voltas de Newton bastam, porque parte do passo anterior
    for (let k = 0; k < 2; k++) {
      const q = (borracha / c.folga) ** 4, f = forcaDaBorracha(borracha), df = c.mola * borracha * (2 + 15 * q);
      borracha = Math.max(1e-7, borracha - (borracha + f * brando - x) / (1 + df * brando));
    }
    fundo = Math.max(fundo, borracha);
    const mola = forcaDaBorracha(borracha), forca = Math.max(0, mola * (v < 0 ? c.volta * c.volta : 1) * (1 + 1.5 * c.perda * v));
    v -= forca / massa * PASSO;
    // de lado: o ponto da bola que encosta anda a u − w·raio
    const desliza = u - w * raio, rigidez = c.cisalha * mola / x, segura = forca * c.atrito * (1 + c.cola * Math.exp(-reta / 5)) * Math.max(.4, 1 - c.cansaco * Math.abs(desliza));
    y += desliza * PASSO;
    let puxa = rigidez * y * (y * desliza < 0 ? .75 : 1);
    if (Math.abs(puxa) > segura) { puxa = Math.sign(puxa) * segura; y = rigidez > 0 ? puxa / rigidez : 0; }
    u -= puxa / massa * PASSO;
    w += puxa * raio / (2 / 3 * massa * raio * raio) * PASSO;
  }
  const empurrao = lado - u;
  return {tempo: t * 1000, rebote: Math.max(0, -v) / reta, fundo: fundo * 1000, giro: w / (2 * Math.PI), empurrao, angulo: Math.atan2(empurrao, reta - v) * 180 / Math.PI};
}

// ------------------------------------------------------------------ 4. os nove atributos

/** As batidas de prova: [de frente, de raspão] em m/s. */
export const PROVAS = {toque: [3, 3], topspin: [8, 10], raspada: [4.5, 20], batida: [16, 4]} as const;
export type Leitura = {contato: number; rebote: number; reboteForte: number; giro: number; angulo: number; esn: number; fundo: number};
export type Resultado = {perfil: Perfil; leitura: Leitura; pesoDaBorracha: number};

export function avaliarLado(b: Borracha, esponja: Espessura, m: Madeira): Resultado {
  const c = contatoDe(b, esponja, m);
  const toque = bater(c, ...PROVAS.toque), top = bater(c, ...PROVAS.topspin), raspada = bater(c, ...PROVAS.raspada), forte = bater(c, ...PROVAS.batida);
  // a mesma bola com efeito contrário e com um pouco mais de força: quanto a saída muda é o quanto a borracha cobra do erro
  const comEfeito = bater(c, PROVAS.toque[0], PROVAS.toque[1], -45), maisForte = bater(c, PROVAS.topspin[0] * 1.15, PROVAS.topspin[1]);
  const vibra = m.vibracao.valor, giro = .55 * raspada.giro + .45 * top.giro, ms = .5 * (toque.tempo + top.tempo);
  const cobra = Math.abs(comEfeito.angulo - toque.angulo) + 1.2 * Math.abs(maisForte.angulo - top.angulo) + 120 * Math.max(0, toque.rebote - .72);
  const contato = nota(ms, 1.1, 1.62), tolerancia = nota(-cobra, -56.5, -3.5);
  const arcoDaFisica = entre(100 * ((.5 * raspada.angulo + .5 * top.angulo) / 43) ** 2.2, 0, 100);
  const perfil: Perfil = {
    velocidade: nota(.65 * forte.rebote + .35 * top.rebote, .555, .767),
    efeito: 100 * (giro / 117) ** 2,
    arco: b.arco ? .65 * arcoDaFisica + .35 * notaComum(b.arco, "arco") : arcoDaFisica,
    contato,
    controle: 20 + .8 * (.42 * nota(-toque.rebote, -.88, -.62) + .33 * tolerancia + .25 * contato + entre((10.5 - reacaoDa(m)) * 3, -6, 14)),
    tolerancia,
    elasticidade: nota(top.fundo * top.rebote, .7, 1.55),
    catapulta: nota(toque.rebote + .25 * (toque.rebote - forte.rebote), .7, .885),
    nitidez: .55 * nota(vibra, 4.5, 13) + .25 * (100 - contato) + .2 * nota(c.dureza, 32, 60),
  };
  for (const a of ATRIBUTOS) perfil[a] = Math.round(entre(perfil[a], 1, 99) * 10) / 10;
  return {perfil, pesoDaBorracha: pesoDaBorracha(b, esponja, m), leitura: {contato: top.tempo, rebote: toque.rebote, reboteForte: forte.rebote, giro: raspada.giro, angulo: top.angulo, esn: c.dureza, fundo: top.fundo}};
}

// ------------------------------------------------------------------ 5. peso e preço

const COLA_E_FITA = 4;
/** Gramas da borracha já cortada: a folha mais a esponja, que pesa mais quanto mais dura. É sempre estimativa. */
export function pesoDaBorracha(b: Borracha, esponja: Espessura, m: Madeira): number {
  const [altura, largura] = m.face.valor, area = Math.PI / 4 * altura * largura * .985e-6;
  const folha = {lisa: 1.42, "pinos-curtos": 1.12, "pinos-medios": 1.0, "pinos-longos": .88, anti: 1.25}[b.tipo] + (b.familia === "pegajosa" || b.familia === "hibrida" ? .08 : 0);
  return area * 1000 * (folha + Math.max(250, 470 + 13 * (durezaESN(b.dureza, b.tipo) - 46)) * esponja.mm / 1000);
}
export const pesoMontado = (m: Madeira, fh: number, bh: number) => m.peso.valor + fh + bh + COLA_E_FITA;
export const emReais = (p: Valor, cambio: Record<string, number>) => p.valor * cambio[p.moeda ?? "BRL"];
