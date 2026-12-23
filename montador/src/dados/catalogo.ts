// O catálogo que as telas e a busca usam: os arquivos JSON mais o que se calcula uma vez só.
import borrachasJson from "./borrachas.json" with {type: "json"};
import cambioJson from "./cambio.json" with {type: "json"};
import classesJson from "./classes.json" with {type: "json"};
import fontesJson from "./fontes.json" with {type: "json"};
import madeirasJson from "./madeiras.json" with {type: "json"};
import {durezaESN, emReais} from "../modelo/formulas.ts";
import type {Borracha, Madeira, Tipo, Valor} from "../modelo/tipos.ts";

export const BORRACHAS = borrachasJson as unknown as Borracha[];
export const MADEIRAS = madeirasJson as unknown as Madeira[];
export const CLASSES = classesJson as unknown as Madeira[];
export const FONTES = fontesJson as Record<string, {nome: string; url: string; visto: string}>;
export const CAMBIO = cambioJson;

const porId = <T extends {id: string}>(l: T[]) => new Map(l.map(x => [x.id, x]));
const borrachas = porId(BORRACHAS), madeiras = porId([...MADEIRAS, ...CLASSES]);
export const borracha = (id: string) => borrachas.get(id);
export const madeira = (id: string) => madeiras.get(id);

export const reais = (p: Valor) => emReais(p, CAMBIO.reais);
export const emDinheiro = (v: number) => `R$ ${Math.round(v).toLocaleString("pt-BR")}`;
/** O preço em reais, com ≈ quando ele é estimativa nossa, e a dureza ESN, com ≈ quando a conversão não vem do fabricante. */
export const precoCurto = (p: Valor) => (p.estimado ? "≈ " : "") + emDinheiro(reais(p));
export const durezaCurta = (b: Borracha) => b.dureza ? `${b.dureza.estimado || !["esn", "nittaku"].includes(b.dureza.escala ?? "") ? "≈ " : ""}${durezaESN(b.dureza, b.tipo).toLocaleString("pt-BR")}° ESN` : "sem esponja";
const SIMBOLO: Record<string, string> = {USD: "US$ ", EUR: "€ ", JPY: "¥ ", BRL: "R$ "};
export const precoLa = (p: Valor) => SIMBOLO[p.moeda ?? "BRL"] + p.valor.toLocaleString("pt-BR", {minimumFractionDigits: p.moeda === "JPY" ? 0 : 2, maximumFractionDigits: 2});

export const TIPOS: Record<Tipo, string> = {lisa: "Lisa", "pinos-curtos": "Pinos curtos", "pinos-medios": "Pinos médios", "pinos-longos": "Pinos longos", anti: "Anti-spin"};
export const FAMILIAS = {tensor: "Tensor", hibrida: "Híbrida", pegajosa: "Pegajosa", classica: "Clássica"};
const emOrdem = (l: string[]) => [...new Set(l)].sort((a, b) => a.localeCompare(b, "pt-BR"));
export const MARCAS = emOrdem([...BORRACHAS, ...MADEIRAS].map(x => x.marca));

/** Texto sem acento nem maiúscula, para a busca achar "acústic", "T05" e "tenergy 05" do mesmo jeito. */
export const chave = (t: string) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "");
export function procurar<T extends {marca: string; nome: string; apelidos: string[]; popular: boolean}>(lista: T[], texto: string): T[] {
  const partes = texto.trim().split(/\s+/).map(chave).filter(Boolean);
  if (!partes.length) return lista;
  const inteiro = chave(texto), pontos = (x: T) => {
    const nome = chave(x.nome), tudo = chave(x.marca) + " " + nome + " " + x.apelidos.map(chave).join(" ");
    if (!partes.every(p => tudo.includes(p)) && !(chave(x.marca) + nome).includes(inteiro)) return 0;
    return (x.apelidos.some(a => chave(a) === inteiro) ? 8 : 0) + (nome === inteiro ? 6 : 0) + (nome.startsWith(inteiro) ? 3 : 0) + (x.popular ? 1 : 0) + 1;
  };
  return lista.map(x => [pontos(x), x] as const).filter(([p]) => p).sort((a, b) => b[0] - a[0]).map(([, x]) => x);
}
