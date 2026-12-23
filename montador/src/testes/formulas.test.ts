// As fórmulas: a física anda para o lado certo e fica perto do que o estudo de 2026 mediu.
import {describe, expect, it} from "vitest";
import {BORRACHAS, borracha, CLASSES, madeira, MADEIRAS} from "../dados/catalogo.ts";
import {ATRIBUTOS, avaliarLado, bater, contatoDe, durezaESN, ESCALAS_DE_DUREZA, pesoDaBorracha, pesoMontado, reacaoPelaConstrucao, type Atributo} from "../modelo/formulas.ts";
import type {Borracha, Madeira} from "../modelo/tipos.ts";

const B = (id: string) => borracha(id)!, M = (id: string) => madeira(id)!;
const T05 = B("butterfly-tenergy-05"), VISCARIA = M("butterfly-viscaria"), CLASSICA = M("yasaka-sweden-classic"), mm = (x: number) => ({rotulo: "", mm: x});
const perfil = (b: Borracha, x: number, m: Madeira) => avaliarLado(b, mm(x), m).perfil;
const mudando = (campo: "velocidade" | "efeito" | "dureza", v: number): Borracha => ({...T05, [campo]: {...T05[campo]!, valor: v}});

describe("a batida", () => {
  const c = contatoDe(T05, mm(2.1), VISCARIA);
  it("a bola fica perto de 1 milésimo de segundo na raquete", () => { const t = bater(c, 8, 10).tempo; expect(t).toBeGreaterThan(.8); expect(t).toBeLessThan(1.6); });
  it("nunca devolve mais do que recebeu", () => { for (const v of [1, 3, 8, 16, 25]) { const r = bater(c, v, 0).rebote; expect(r).toBeGreaterThan(0); expect(r).toBeLessThan(1); } });
  it("o rebote cai quando a batida é mais forte, perto do que foi medido (0,15 entre 2 e 12 m/s)", () => {
    const l = [2, 4, 6, 8, 10, 12].map(v => bater(c, v, 0).rebote); for (let i = 1; i < l.length; i++) expect(l[i]).toBeLessThan(l[i - 1]);
    const queda = l[0] - l.at(-1)!; expect(queda).toBeGreaterThan(.08); expect(queda).toBeLessThan(.2);
  });
  it("a anti rebate e agarra pouco, como no estudo (rebote perto de 0,53 e atrito de 0,21)", () => { const a = contatoDe(B("butterfly-super-anti"), mm(1.9), CLASSICA); expect(bater(a, 8, 0).rebote).toBeCloseTo(.55, 1); expect(a.atrito).toBeGreaterThan(.15); expect(a.atrito).toBeLessThan(.25); });
  it("sem raspar não nasce giro, e raspar para o outro lado dá o mesmo ao contrário", () => { expect(Math.abs(bater(c, 8, 0).giro)).toBeLessThan(1e-9); expect(bater(c, 8, -10).giro).toBeCloseTo(-bater(c, 8, 10).giro, 6); });
  it("o passo da conta é fino o bastante: energia total nunca aumenta", () => {
    const m = .0027, r = .02, energia = (v: number, u: number, w: number) => .5 * m * (v * v + u * u) + .5 * (2 / 3) * m * r * r * (w * 2 * Math.PI) ** 2;
    for (const [v, u] of [[3, 3], [8, 10], [4.5, 20], [16, 4]]) { const s = bater(c, v, u); expect(energia(s.rebote * v, u - s.empurrao, s.giro)).toBeLessThan(energia(v, u, 0)); }
  });
});

