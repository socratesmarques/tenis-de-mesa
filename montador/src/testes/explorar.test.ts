// A busca no Explorar: acha o melhor nos 11 estilos.
import {describe, expect, it} from "vitest";
import {ESTILOS} from "../busca/estilos.ts";
import {buscar} from "../busca/genetico.ts";
import {CAT, explorar, melhorDeTodos, valida} from "./apoio.ts";

describe("Explorar", () => {
  it("os 11 estilos devolvem combinações válidas e parecidas com o alvo", () => {
    expect(ESTILOS).toHaveLength(11);
    for (const e of ESTILOS) { const p = explorar(e.id), r = buscar(CAT, p); expect(r.achados.length, e.nome).toBeGreaterThanOrEqual(5); r.achados.forEach(a => valida(a, p)); expect(r.achados[0].encaixe, e.nome).toBeGreaterThan(90); expect(r.achados.map(a => a.encaixe)).toEqual(r.achados.map(a => a.encaixe).sort((a, b) => b - a)); }
  });
  it("chega ao melhor possível, conferido olhando todas as combinações", () => { for (const id of ["off2", "def2"]) { const p = explorar(id, {nivel: "equilibrado"}); expect(buscar(CAT, p).achados[0].encaixe).toBeGreaterThan(melhorDeTodos(p) - .3); } });
});
