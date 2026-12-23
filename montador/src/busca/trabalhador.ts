// A busca roda aqui, fora da tela: a raquete continua girando e os botões continuam respondendo.
import {BORRACHAS, CLASSES, MADEIRAS, reais} from "../dados/catalogo.ts";
import {buscar, type Andamento, type Pedido, type Relatorio} from "./genetico.ts";

export type Recado = {tipo: "andamento"; andamento: Andamento} | {tipo: "pronto"; relatorio: Relatorio} | {tipo: "erro"; texto: string};
const mandar = (r: Recado) => (self as unknown as Worker).postMessage(r);
self.onmessage = (e: MessageEvent<Pedido>) => {
  try {
    const relatorio = buscar({borrachas: BORRACHAS, madeiras: [...MADEIRAS, ...CLASSES], reais}, e.data, andamento => mandar({tipo: "andamento", andamento}));
    mandar({tipo: "pronto", relatorio});
  } catch (erro) { mandar({tipo: "erro", texto: String(erro)}); }
};
