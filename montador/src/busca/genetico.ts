/* A busca: um algoritmo genético. Cada raquete é um indivíduo com três genes (madeira, borracha de forehand e borracha de backhand, cada
   borracha já com a esponja). As melhores se cruzam e mudam um pouco a cada geração, os dois lados juntos, e repetidas perdem pontos
   para a busca não se fechar cedo numa só ideia. Não depende de tela nem de worker: os testes rodam isto direto. */
import {ATRIBUTOS, avaliarLado, pesoMontado, reacaoDa, type Atributo, type Perfil, type Resultado} from "../modelo/formulas.ts";
import type {Borracha, Lado, Madeira, Montagem} from "../modelo/tipos.ts";
import {serve, type Filtro} from "./estilos.ts";

export type Nivel = "rapido" | "equilibrado" | "profundo";
export type Orcamento = {tipo: "livre"} | {tipo: "maximo"; reais: number} | {tipo: "custo"};
export type Pedido = {
  modo: "refinar" | "explorar"; nivel: Nivel; semente?: number;
  alvo: Record<Lado, Perfil>; destaques: Record<Lado, Atributo[]>; tipos: Record<Lado, Filtro>;
  borrachas: "tanto-faz" | "iguais" | "diferentes"; marcas: string[]; orcamento: Orcamento;
  atual: Montagem | null;                                               // no Refinar: a raquete que a pessoa já tem
};
export type Achado = {
  montagem: {madeira: string; fh: {borracha: string; esponja: number}; bh: {borracha: string; esponja: number}};
  perfil: Record<Lado, Perfil>; encaixe: number; nota: number; preco: number; comprar: number; peso: number; mantemMadeira: boolean;
};
export type Andamento = {feito: number; geracao: number; avaliadas: number; melhor: number};
export type Relatorio = {achados: Achado[]; avaliadas: number; geracoes: number; possiveis: number; ms: number; motivo?: string};
export type Catalogo = {borrachas: Borracha[]; madeiras: Madeira[]; reais: (p: Madeira["preco"]) => number};

export const NIVEIS: Record<Nivel, {nome: string; resumo: string; ilhas: number; gente: number; geracoes: number; retoque: number}> = {
  rapido: {nome: "Rápido", resumo: "Uma primeira resposta, em um ou dois segundos.", ilhas: 1, gente: 70, geracoes: 30, retoque: 1},
  equilibrado: {nome: "Equilibrado", resumo: "Procura mais longe. Bom para a maioria das buscas.", ilhas: 2, gente: 110, geracoes: 60, retoque: 4},
  profundo: {nome: "Profundo", resumo: "Várias buscas separadas que trocam ideias no fim. Demora mais.", ilhas: 4, gente: 160, geracoes: 110, retoque: 10},
};
const PESO_DO_DESTAQUE = 3, PESADA = 195;
const APEGO = .8;                                                        // no Refinar, cada peça sua que fica vale isto: em empate, muda-se menos coisa

