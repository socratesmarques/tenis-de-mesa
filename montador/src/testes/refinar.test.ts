// A busca no Refinar: parte da raquete da pessoa.
import {describe, expect, it} from "vitest";
import {contraAMinha, contraAPrimeira, contraOAlvo} from "../busca/explicar.ts";
import {buscar} from "../busca/genetico.ts";
import {completar} from "../montagem.ts";
import {CAT, MINHA, refinar, valida} from "./apoio.ts";

describe("Refinar", () => {
  it("testa primeiro as borrachas na madeira de hoje e depois outras madeiras", () => { const p = refinar(), r = buscar(CAT, p), casa = r.achados.filter(a => a.mantemMadeira); r.achados.forEach(a => valida(a, p)); expect(casa.length).toBeGreaterThan(0); expect(casa.length).toBeLessThan(r.achados.length); expect(casa.every(a => a.montagem.madeira === MINHA.madeira)).toBe(true); });
  it("melhora o que foi pedido e nunca sugere a própria raquete", () => { const p = refinar(), r = buscar(CAT, p), antes = completar(MINHA).perfis!; expect(r.achados[0].perfil.fh.controle).toBeGreaterThan(antes.fh.controle + 3); expect(r.achados.some(a => JSON.stringify(a.montagem) === JSON.stringify(MINHA))).toBe(false); });
  it("o limite de preço conta só as peças novas", () => { const p = refinar({orcamento: {tipo: "maximo", reais: 320}}), r = buscar(CAT, p); expect(r.achados.length).toBeGreaterThan(0); r.achados.forEach(a => valida(a, p)); expect(r.achados.some(a => a.preco > 320)).toBe(true); });
  it("marca escolhida vale para as peças novas; o que já é meu pode ficar", () => { const p = refinar({marcas: ["Butterfly"]}), r = buscar(CAT, p); r.achados.forEach(a => valida(a, p)); expect(r.achados.some(a => a.mantemMadeira)).toBe(true); });
  it("funciona só com a madeira escolhida", () => { const p = refinar({atual: {madeira: "generica-all", fh: null, bh: null}}), r = buscar(CAT, p); expect(r.achados.filter(a => a.mantemMadeira).length).toBeGreaterThan(0); r.achados.forEach(a => valida(a, p)); });
  it("explica cada sugestão com os números certos", () => {
    const p = refinar(), r = buscar(CAT, p), antes = completar(MINHA).perfis!, a = r.achados[0], t = contraAMinha(a, antes, MINHA); expect(t).toMatch(/^Troca /);
    const d = Math.round(a.perfil.fh.controle - antes.fh.controle); if (t.includes("controle no forehand")) expect(t).toContain(`controle no forehand (+${d})`);
    expect(contraOAlvo(a, p).length).toBeGreaterThan(20); expect(contraAPrimeira(r.achados[1], a)).toMatch(/primeira/);
  });
});
