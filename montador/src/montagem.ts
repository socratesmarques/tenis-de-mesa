// A raquete que está na bancada: o que já está escolhido, o resultado de cada lado e o que fica guardado neste aparelho.
import {site} from "./ambiente.ts";
import {borracha, madeira, reais} from "./dados/catalogo.ts";
import {avaliarLado, pesoMontado, type Perfil, type Resultado} from "./modelo/formulas.ts";
import type {Borracha, Escolha, Espessura, Lado, Madeira, Montagem} from "./modelo/tipos.ts";

export type Completa = {madeira: Madeira | null; fh: [Borracha, Espessura] | null; bh: [Borracha, Espessura] | null; lados: Record<Lado, Resultado | null>; perfis: Record<Lado, Perfil> | null; peso: number | null; preco: number};
export const LADOS: Lado[] = ["fh", "bh"];
export const EXEMPLO: Montagem = {madeira: "butterfly-viscaria", fh: {borracha: "butterfly-dignics-09c", esponja: 1}, bh: {borracha: "butterfly-tenergy-05", esponja: 2}};
export const VAZIA: Montagem = {madeira: null, fh: null, bh: null};

const daEscolha = (e: Escolha | null): [Borracha, Espessura] | null => { const b = e && borracha(e.borracha), x = b && b.espessuras.valor[e.esponja]; return b && x ? [b, x] : null; };
export function completar(m: Montagem): Completa {
  const base = m.madeira ? madeira(m.madeira) ?? null : null, fh = daEscolha(m.fh), bh = daEscolha(m.bh);
  const lados = {fh: base && fh ? avaliarLado(...fh, base) : null, bh: base && bh ? avaliarLado(...bh, base) : null};
  return {madeira: base, fh, bh, lados, perfis: lados.fh && lados.bh ? {fh: lados.fh.perfil, bh: lados.bh.perfil} : null, peso: base && lados.fh && lados.bh ? pesoMontado(base, lados.fh.pesoDaBorracha, lados.bh.pesoDaBorracha) : null,
    preco: (base ? reais(base.preco) : 0) + (fh ? reais(fh[0].preco) : 0) + (bh ? reais(bh[0].preco) : 0)};
}
export const nomeDa = (m: Montagem) => { const c = completar(m); return [c.madeira && (c.madeira.generica ? `madeira ${c.madeira.nome}` : c.madeira.nome), c.fh?.[0].nome, c.bh?.[0].nome].filter(Boolean).join(", "); };
export const iguais = (a: Montagem | null, b: Montagem | null) => JSON.stringify(a) === JSON.stringify(b);
/** Ao trocar de borracha, fica a esponja de grossura mais parecida com a que estava. */
export const esponjaPerto = (b: Borracha, mm: number) => b.espessuras.valor.reduce((m, e, i, l) => Math.abs(e.mm - mm) < Math.abs(l[m].mm - mm) ? i : m, 0);

/** Como ela joga, numa frase tirada dos nove atributos. */
export function frase(p: Record<Lado, Perfil>): [string, string] {
  const v = (p.fh.velocidade + p.bh.velocidade) / 2, e = Math.max(p.fh.efeito, p.bh.efeito), c = (p.fh.tolerancia + p.bh.tolerancia + p.fh.controle + p.bh.controle) / 4, salto = Math.abs(p.fh.velocidade - p.bh.velocidade);
  const rapida = v >= 88 ? "Muito rápida" : v >= 74 ? "Rápida" : v >= 55 ? "Velocidade média" : v >= 35 ? "Mais lenta" : "Bem lenta", efeito = e >= 90 ? "muito efeito" : e >= 78 ? "bastante efeito" : e >= 55 ? "efeito na medida" : "pouco efeito";
  const perdoa = c >= 62 ? "Perdoa bastante." : c >= 46 ? "Perdoa alguns erros." : c >= 34 ? "Cobra técnica." : "Cobra muita técnica: perdoa pouco.";
  return [`${rapida}, com ${efeito}`, salto > 30 ? `${perdoa} Os dois lados jogam bem diferente.` : perdoa];
}

const ONDE = "montador-de-raquete";
export type Guardado = {montagem: Montagem; anterior: Montagem | null; fixa: boolean; cor: string};
export function lerGuardado(): Guardado {
  const padrao: Guardado = {montagem: EXEMPLO, anterior: null, fixa: false, cor: "#c4202c"};
  try {
    // no site vale o que está na conta: o navegador pode ser de mais de uma pessoa
    const g = (site ? site.guardada && {...padrao, ...site.guardada} : JSON.parse(localStorage[ONDE] ?? "null")) as Guardado | null;
    if (!g?.montagem) return padrao;
    const limpa = (m: Montagem): Montagem => ({madeira: m.madeira && madeira(m.madeira) ? m.madeira : null, fh: daEscolha(m.fh) ? m.fh : null, bh: daEscolha(m.bh) ? m.bh : null});      // o catálogo pode ter mudado
    return {montagem: limpa(g.montagem), anterior: g.anterior ? limpa(g.anterior) : null, fixa: !!g.fixa, cor: g.cor || padrao.cor};
  } catch { return padrao; }
}
export function guardar(g: Guardado) { if (site) return; try { localStorage[ONDE] = JSON.stringify(g); } catch { /* o navegador não deixa guardar: vale só até fechar */ } }
