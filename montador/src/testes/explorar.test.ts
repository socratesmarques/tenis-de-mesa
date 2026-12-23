// A busca no Explorar: acha o melhor nos 11 estilos.
import {describe, expect, it} from "vitest";
import {ESTILOS, estiloDoPerfil} from "../busca/estilos.ts";
import {buscar} from "../busca/genetico.ts";
import {CAT, explorar, melhorDeTodos, valida} from "./apoio.ts";

describe("Explorar", () => {
  it("abre no estilo do perfil, mais fácil para quem joga há menos tempo", () => {
    expect(["iniciante", "intermediario", "avancado", "federado"].map(n => estiloDoPerfil("ataque", n))).toEqual(["all2", "off0", "off1", "off2"]); expect(estiloDoPerfil("defesa", "avancado")).toBe("def2"); expect(estiloDoPerfil("", "")).toBe("off0");
    for (const e of ["ataque", "defesa", "all-round", "", "xis"]) for (const n of ["iniciante", "intermediario", "avancado", "federado", "", "xis"]) expect(ESTILOS.some(x => x.id === estiloDoPerfil(e, n)), `${e} ${n}`).toBe(true);
  });
  it("os 11 estilos devolvem combinações válidas e parecidas com o alvo", () => {
    expect(ESTILOS).toHaveLength(11);
    for (const e of ESTILOS) { const p = explorar(e.id), r = buscar(CAT, p); expect(r.achados.length, e.nome).toBeGreaterThanOrEqual(5); r.achados.forEach(a => valida(a, p)); expect(r.achados[0].encaixe, e.nome).toBeGreaterThan(90); expect(r.achados.map(a => a.encaixe)).toEqual(r.achados.map(a => a.encaixe).sort((a, b) => b - a)); }
  });
  it("chega ao melhor possível, conferido olhando todas as combinações", () => { for (const id of ["off2", "def2"]) { const p = explorar(id, {nivel: "equilibrado"}); expect(buscar(CAT, p).achados[0].encaixe).toBeGreaterThan(melhorDeTodos(p) - .3); } });
});