describe("os atributos", () => {
  it("ficam sempre entre 1 e 99, em todo o catálogo", () => { for (const b of BORRACHAS) for (const e of b.espessuras.valor) for (const m of [CLASSICA, VISCARIA, M("butterfly-innershield-layer-zlf"), M("butterfly-primorac-carbon")]) { const p = avaliarLado(b, e, m).perfil; for (const a of ATRIBUTOS) { expect(p[a], `${b.id} ${a}`).toBeGreaterThanOrEqual(1); expect(p[a], `${b.id} ${a}`).toBeLessThanOrEqual(99); } } });
  const sobe = (a: Atributo, de: number, para: number) => expect(para, a).toBeGreaterThan(de);
  it("madeira rápida dá mais velocidade e nitidez, e menos controle", () => { const l = perfil(T05, 1.9, CLASSICA), r = perfil(T05, 1.9, VISCARIA); sobe("velocidade", l.velocidade, r.velocidade); sobe("nitidez", l.nitidez, r.nitidez); sobe("controle", r.controle, l.controle); });
  it("esponja mais grossa dá mais velocidade, catapulta e tempo de contato", () => { const f = perfil(T05, 1.5, VISCARIA), g = perfil(T05, 2.1, VISCARIA); sobe("velocidade", f.velocidade, g.velocidade); sobe("catapulta", f.catapulta, g.catapulta); sobe("contato", f.contato, g.contato); });
  it("esponja mais dura encurta o contato e deixa a batida mais seca", () => { const f = perfil(mudando("dureza", 30), 2, VISCARIA), d = perfil(mudando("dureza", 44), 2, VISCARIA); sobe("contato", d.contato, f.contato); sobe("nitidez", f.nitidez, d.nitidez); });
  it("nota maior de efeito vira mais giro; nota maior de velocidade vira mais velocidade", () => { sobe("efeito", perfil(mudando("efeito", 40), 2, VISCARIA).efeito, perfil(mudando("efeito", 95), 2, VISCARIA).efeito); sobe("velocidade", perfil(mudando("velocidade", 40), 2, VISCARIA).velocidade, perfil(mudando("velocidade", 90), 2, VISCARIA).velocidade); });
  it("a ordem conhecida entre os tipos se mantém", () => {
    const lisa = perfil(T05, 1.9, CLASSICA), curta = perfil(B("nittaku-moristo-sp"), 1.8, CLASSICA), longa = perfil(B("butterfly-feint-long-iii"), 1.1, CLASSICA), anti = perfil(B("yasaka-antipower"), 1.5, CLASSICA);
    expect(lisa.efeito).toBeGreaterThan(curta.efeito); expect(curta.efeito).toBeGreaterThan(longa.efeito); expect(longa.velocidade).toBeGreaterThan(anti.velocidade); expect(anti.tolerancia).toBeGreaterThan(lisa.tolerancia + 40);
  });
  it("borracha de treino é mais lenta e mais fácil que a de competição", () => { const s = perfil(B("butterfly-flextra"), 1.9, CLASSICA), t = perfil(B("butterfly-dignics-05"), 1.9, CLASSICA); expect(s.velocidade).toBeLessThan(t.velocidade); expect(s.controle).toBeGreaterThan(t.controle); });
});

describe("réguas e peso", () => {
  it("a dureza japonesa vira alemã como a Nittaku publica: 37,5 é 47,5", () => { expect(durezaESN({valor: 37.5, escala: "nittaku"}, "lisa")).toBe(47.5); });
  it("converter e desfazer dá o mesmo número em todas as escalas", () => { for (const e of Object.values(ESCALAS_DE_DUREZA)) expect(e.de(e.para(38.5))).toBeCloseTo(38.5, 9); });
  it("a construção sozinha explica a reação que a Butterfly mediu, com erro médio menor que 0,6", () => {
    const l = MADEIRAS.filter(m => m.marca === "Butterfly" && m.fibra !== "ZLF"); expect(l.reduce((s, m) => s + Math.abs(m.reacao.valor - reacaoPelaConstrucao(m)), 0) / l.length).toBeLessThan(.6);
  });
  it("o peso soma as partes e fica no que uma raquete pesa", () => {
    const g = pesoDaBorracha(T05, mm(2.1), VISCARIA); expect(g).toBeGreaterThan(38); expect(g).toBeLessThan(54); expect(pesoMontado(VISCARIA, g, g)).toBeCloseTo(VISCARIA.peso.valor + 2 * g + 4, 6);
    expect(pesoDaBorracha(T05, mm(1.7), VISCARIA)).toBeLessThan(g); expect(CLASSES.every(c => pesoMontado(c, g, g) > 150)).toBe(true);
  });
});
