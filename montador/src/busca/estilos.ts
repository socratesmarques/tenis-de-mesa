// De onde a busca parte no modo Explorar. Os perfis são escolha nossa: o que as nossas fórmulas dão para raquetes típicas de cada estilo, arredondado.
import {ATRIBUTOS, type Atributo, type Perfil} from "../modelo/formulas.ts";
import type {Borracha} from "../modelo/tipos.ts";

/** O que procurar em cada lado. "aderente" são as lisas pegajosas e híbridas; as longas se dividem por ter ou não esponja. */
export const FILTROS = {
  lisa: "Lisa", aderente: "Lisa pegajosa ou híbrida", "pinos-curtos": "Pinos curtos", "pinos-medios": "Pinos médios",
  "longos-com": "Pinos longos com esponja", "longos-sem": "Pinos longos sem esponja", anti: "Anti-spin",
} as const;
export type Filtro = keyof typeof FILTROS;
export function serve(f: Filtro, b: Borracha, mm: number): boolean {
  if (f === "aderente") return b.tipo === "lisa" && (b.familia === "pegajosa" || b.familia === "hibrida");
  if (f === "longos-com" || f === "longos-sem") return b.tipo === "pinos-longos" && (mm > 0) === (f === "longos-com");
  return b.tipo === f;
}

const p = (...v: number[]) => Object.fromEntries(ATRIBUTOS.map((a, i) => [a, v[i]])) as Perfil;
/** O estilo de jogo em que o Explorar abre, pelo que a pessoa disse no perfil do site. Quem joga há menos tempo começa em algo mais fácil. */
export function estiloDoPerfil(estilo: string, nivel: string): string {
  const passo = {iniciante: 0, intermediario: 1, avancado: 2, federado: 3}[nivel] ?? 1;
  return ({ataque: ["all2", "off0", "off1", "off2"], "all-round": ["all0", "all1", "all2", "all2"], defesa: ["def1", "def2", "def2", "def2"]} as Record<string, string[]>)[estilo]?.[passo] ?? "off0";
}
export type Estilo = {id: string; nome: string; resumo: string; fh: Perfil; bh: Perfil; tipos: {fh: Filtro; bh: Filtro}; destaques: {fh: Atributo[]; bh: Atributo[]}};
const e = (id: string, nome: string, resumo: string, fh: Perfil, bh: Perfil, destaques: Atributo[], tipos: Estilo["tipos"] = {fh: "lisa", bh: "lisa"}, doBh = destaques): Estilo => ({id, nome, resumo, fh, bh, tipos, destaques: {fh: destaques, bh: doBh}});
//                                                                                                    vel efe arc con ctr tol ela cat nit
export const ESTILOS: Estilo[] = [
  e("off3", "OFF++", "Tudo na potência. Cobra técnica: perdoa pouco.",                                  p(97, 94, 88, 48, 33, 18, 92, 96, 72), p(96, 90, 84, 50, 34, 19, 93, 97, 70), ["velocidade", "catapulta"]),
  e("off2", "OFF+", "Ataque forte dos dois lados, perto ou longe da mesa.",                             p(93, 93, 88, 48, 36, 20, 85, 94, 66), p(90, 89, 84, 54, 38, 21, 90, 94, 60), ["velocidade", "efeito"]),
  e("off1", "OFF", "Topspin como arma principal, com velocidade de sobra.",                             p(87, 90, 85, 54, 41, 22, 84, 90, 58), p(84, 87, 82, 58, 43, 23, 87, 90, 53), ["efeito", "velocidade"]),
  e("off0", "OFF-", "Ataque com mais mão: a bola fica um pouco mais na raquete.",                       p(79, 86, 80, 59, 47, 26, 80, 84, 48), p(76, 83, 78, 62, 50, 28, 80, 83, 45), ["efeito", "contato"]),
  e("all2", "ALL+", "Ataca quando dá, segura quando precisa.",                                          p(69, 80, 76, 63, 54, 34, 74, 76, 43), p(66, 77, 73, 66, 56, 36, 74, 75, 41), ["efeito", "controle"]),
  e("all1", "ALL", "De tudo um pouco. Bom para quem ainda está achando o seu jogo.",                    p(59, 70, 69, 66, 60, 43, 66, 67, 40), p(56, 67, 67, 69, 63, 45, 65, 65, 38), ["controle"]),
  e("all0", "ALL-", "Pôr a bola na mesa vem primeiro. Bom para aprender os golpes.",                    p(48, 62, 63, 68, 66, 50, 56, 56, 38), p(46, 60, 62, 70, 67, 52, 55, 54, 36), ["controle", "tolerancia"]),
  e("def2", "DEF+", "Defesa moderna: corta de longe e ataca de forehand.",                              p(66, 84, 78, 66, 56, 34, 70, 72, 42), p(12, 8, 10, 70, 90, 97, 24, 8, 35), ["efeito", "controle"], {fh: "lisa", bh: "longos-com"}, ["controle", "tolerancia"]),
  e("def1", "DEF", "Defesa clássica: corte dos dois lados e paciência.",                                p(45, 70, 64, 72, 67, 45, 58, 55, 36), p(8, 7, 9, 72, 94, 98, 22, 6, 28), ["controle", "efeito"], {fh: "lisa", bh: "longos-com"}, ["controle", "tolerancia"]),
  e("def0", "DEF-", "Só devolver: tira a força de tudo o que chega.",                                   p(36, 62, 60, 76, 73, 53, 50, 45, 34), p(4, 5, 7, 90, 97, 99, 20, 3, 26), ["controle", "tolerancia"], {fh: "lisa", bh: "anti"}),
  e("pega", "Pegajosa", "Forehand que agarra a bola, no estilo chinês, e backhand solto.",               p(74, 96, 92, 50, 43, 25, 72, 78, 64), p(88, 89, 84, 54, 40, 21, 88, 92, 56), ["efeito", "arco"], {fh: "aderente", bh: "lisa"}, ["velocidade"]),
];
