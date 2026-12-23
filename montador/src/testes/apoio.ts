// O que os testes da busca usam: pedidos prontos e a conferência de cada sugestão contra as regras.
import {expect} from "vitest";
import {ESTILOS, serve} from "../busca/estilos.ts";
import {distancia, encaixeDe, type Achado, type Pedido} from "../busca/genetico.ts";
import {borracha, BORRACHAS, CLASSES, madeira, MADEIRAS, reais} from "../dados/catalogo.ts";
import {avaliarLado} from "../modelo/formulas.ts";
import type {Lado, Montagem} from "../modelo/tipos.ts";
import {completar} from "../montagem.ts";

export const CAT = {borrachas: BORRACHAS, madeiras: [...MADEIRAS, ...CLASSES], reais}, LADOS: Lado[] = ["fh", "bh"];
const estilo = (id: string) => ESTILOS.find(e => e.id === id)!;
export const explorar = (id: string, mais: Partial<Pedido> = {}): Pedido => { const e = estilo(id); return {modo: "explorar", nivel: "rapido", semente: 7, alvo: {fh: e.fh, bh: e.bh}, destaques: e.destaques, tipos: e.tipos, borrachas: "tanto-faz", marcas: [], orcamento: {tipo: "livre"}, atual: null, ...mais}; };
export const MINHA: Montagem = {madeira: "yasaka-sweden-extra", fh: {borracha: "yasaka-rakza-7", esponja: 1}, bh: {borracha: "yasaka-mark-v", esponja: 2}};
export const refinar = (mais: Partial<Pedido> = {}): Pedido => { const p = completar(MINHA).perfis!; return {...explorar("all2"), modo: "refinar", atual: MINHA, tipos: {fh: "lisa", bh: "lisa"}, destaques: {fh: ["controle"], bh: []}, alvo: {fh: {...p.fh, controle: p.fh.controle + 12}, bh: p.bh}, ...mais}; };
export function valida(a: Achado, p: Pedido) {
  const m = madeira(a.montagem.madeira)!; expect(m).toBeDefined();
  let preco = reais(m.preco);
  for (const l of LADOS) {
    const e = a.montagem[l], b = borracha(e.borracha)!, x = b.espessuras.valor[e.esponja], minha = p.atual?.[l]?.borracha === b.id && p.atual[l]!.esponja === e.esponja;
    expect(x, b.id).toBeDefined(); preco += reais(b.preco); expect(a.perfil[l]).toEqual(avaliarLado(b, x, m).perfil);
    if (!minha) { expect(serve(p.tipos[l], b, x.mm), `${b.nome} no ${l}`).toBe(true); if (p.marcas.length) expect(p.marcas).toContain(b.marca); }
  }
  if (p.marcas.length && m.id !== p.atual?.madeira) expect(p.marcas).toContain(m.marca);
  if (m.id !== p.atual?.madeira) expect(m.generica).toBeFalsy();
  expect(a.preco).toBeCloseTo(preco, 6); if (p.orcamento.tipo === "maximo") expect(a.comprar).toBeLessThanOrEqual(p.orcamento.reais);
  if (p.borrachas === "iguais") expect(a.montagem.fh.borracha).toBe(a.montagem.bh.borracha); if (p.borrachas === "diferentes") expect(a.montagem.fh.borracha).not.toBe(a.montagem.bh.borracha);
}
/** O melhor encaixe possível, sem sorteio: em cada madeira, o melhor de cada lado. */
export function melhorDeTodos(p: Pedido): number {
  let melhor = 0;
  for (const m of MADEIRAS) { const d = LADOS.map(l => Math.min(...BORRACHAS.flatMap(b => b.espessuras.valor.filter(x => serve(p.tipos[l], b, x.mm)).map(x => distancia(avaliarLado(b, x, m).perfil, p.alvo[l], p.destaques[l]))))); melhor = Math.max(melhor, encaixeDe(d[0], d[1])); }
  return melhor;
}
