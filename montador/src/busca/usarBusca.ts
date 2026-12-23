import {useCallback, useEffect, useRef, useState} from "react";
import {BORRACHAS, CLASSES, MADEIRAS, reais} from "../dados/catalogo.ts";
import {buscar, type Andamento, type Pedido, type Relatorio} from "./genetico.ts";
import type {Recado} from "./trabalhador.ts";
import Trabalhador from "./trabalhador.ts?worker&inline";

export type Busca = {situacao: "parada" | "andando" | "pronta" | "erro"; andamento: Andamento | null; relatorio: Relatorio | null; pedido: Pedido | null; procurar: (p: Pedido) => void; parar: () => void};
export function usarBusca(): Busca {
  const [estado, mudar] = useState<Omit<Busca, "procurar" | "parar">>({situacao: "parada", andamento: null, relatorio: null, pedido: null}), obra = useRef<Worker | null>(null);
  const encerrar = () => { obra.current?.terminate(); obra.current = null; };
  useEffect(() => encerrar, []);
  const procurar = useCallback((pedido: Pedido) => {
    encerrar();
    mudar({situacao: "andando", andamento: null, relatorio: null, pedido});
    // alguns navegadores e janelas de prévia não deixam abrir um worker: aí a busca roda aqui mesmo, e a tela para por um instante
    const aqui = () => setTimeout(() => {
      try { const relatorio = buscar({borrachas: BORRACHAS, madeiras: [...MADEIRAS, ...CLASSES], reais}, pedido); mudar(s => s.pedido === pedido ? {...s, situacao: "pronta", relatorio} : s); } catch { mudar(s => ({...s, situacao: "erro"})); }
    }, 60);
    let w: Worker, falou = false;
    try { w = obra.current = new Trabalhador(); } catch { aqui(); return; }
    w.onmessage = (e: MessageEvent<Recado>) => {
      if (obra.current !== w) return;                                    // resposta de uma busca que já foi trocada por outra
      falou = true;
      const r = e.data;
      if (r.tipo === "andamento") return mudar(s => ({...s, andamento: r.andamento}));
      encerrar();
      mudar(s => r.tipo === "pronto" ? {...s, situacao: "pronta", relatorio: r.relatorio} : {...s, situacao: "erro"});
    };
    w.onerror = () => { if (obra.current !== w) return; encerrar(); if (falou) mudar(s => ({...s, situacao: "erro"})); else aqui(); };
    w.postMessage(pedido);
  }, []);
  const parar = useCallback(() => { encerrar(); mudar(s => ({...s, situacao: "parada", andamento: null})); }, []);
  return {...estado, procurar, parar};
}
