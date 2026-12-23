// No site a busca vem num arquivo à parte, porque a regra de segurança de lá só deixa rodar programa que vem do próprio site.
import {site} from "../ambiente.ts";

export const abrirTrabalhador = (): Worker => new Worker(site!.trabalhador);
