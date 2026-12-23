// A busca no Explorar: respeita marcas, preço e tipo, e repete o mesmo resultado com a mesma semente.
import {describe, expect, it} from "vitest";
import {buscar} from "../busca/genetico.ts";
import {CAT, explorar, valida} from "./apoio.ts";

describe("restrições", () => {
  it("respeita marcas", () => { for (const marcas of [["Yasaka"], ["Butterfly", "Tibhar"], ["Stiga", "Xiom"]]) { const p = explorar("off0", {marcas}), r = buscar(CAT, p); expect(r.achados.length).toBeGreaterThan(0); r.achados.forEach(a => valida(a, p)); } });
  it("respeita o preço máximo, até perto do mínimo", () => { for (const teto of [500, 800, 1500]) { const p = explorar("all1", {orcamento: {tipo: "maximo", reais: teto}}), r = buscar(CAT, p); expect(r.achados.length, String(teto)).toBeGreaterThan(0); r.achados.forEach(a => valida(a, p)); } });
  it("custo-benefício acha mais barato, sem largar o alvo", () => { const l = buscar(CAT, explorar("off2")).achados[0], c = buscar(CAT, explorar("off2", {orcamento: {tipo: "custo"}})).achados[0]; expect(c.preco).toBeLessThan(l.preco); expect(c.encaixe).toBeGreaterThan(80); });
  it("borrachas iguais e diferentes", () => { for (const borrachas of ["iguais", "diferentes"] as const) { const p = explorar("all1", {borrachas}), r = buscar(CAT, p); expect(r.achados.length).toBeGreaterThan(0); r.achados.forEach(a => valida(a, p)); } });
  it("diz por que não achou, em vez de inventar", () => {
    expect(buscar(CAT, explorar("off2", {orcamento: {tipo: "maximo", reais: 100}})).motivo).toMatch(/mais barata sai por volta de R\$/); expect(buscar(CAT, explorar("off2", {marcas: ["Andro"]})).motivo).toMatch(/Nenhuma madeira/);
    expect(buscar(CAT, explorar("def2", {marcas: ["Stiga", "Donic"]})).motivo).toMatch(/Nenhuma borracha/); expect(buscar(CAT, explorar("def2", {borrachas: "iguais"})).motivo).toMatch(/dois lados/);
  });
  it("a mesma semente dá a mesma lista, e o andamento só cresce", () => {
    const passos: number[] = [], a = buscar(CAT, explorar("off1"), x => passos.push(x.feito)), b = buscar(CAT, explorar("off1")); expect(a.achados).toEqual(b.achados); expect(passos.length).toBeGreaterThan(2); expect(passos).toEqual([...passos].sort((x, y) => x - y));
  });
  it("a lista não repete a mesma ideia com outra esponja", () => { const l = buscar(CAT, explorar("off0", {nivel: "equilibrado"})).achados.map(a => `${a.montagem.madeira}|${a.montagem.fh.borracha}|${a.montagem.bh.borracha}`); expect(new Set(l).size).toBe(l.length); });
});
