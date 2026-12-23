// Peças pequenas usadas em várias telas.
import type {ReactNode} from "react";
import {FONTES} from "../dados/catalogo.ts";
import type {Valor} from "../modelo/tipos.ts";

export const numero = (v: number, casas = 1) => v.toLocaleString("pt-BR", {maximumFractionDigits: casas});
/** Um número com a marca de estimado, quando for: o ≈ e o porquê ao passar o mouse, dito também para leitor de tela. */
export function Dado({v, children}: {v: Valor<unknown> | null; children: ReactNode}) {
  if (!v) return <span className="nada">não informado</span>;
  return v.estimado ? <span className="estimado" title={`Estimado: ${v.estimado}`}>≈ {children}<span className="so-leitor"> (estimado)</span></span> : <>{children}</>;
}
export function Origem({v}: {v: Valor<unknown> | null}) {
  if (!v) return <>O fabricante não informa.</>;
  const f = v.fonte ? FONTES[v.fonte] : null;
  return <>{f ? <a href={f.url} target="_blank" rel="noreferrer">{f.nome}</a> : <>Estimado: {v.estimado}.</>}{v.nota ? ` ${v.nota}` : ""}</>;
}
/** Duas pontas de uma faixa, do menor ao maior valor. */
export function Faixa({nome, de, ate, valor, mudar, passo = 1, mostrar = numero}: {nome: string; de: number; ate: number; valor: [number, number]; mudar: (v: [number, number]) => void; passo?: number; mostrar?: (n: number) => string}) {
  const [a, b] = valor, p = (v: number) => (v - de) / (ate - de) * 100;
  return <fieldset className="faixa"><legend>{nome} <b>{a === de && b === ate ? "tudo" : `${mostrar(a)} a ${mostrar(b)}`}</b></legend>
    <div style={{"--a": `${p(a)}%`, "--b": `${p(b)}%`} as React.CSSProperties}>
      <input type="range" min={de} max={ate} step={passo} value={a} aria-label={`${nome}, mínimo`} onChange={e => mudar([Math.min(+e.target.value, b), b])}/>
      <input type="range" min={de} max={ate} step={passo} value={b} aria-label={`${nome}, máximo`} onChange={e => mudar([a, Math.max(+e.target.value, a)])}/></div></fieldset>;
}
export function Opcoes<T extends string>({nome, valor, lista, mudar}: {nome: string; valor: T; lista: [T, string][]; mudar: (v: T) => void}) {
  return <div className="opcoes" role="group" aria-label={nome}>{lista.map(([v, t]) => <button key={v} type="button" aria-pressed={v === valor} onClick={() => mudar(v)}>{t}</button>)}</div>;
}
