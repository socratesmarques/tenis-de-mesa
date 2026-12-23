// Onde o montador está rodando: sozinho, no arquivo de dois cliques, ou dentro do site do AI Table Tennis, com a conta da pessoa.
import type {Montagem} from "./modelo/tipos.ts";

export type Guardada = {montagem: Montagem; cor: string};
export type Site = {guardada: Guardada | null; estilo: string; nivel: string; caneta: boolean; guardar: string; trabalhador: string; perfil: string};
export let site: Site | null = null;
export const entrarNoSite = (s: Site) => { site = s; };

/** Manda a raquete para a conta. Só vale se o site responder que guardou: sem entrar na conta, ele manda para a tela de login. */
export async function guardarNaConta(g: Guardada): Promise<boolean> {
  try {
    const r = await fetch(site!.guardar, {method: "POST", redirect: "manual", body: JSON.stringify(g), headers: {"Content-Type": "application/json", "X-CSRFToken": document.querySelector<HTMLMetaElement>("meta[name=csrf]")!.content}});
    return r.ok && (await r.json()).guardada === true;
  } catch { return false; }
}
