// O porquê de cada sugestão, em palavras: o que ela acerta do alvo, o que muda contra a sua raquete e o que se troca entre uma sugestão e outra.
import {ATRIBUTOS, type Atributo, type Perfil} from "../modelo/formulas.ts";
import type {Lado, Montagem} from "../modelo/tipos.ts";
import type {Achado, Pedido} from "./genetico.ts";

export const NOMES: Record<Atributo, string> = {velocidade: "Velocidade", efeito: "Efeito", arco: "Arco", contato: "Tempo de contato", controle: "Controle", tolerancia: "Tolerância", elasticidade: "Elasticidade", catapulta: "Catapulta", nitidez: "Nitidez"};
export const EXPLICA: Record<Atributo, string> = {
  velocidade: "Quanto da força volta para a bola numa batida forte.",
  efeito: "Quantas voltas por segundo a borracha põe na bola quando você raspa.",
  arco: "O quanto a bola sobe ao sair da raquete no topspin. Mais arco passa a rede com mais folga.",
  contato: "Quanto tempo a bola fica na raquete. Mais tempo dá sensação de carregar a bola.",
  controle: "Facilidade de pôr a bola curta e onde você quer.",
  tolerancia: "O quanto a raquete perdoa: o erro de força e o efeito do adversário mudam pouco a saída.",
  elasticidade: "O quanto a esponja afunda e devolve, como uma mola macia.",
  catapulta: "O empurrão que a borracha dá sozinha, mesmo com a mão leve.",
  nitidez: "Quão seca e clara é a batida na mão. Pouca nitidez é uma batida macia.",
};
export const NOME_DO_LADO: Record<Lado, string> = {fh: "forehand", bh: "backhand"};
const juntar = (l: string[]) => l.length < 2 ? l.join("") : `${l.slice(0, -1).join(", ")} e ${l.at(-1)}`;
const LADOS: Lado[] = ["fh", "bh"];

export type Diferenca = {lado: Lado; atributo: Atributo; valor: number};
export function diferencas(de: Record<Lado, Perfil>, para: Record<Lado, Perfil>): Diferenca[] {
  return LADOS.flatMap(lado => ATRIBUTOS.map(atributo => ({lado, atributo, valor: Math.round(para[lado][atributo] - de[lado][atributo])}))).sort((a, b) => Math.abs(b.valor) - Math.abs(a.valor));
}
const dizer = (d: Diferenca) => `${NOMES[d.atributo].toLowerCase()} no ${NOME_DO_LADO[d.lado]} (${d.valor > 0 ? "+" : "−"}${Math.abs(d.valor)})`;

/** O que a sugestão acerta e o que foge do alvo. */
export function contraOAlvo(a: Achado, p: Pedido): string {
  const d = diferencas(p.alvo, a.perfil), longe = d.filter(x => Math.abs(x.valor) >= 6).slice(0, 2);
  const certos = LADOS.map(lado => ({lado, l: p.destaques[lado].filter(x => Math.abs(a.perfil[lado][x] - p.alvo[lado][x]) <= 4)})).filter(x => x.l.length);
  const iguais = certos.length === 2 && certos[0].l.join() === certos[1].l.join();
  const acerta = iguais ? `${juntar(certos[0].l.map(x => NOMES[x].toLowerCase()))} dos dois lados` : juntar(certos.map(x => `${juntar(x.l.map(y => NOMES[y].toLowerCase()))} no ${NOME_DO_LADO[x.lado]}`));
  return [acerta && `Fica a no máximo 4 pontos do que você destacou: ${acerta}.`, longe.length ? `O que mais foge do alvo: ${juntar(longe.map(dizer))}.` : "Nenhum atributo foge mais de 5 pontos do alvo."].filter(Boolean).join(" ");
}
/** O que muda em relação à raquete de hoje. */
export function contraAMinha(a: Achado, minha: Record<Lado, Perfil>, atual: Montagem): string {
  const d = diferencas(minha, a.perfil).filter(x => Math.abs(x.valor) >= 3), mais = d.filter(x => x.valor > 0).slice(0, 3), menos = d.filter(x => x.valor < 0).slice(0, 2), m = a.montagem;
  const igual = (l: Lado) => m[l].borracha === atual[l]?.borracha, troca = [m.madeira !== atual.madeira && "a madeira", !igual("fh") ? "a borracha do forehand" : m.fh.esponja !== atual.fh?.esponja && "a espessura no forehand", !igual("bh") ? "a borracha do backhand" : m.bh.esponja !== atual.bh?.esponja && "a espessura no backhand"].filter(Boolean) as string[];
  return [`Troca ${juntar(troca)}.`, mais.length && `Ganha ${juntar(mais.map(dizer))}.`, menos.length && `Perde ${juntar(menos.map(dizer))}.`, !d.length && "Joga quase igual à sua."].filter(Boolean).join(" ");
}
/** A troca entre esta sugestão e a primeira da lista. */
export function contraAPrimeira(a: Achado, primeira: Achado): string {
  const d = diferencas(primeira.perfil, a.perfil), mais = d.find(x => x.valor >= 3), menos = d.find(x => x.valor <= -3), reais = Math.round((a.comprar - primeira.comprar) / 10) * 10, gramas = Math.round(a.peso - primeira.peso);
  const l = [mais && `mais ${dizer(mais)}`, menos && `menos ${dizer(menos)}`, reais && `R$ ${Math.abs(reais)} mais ${reais > 0 ? "cara" : "barata"}`, Math.abs(gramas) >= 2 && `${Math.abs(gramas)} g mais ${gramas > 0 ? "pesada" : "leve"}`].filter(Boolean) as string[];
  return l.length ? `Contra a primeira: ${juntar(l)}.` : "Quase igual à primeira.";
}
