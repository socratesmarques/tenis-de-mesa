// Quem abre a busca fora da tela. No arquivo de dois cliques, o programa dela vai dentro do próprio arquivo.
import Trabalhador from "./trabalhador.ts?worker&inline";

export const abrirTrabalhador = (): Worker => new Trabalhador();