/** Sorteio com semente (mulberry32): a mesma semente dá sempre a mesma busca, e o teste pode conferir. */
export function sorteador(s: number) {
  return () => { s = s + 0x6d2b79f5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
}
/** O quanto um lado foge do alvo: a média das diferenças ao quadrado, com os destaques valendo mais. */
export function distancia(p: Perfil, alvo: Perfil, destaques: Atributo[]): number {
  let soma = 0, pesos = 0;
  for (const a of ATRIBUTOS) { const w = destaques.includes(a) ? PESO_DO_DESTAQUE : 1; soma += w * (p[a] - alvo[a]) ** 2; pesos += w; }
  return Math.sqrt(soma / pesos);
}
export const encaixeDe = (fh: number, bh: number) => Math.max(0, 100 - 1.5 * Math.sqrt((fh * fh + bh * bh) / 2));

type Opcao = {b: Borracha; e: number; reais: number; iguais: number[]; vizinhas: number[]};
type Gente = {m: number; f: number; b: number; nota: number; encaixe: number; preco: number; comprar: number; peso: number; vale: boolean};

export function buscar(cat: Catalogo, pedido: Pedido, avisar: (a: Andamento) => void = () => {}): Relatorio {
  const comeco = performance.now(), nivel = NIVEIS[pedido.nivel], sorte = sorteador(pedido.semente ?? 1), um = (n: number) => Math.floor(sorte() * n);
  const atual = pedido.modo === "refinar" ? pedido.atual : null, daMarca = (x: {marca: string}) => !pedido.marcas.length || pedido.marcas.includes(x.marca);
  const vazio = (motivo: string): Relatorio => ({achados: [], avaliadas: 0, geracoes: 0, possiveis: 0, ms: performance.now() - comeco, motivo});

  // ---------- o que pode entrar. No Refinar, o que a pessoa já tem sempre pode ficar
  const madeiras = cat.madeiras.filter(m => (daMarca(m) && !m.generica) || m.id === atual?.madeira);
  const listar = (lado: Lado): Opcao[] => {
    const l: Opcao[] = [];
    for (const b of cat.borrachas) b.espessuras.valor.forEach((x, e) => {
      const minha = atual?.[lado]?.borracha === b.id && atual[lado]!.esponja === e;
      if (minha || (daMarca(b) && serve(pedido.tipos[lado], b, x.mm))) l.push({b, e, reais: cat.reais(b.preco), iguais: [], vizinhas: []});
    });
    l.forEach((o, i) => l.forEach((q, j) => { if (i !== j && o.b.id === q.b.id) o.iguais.push(j); }));
    return l;
  };
  const opcoes = {fh: listar("fh"), bh: listar("bh")};
  if (!madeiras.length) return vazio("Nenhuma madeira dessas marcas está no catálogo. Escolha mais uma marca.");
  if (!opcoes.fh.length || !opcoes.bh.length) return vazio(`Nenhuma borracha desse tipo para o ${opcoes.fh.length ? "backhand" : "forehand"} nas marcas escolhidas. Troque o tipo ou escolha mais marcas.`);
  const ordem = madeiras.map((_, i) => i).sort((a, b) => reacaoDa(madeiras[a]) - reacaoDa(madeiras[b])), lugar = new Map(ordem.map((m, i) => [m, i]));
  const reaisDaMadeira = madeiras.map(m => cat.reais(m.preco)), daCasa = atual ? madeiras.findIndex(m => m.id === atual.madeira) : -1;
  // no backhand, as opções da mesma borracha do forehand (para "iguais")
  const gemeas = opcoes.fh.map(o => opcoes.bh.map((q, j) => q.b.id === o.b.id ? j : -1).filter(j => j >= 0));
  if (pedido.borrachas === "iguais" && gemeas.every(g => !g.length)) return vazio("Com esses tipos, nenhuma borracha serve para os dois lados. Escolha o mesmo tipo nos dois ou permita borrachas diferentes.");

  // ---------- a conta de cada lado é a parte cara: cada par borracha e madeira é calculado uma vez só
  const conta = {fh: new Map<number, Resultado>(), bh: new Map<number, Resultado>()};
  const doLado = (lado: Lado, m: number, o: number) => {
    const chave = m * 4096 + o; let r = conta[lado].get(chave);
    if (!r) { const q = opcoes[lado][o]; conta[lado].set(chave, r = avaliarLado(q.b, q.b.espessuras.valor[q.e], madeiras[m])); }
    return r;
  };
  const tenho = (lado: Lado, o: Opcao) => atual?.[lado]?.borracha === o.b.id && atual[lado]!.esponja === o.e;
  const custo = (m: number, f: number, b: number) => {
    const F = opcoes.fh[f], B = opcoes.bh[b], preco = reaisDaMadeira[m] + F.reais + B.reais;
    return {preco, comprar: (m === daCasa ? 0 : reaisDaMadeira[m]) + (tenho("fh", F) ? 0 : F.reais) + (tenho("bh", B) ? 0 : B.reais)};
  };
  const teto = pedido.orcamento.tipo === "maximo" ? pedido.orcamento.reais : Infinity;
  const combina = (f: number, b: number) => pedido.borrachas === "tanto-faz" || (opcoes.fh[f].b.id === opcoes.bh[b].b.id) === (pedido.borrachas === "iguais");
  const vistas = new Map<number, Gente>();
  const avaliar = (m: number, f: number, b: number): Gente => {
    const id = (m * opcoes.fh.length + f) * opcoes.bh.length + b, ja = vistas.get(id);
    if (ja) return ja;
    const F = doLado("fh", m, f), B = doLado("bh", m, b), {preco, comprar} = custo(m, f, b), peso = pesoMontado(madeiras[m], F.pesoDaBorracha, B.pesoDaBorracha);
    const encaixe = encaixeDe(distancia(F.perfil, pedido.alvo.fh, pedido.destaques.fh), distancia(B.perfil, pedido.alvo.bh, pedido.destaques.bh));
    let nota = encaixe - .5 * Math.max(0, peso - PESADA) + (atual ? APEGO * (+(m === daCasa) + +tenho("fh", opcoes.fh[f]) + +tenho("bh", opcoes.bh[b])) : 0);
    if (pedido.orcamento.tipo === "custo") nota = .72 * nota + .28 * 100 * Math.min(1, Math.max(0, 1 - Math.log(Math.max(1, comprar) / 300) / Math.log(12)));
    const vale = comprar <= teto && combina(f, b), g = {m, f, b, nota: vale ? nota : nota - 40 - Math.max(0, comprar - teto) / 20, encaixe, preco, comprar, peso, vale};
    vistas.set(id, g);
    return g;
  };

  // ---------- cabe alguma coisa no orçamento?
  if (teto < Infinity) {
    const barata = (lado: Lado) => Math.min(...opcoes[lado].map(o => tenho(lado, o) ? 0 : o.reais));
    let borrachas = barata("fh") + barata("bh");
    if (pedido.borrachas === "iguais") borrachas = Math.min(...opcoes.fh.map((o, i) => gemeas[i].length ? (tenho("fh", o) ? 0 : o.reais) + Math.min(...gemeas[i].map(j => tenho("bh", opcoes.bh[j]) ? 0 : opcoes.bh[j].reais)) : Infinity));
    const minimo = Math.min(...reaisDaMadeira.map((r, i) => i === daCasa ? 0 : r)) + borrachas;
    if (minimo > teto) return vazio(`Nada cabe nesse limite: com essas escolhas, a combinação mais barata sai por volta de R$ ${Math.ceil(minimo / 10) * 10}.`);
  }

  // ---------- genes: arrumar, cruzar e mudar
  const arrumar = (f: number, b: number): number => {
    if (combina(f, b)) return b;
    if (pedido.borrachas === "iguais") return gemeas[f].length ? gemeas[f][um(gemeas[f].length)] : b;
    for (let k = 0; k < 20; k++) { const n = um(opcoes.bh.length); if (combina(f, n)) return n; }
    return b;
  };
  const nova = (doadas: number[]) => {
    let melhor: Gente | null = null;
    for (let k = 0; k < (teto < Infinity ? 12 : 1); k++) {              // com limite de preço, insiste até achar uma que caiba
      let f = um(opcoes.fh.length);
      for (let q = 0; q < 20 && pedido.borrachas === "iguais" && !gemeas[f].length; q++) f = um(opcoes.fh.length);
      const g = avaliar(doadas[um(doadas.length)], f, arrumar(f, um(opcoes.bh.length)));
      if (!melhor || g.nota > melhor.nota) melhor = g;
      if (g.vale) break;
    }
    return melhor!;
  };
  const vizinha = (lado: Lado, o: number) => {                          // uma borracha parecida: mesma família e dureza perto
    const q = opcoes[lado][o];
    if (!q.vizinhas.length) q.vizinhas = opcoes[lado].map((x, i) => [i, Math.abs((x.b.dureza?.valor ?? 40) - (q.b.dureza?.valor ?? 40)) + (x.b.familia === q.b.familia ? 0 : 6) + 4 * Math.abs(x.b.espessuras.valor[x.e].mm - q.b.espessuras.valor[q.e].mm) + (x.b.id === q.b.id ? 50 : 0)] as const).sort((a, b) => a[1] - b[1]).slice(0, 14).map(x => x[0]);
    return q.vizinhas[um(q.vizinhas.length)];
  };
  const mudar = (lado: Lado, o: number) => { const q = opcoes[lado][o], s = sorte(); return s < .3 && q.iguais.length ? q.iguais[um(q.iguais.length)] : s < .7 ? vizinha(lado, o) : um(opcoes[lado].length); };
  const mudarMadeira = (m: number, livres: number[]) => {
    if (livres.length < 2 || sorte() < .4) return livres[um(livres.length)];
    const alvo = ordem[Math.min(ordem.length - 1, Math.max(0, lugar.get(m)! + um(7) - 3))];
    return livres.includes(alvo) ? alvo : m;
  };

  let geracao = 0, avaliadasAntes = 0;
  const total = nivel.ilhas * nivel.geracoes + nivel.retoque;
  /** Uma população inteira, do sorteio à última geração. `livres`: as madeiras que ela pode usar. */
  const evoluir = (livres: number[], geracoes: number, sementes: Gente[]): Gente[] => {
    let povo = [...sementes];
    while (povo.length < nivel.gente) povo.push(nova(livres));
    for (let g = 0; g < geracoes; g++) {
      // diversidade: quem usa a mesma madeira e as mesmas borrachas que muitos outros vale um pouco menos na hora de escolher os pais
      const conta = new Map<string, number>(), nome = (x: Gente) => `${x.m}|${opcoes.fh[x.f].b.id}|${opcoes.bh[x.b].b.id}`;
      for (const x of povo) conta.set(nome(x), (conta.get(nome(x)) ?? 0) + 1);
      const valor = (x: Gente) => x.nota - 1.5 * (conta.get(nome(x))! - 1), pai = () => { let a = povo[um(povo.length)]; for (let k = 0; k < 2; k++) { const b = povo[um(povo.length)]; if (valor(b) > valor(a)) a = b; } return a; };
      const unicos = [...new Set(povo)].sort((a, b) => b.nota - a.nota), filhos = unicos.slice(0, 4);
      const iguais = 1 - conta.size / povo.length, deFora = iguais > .6 ? .25 : .06;                  // ficou tudo parecido: entra gente nova
      const calma = 1 - .6 * g / geracoes;                                                         // no começo muda muito; no fim, refina
      while (filhos.length < nivel.gente) {
        if (sorte() < deFora) { filhos.push(nova(livres)); continue; }
        const a = pai(), b = pai();
        let m = sorte() < .5 ? a.m : b.m, f = sorte() < .5 ? a.f : b.f, k = sorte() < .5 ? a.b : b.b;
        if (sorte() < .35 * calma) m = mudarMadeira(m, livres);
        if (sorte() < .45 * calma + .1) f = mudar("fh", f);
        if (sorte() < .45 * calma + .1) k = mudar("bh", k);
        filhos.push(avaliar(m, f, arrumar(f, k)));
      }
      povo = filhos;
      geracao++;
      if (g % 5 === 4 || vistas.size - avaliadasAntes > 400) { avaliadasAntes = vistas.size; avisar({feito: Math.min(.99, geracao / total), geracao, avaliadas: vistas.size, melhor: Math.max(...povo.filter(x => x.vale).map(x => x.encaixe), 0)}); }
    }
    return povo;
  };
  /** Retoque: troca um gene por vez por todas as opções e fica com a melhor, até não melhorar mais. */
  const retocar = (g: Gente, livres: number[]) => {
    for (let volta = 0; volta < 4; volta++) {
      let melhor = g;
      const ver = (m: number, f: number, b: number) => { const x = avaliar(m, f, b); if (x.vale && x.nota > melhor.nota) melhor = x; };
      for (const m of livres) ver(m, melhor.f, melhor.b);
      if (pedido.borrachas === "iguais") opcoes.fh.forEach((_, f) => gemeas[f].forEach(b => ver(melhor.m, f, b)));
      else { opcoes.fh.forEach((_, f) => ver(melhor.m, f, melhor.b)); opcoes.bh.forEach((_, b) => ver(melhor.m, melhor.f, b)); }
      if (melhor === g) break;
      g = melhor;
    }
    return g;
  };

  // ---------- a busca em si
  const todas = madeiras.map((_, i) => i), minha: Gente[] = [];
  let primeira: Gente[] = [];
  if (atual?.fh && atual.bh && daCasa >= 0) {
    const f = opcoes.fh.findIndex(o => tenho("fh", o)), b = opcoes.bh.findIndex(o => tenho("bh", o));
    if (f >= 0 && b >= 0) minha.push(avaliar(daCasa, f, b));
  }
  if (daCasa >= 0) {                                                     // primeiro só as borrachas, na madeira que a pessoa já tem
    primeira = evoluir([daCasa], Math.ceil(nivel.geracoes * .4), minha);
    primeira = melhores(primeira).slice(0, nivel.retoque).map(g => retocar(g, [daCasa]));
  }
  const ilhas: Gente[] = [];
  for (let i = 0; i < nivel.ilhas; i++) ilhas.push(...melhores(evoluir(todas, Math.ceil(nivel.geracoes * (daCasa >= 0 ? .6 : 1) / (nivel.ilhas > 1 ? 1.25 : 1)), i === 0 ? [...minha, ...primeira] : [])).slice(0, 12));
  if (nivel.ilhas > 1) ilhas.push(...evoluir(todas, Math.ceil(nivel.geracoes * .2 * nivel.ilhas), ilhas.slice(0, nivel.gente)));          // as ilhas se encontram
  for (const g of melhores(ilhas).slice(0, nivel.retoque)) retocar(g, todas);          // tudo o que o retoque viu fica em `vistas`, de onde sai a lista final

  // ---------- a lista: as melhores, sem repetir a mesma ideia
  function melhores(l: Gente[]) { return [...new Set(l)].filter(g => g.vale).sort((a, b) => b.nota - a.nota); }
  const ehMinha = (g: Gente) => minha.includes(g), ordenadas = melhores([...vistas.values()]);
  const escolher = (l: Gente[], quantas: number) => {
    const lista: Gente[] = [], usos = new Map<string, number>(), usar = (k: string) => usos.set(k, (usos.get(k) ?? 0) + 1);
    for (const g of l) {
      const F = opcoes.fh[g.f].b.id, B = opcoes.bh[g.b].b.id, par = `${F}|${B}`, ideia = `${g.m}|${par}`;
      if (ehMinha(g) || usos.has(ideia) || (usos.get(par) ?? 0) >= 2 || (usos.get("m" + g.m) ?? 0) >= (daCasa === g.m ? quantas : 2) || (usos.get("f" + F) ?? 0) >= 3) continue;
      [ideia, par, "m" + g.m, "f" + F].forEach(usar);
      if (lista.push(g) >= quantas) break;
    }
    return lista;
  };
  const lista = daCasa >= 0 ? [...escolher(ordenadas.filter(g => g.m === daCasa), 4), ...escolher(ordenadas.filter(g => g.m !== daCasa), 5)] : escolher(ordenadas, 8);
  const pronta = (g: Gente): Achado => {
    const F = opcoes.fh[g.f], B = opcoes.bh[g.b];
    return {montagem: {madeira: madeiras[g.m].id, fh: {borracha: F.b.id, esponja: F.e}, bh: {borracha: B.b.id, esponja: B.e}}, perfil: {fh: doLado("fh", g.m, g.f).perfil, bh: doLado("bh", g.m, g.b).perfil},
      encaixe: g.encaixe, nota: g.nota, preco: g.preco, comprar: g.comprar, peso: g.peso, mantemMadeira: g.m === daCasa};
  };
  return {achados: lista.map(pronta).sort((a, b) => pedido.orcamento.tipo === "custo" ? b.nota - a.nota : b.encaixe - a.encaixe), avaliadas: vistas.size, geracoes: geracao, possiveis: madeiras.length * opcoes.fh.length * opcoes.bh.length, ms: performance.now() - comeco,
    motivo: lista.length ? undefined : "Nenhuma combinação passou nas suas escolhas. Afrouxe o orçamento, as marcas ou o tipo de borracha."};
}
