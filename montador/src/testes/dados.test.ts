// O catálogo: quantidade, origem de cada valor e nada fora da realidade.
import {describe, expect, it} from "vitest";
import {BORRACHAS, borracha, CAMBIO, CLASSES, FONTES, MADEIRAS, precoLa, procurar, reais} from "../dados/catalogo.ts";
import {durezaESN} from "../modelo/formulas.ts";
import type {Valor} from "../modelo/tipos.ts";
import {EXEMPLO, completar} from "../montagem.ts";

const valores = (x: object) => Object.entries(x).filter(([, v]) => v && typeof v === "object" && "valor" in v) as [string, Valor<unknown>][];
describe("catálogo", () => {
  it("tem pelo menos 20 madeiras e 40 borrachas, sem código repetido", () => {
    expect(MADEIRAS.length).toBeGreaterThanOrEqual(20); expect(BORRACHAS.length).toBeGreaterThanOrEqual(40);
    const ids = [...MADEIRAS, ...CLASSES, ...BORRACHAS].map(x => x.id); expect(new Set(ids).size).toBe(ids.length);
  });
  it("todo valor tem uma fonte que existe ou diz por que é estimado, e nunca os dois", () => {
    for (const x of [...MADEIRAS, ...CLASSES, ...BORRACHAS]) for (const [campo, v] of valores(x)) {
      expect(!!v.fonte !== !!v.estimado, `${x.id} ${campo}`).toBe(true);
      if (v.fonte) expect(FONTES[v.fonte]?.url, `${x.id} ${campo}`).toMatch(/^https:\/\//);
      else expect(v.estimado!.length, `${x.id} ${campo}`).toBeGreaterThan(10);
    }
  });
  it("as fontes são dos fabricantes, e nenhuma é do site de referência", () => {
    const donos = ["butterfly-global.com", "butterflyonline.com", "nittaku.com", "yasakatabletennis.com", "tibhar.info", "donic.com", "xiom.eu", "andro.de", "spinlord-tt.de", "stigasports.com"];
    for (const f of Object.values(FONTES)) expect(donos.some(d => new URL(f.url).hostname.endsWith(d)), f.url).toBe(true);
    expect(JSON.stringify([BORRACHAS, MADEIRAS, FONTES]).toLowerCase()).not.toContain("rubbermetrics");
  });
  it("classes genéricas são todas estimadas e não se passam por produto", () => { for (const c of CLASSES) { expect(c.generica).toBe(true); for (const [, v] of valores(c)) expect(v.estimado).toBeTruthy(); } });
  it("os números cabem no mundo real", () => {
    for (const m of [...MADEIRAS, ...CLASSES]) { expect(m.peso.valor).toBeGreaterThan(65); expect(m.peso.valor).toBeLessThan(100); expect(m.espessura.valor).toBeGreaterThan(4.5); expect(m.espessura.valor).toBeLessThan(8); expect(m.face.valor).toHaveLength(2); }
    for (const b of BORRACHAS) {
      const d = durezaESN(b.dureza, b.tipo), mms = b.espessuras.valor.map(e => e.mm);
      expect(d, b.id).toBeGreaterThanOrEqual(27); expect(d, b.id).toBeLessThanOrEqual(61); expect(mms.length).toBeGreaterThan(0); expect([...mms].sort((a, c) => a - c)).toEqual(mms); expect(Math.max(...mms)).toBeLessThan(3);
      expect(reais(b.preco)).toBeGreaterThan(50); expect(CAMBIO.reais).toHaveProperty(b.preco.moeda!);
    }
  });
  it("acha pelo apelido, sem acento e pela marca", () => {
    expect(procurar(BORRACHAS, "t05")[0].nome).toBe("Tenergy 05"); expect(procurar(BORRACHAS, "D09C")[0].nome).toBe("Dignics 09C"); expect(procurar(MADEIRAS, "felix lebrun")[0].marca).toBe("Tibhar");
    expect(procurar(BORRACHAS, "yasaka rakza").every(b => b.nome.startsWith("Rakza"))).toBe(true); expect(procurar(BORRACHAS, "não existe")).toEqual([]);
  });
  it("a raquete de exemplo existe e o preço sai na moeda certa", () => { expect(completar(EXEMPLO).perfis).not.toBeNull(); expect(precoLa(borracha("butterfly-tenergy-05")!.preco)).toBe("US$ 79,99"); });
});
