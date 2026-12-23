// A janela de escolher uma peça: busca por nome ou apelido, tipo e marca.
import {useEffect, useRef, useState} from "react";
import {BORRACHAS, CLASSES, FAMILIAS, MADEIRAS, MARCAS, TIPOS, durezaCurta, precoCurto, procurar} from "../dados/catalogo.ts";
import type {Borracha, Madeira, Tipo} from "../modelo/tipos.ts";
import {numero} from "./pecas.tsx";

type Props = {o: "madeira" | "fh" | "bh"; atual: string | null; escolher: (id: string) => void; fechar: () => void};
export function Escolher({o, atual, escolher, fechar}: Props) {
  const janela = useRef<HTMLDialogElement>(null), campo = useRef<HTMLInputElement>(null), [texto, setTexto] = useState(""), [marca, setMarca] = useState(""), [tipo, setTipo] = useState<Tipo | "">("");
  const deMadeira = o === "madeira";
  // no computador, já pronto para digitar; no celular, o teclado cobriria a lista
  useEffect(() => { janela.current!.showModal(); if (matchMedia("(hover: hover)").matches) campo.current?.focus(); else janela.current!.focus(); }, []);
  const ordem = <T extends {marca: string; nome: string; popular: boolean}>(l: T[]) => texto ? l : [...l].sort((a, b) => +b.popular - +a.popular || a.marca.localeCompare(b.marca) || a.nome.localeCompare(b.nome));
  const madeiras = deMadeira ? ordem(procurar(MADEIRAS, texto).filter(m => !marca || m.marca === marca)) : [], classes = deMadeira && !marca ? procurar(CLASSES, texto) : [];
  const borrachas = deMadeira ? [] : ordem(procurar(BORRACHAS, texto).filter(b => (!marca || b.marca === marca) && (!tipo || b.tipo === tipo)));
  const item = (x: {id: string; marca: string; nome: string}, detalhe: string, preco: string) => <li key={x.id}><button type="button" aria-current={x.id === atual || undefined} onClick={() => { escolher(x.id); janela.current!.close(); }}>
    <span><b>{x.nome}</b><small>{x.marca}</small></span><span className="detalhe">{detalhe}</span><em>{preco}</em></button></li>;
  const daMadeira = (m: Madeira) => item(m, `${m.classe}, ${m.fibra ? `${m.camadas} lâminas e fibra ${m.posicaoDaFibra}` : `${m.camadas} lâminas, só madeira`}, ${numero(m.peso.valor)} g`, m.generica ? "" : precoCurto(m.preco));
  const daBorracha = (b: Borracha) => item(b, `${TIPOS[b.tipo]}${b.tipo === "lisa" ? ` ${FAMILIAS[b.familia].toLowerCase()}` : ""}${`, ${durezaCurta(b)}`}`, precoCurto(b.preco));
  return <dialog ref={janela} tabIndex={-1} className="escolher" onClose={fechar} onClick={e => { if (e.target === janela.current) janela.current!.close(); }} aria-labelledby="titulo-escolher">
    <div className="topo-escolher"><h2 id="titulo-escolher">{deMadeira ? "Escolha a madeira" : `Borracha do ${o === "fh" ? "forehand" : "backhand"}`}</h2><button type="button" className="fraco" onClick={() => janela.current!.close()}>Fechar</button>
      <input type="search" placeholder={deMadeira ? "Viscaria, Clipper, Korbel" : "T05, Rakza 7, Fastarc G-1"} aria-label="Procurar pelo nome" value={texto} onChange={e => setTexto(e.target.value)} ref={campo}/>
      <select aria-label="Marca" value={marca} onChange={e => setMarca(e.target.value)}><option value="">Todas as marcas</option>{MARCAS.filter(m => (deMadeira ? MADEIRAS : BORRACHAS).some(x => x.marca === m)).map(m => <option key={m}>{m}</option>)}</select>
      {!deMadeira && <select aria-label="Tipo" value={tipo} onChange={e => setTipo(e.target.value as Tipo | "")}><option value="">Todos os tipos</option>{Object.entries(TIPOS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>}
    </div>
    <div className="rolagem">
      <ul className="itens">{madeiras.map(daMadeira)}{borrachas.map(daBorracha)}</ul>
      {classes.length > 0 && <><h3>Não achou a sua? Use a classe dela</h3><p className="nota">São madeiras genéricas, com valores típicos de cada classe. A classe costuma vir escrita no cabo.</p><ul className="itens">{classes.map(m => item({...m, marca: m.descricao!}, `${numero(m.peso.valor)} g`, ""))}</ul></>}
      {!madeiras.length && !classes.length && !borrachas.length && <p className="nota">Nada com esse nome. {deMadeira ? "Apague a busca para ver as madeiras genéricas." : "Tente outra marca ou só uma parte do nome."}</p>}
    </div>
  </dialog>;
}
