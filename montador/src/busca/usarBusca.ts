import {useCallback, useEffect, useRef, useState} from "react";
import type {Andamento, Pedido, Relatorio} from "./genetico.ts";
import type {Recado} from "./trabalhador.ts";
import Trabalhador from "./trabalhador.ts?worker&inline";

export type Busca = {situacao: "parada" | "andando" | "pronta" | "erro"; andamento: Andamento | null; relatorio: Relatorio | null; pedido: Pedido | null; procurar: (p: Pedido) => void; parar: () => void};
export function usarBusca(): Busca {
  const [estado, mudar] = useState<Omit<Busca, "procurar" | "parar">>({situacao: "parada", andamento: null, relatorio: null, pedido: null}), obra = useRef<Worker | null>(null);
  const encerrar = () => { obra.current?.terminate(); obra.current = null; };
  useEffect(() => encerrar, []);
  const procurar = useCallback((pedido: Pedido) => {
    encerrar();
    const w = obra.current = new Trabalhador();
    mudar({situacao: "andando", andamento: null, relatorio: null, pedido});
    w.onmessage = (e: MessageEvent<Recado>) => {
      if (obra.current !== w) return;                                    // resposta de uma busca que já foi trocada por outra
      const r = e.data;
      if (r.tipo === "andamento") return mudar(s => ({...s, andamento: r.andamento}));
      encerrar();
      mudar(s => r.tipo === "pronto" ? {...s, situacao: "pronta", relatorio: r.relatorio} : {...s, situacao: "erro"});
    };
    w.onerror = () => { encerrar(); mudar(s => ({...s, situacao: "erro"})); };
    w.postMessage(pedido);
  }, []);
  const parar = useCallback(() => { encerrar(); mudar(s => ({...s, situacao: "parada", andamento: null})); }, []);
  return {...estado, procurar, parar};
}
