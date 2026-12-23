// O palco da raquete: o 3D, os botões de virar e abrir e a lista das camadas.
import {useEffect, useMemo, useRef, useState, type KeyboardEvent} from "react";
import {criarCena, type Cena, type Vista} from "../raquete3d/cena.ts";
import {camadasDa} from "../raquete3d/formas.ts";
import type {Completa} from "../montagem.ts";

const PRETO = "#16171a";
export const CORES = [["#c4202c", "Vermelha"], ["#e2447f", "Rosa"], ["#7b3fb5", "Roxa"], ["#1f8a4c", "Verde"], ["#1f63c4", "Azul"]] as const;
export function Palco({raquete, cor, mudarCor, olhar}: {raquete: Completa; cor: string; mudarCor: (c: string) => void; olhar: {vista: Vista; vez: number}}) {
  const caixa = useRef<HTMLDivElement>(null), numeros = useRef<HTMLDivElement>(null), cena = useRef<Cena | null>(null);
  const [vista, setVista] = useState<Vista>("fh"), [aberta, setAberta] = useState(0), [sem3d, setSem3d] = useState(false);
  const camadas = useMemo(() => raquete.madeira ? camadasDa(raquete.madeira, raquete.fh, raquete.bh, {fh: cor, bh: PRETO}) : [], [raquete, cor]);

  useEffect(() => {
    try {
      cena.current = criarCena(caixa.current!, marcas => {
        const l = numeros.current?.children;
        if (l) for (let i = 0; i < l.length; i++) { const e = l[i] as HTMLElement, m = marcas[i]; e.hidden = !m; if (m) e.style.transform = `translate(${m.x}px,${m.y}px) translate(-50%,-100%)`; }
      });
    } catch { setSem3d(true); }                                         // sem placa de vídeo no navegador: fica a lista das camadas
    return () => { cena.current?.destruir(); cena.current = null; };
  }, []);
  useEffect(() => { cena.current?.montar(raquete.madeira, camadas); }, [raquete.madeira, camadas]);
  useEffect(() => { cena.current?.abrir(aberta); }, [aberta]);
  const virar = (v: Vista) => { setVista(v); cena.current?.ver(v); };
  useEffect(() => { if (olhar.vez) virar(olhar.vista); }, [olhar]);
  const teclas = (e: KeyboardEvent) => {
    const g = ({ArrowLeft: [-.25, 0], ArrowRight: [.25, 0], ArrowUp: [0, -.12], ArrowDown: [0, .12]} as Record<string, number[]>)[e.key];
    if (g) { e.preventDefault(); cena.current?.girar(g[0], g[1]); }
  };

  return <div className="palco">
    <div className="tres" ref={caixa} tabIndex={0} role="img" aria-label={raquete.madeira ? `Raquete em 3D: ${raquete.madeira.nome}${raquete.fh ? `, ${raquete.fh[0].nome} no forehand` : ""}${raquete.bh ? `, ${raquete.bh[0].nome} no backhand` : ""}. As setas do teclado giram.` : "Espaço da raquete. Escolha uma madeira."} onKeyDown={teclas}>
      <div className="numeros" ref={numeros} aria-hidden="true">{camadas.map((c, i) => <b key={i} hidden className={c.lado}>{i + 1}</b>)}</div>
      {!raquete.madeira && <p className="sem-raquete">A raquete aparece aqui quando você escolher a madeira.</p>}
      {sem3d && raquete.madeira && <p className="sem-raquete">Este navegador não conseguiu abrir o 3D. As camadas estão na lista, e o resto funciona igual.</p>}
    </div>
    <div className="controles">
      <div className="opcoes" role="group" aria-label="Lado da raquete"><button aria-pressed={vista === "fh"} onClick={() => virar("fh")}>Forehand</button><button aria-pressed={vista === "bh"} onClick={() => virar("bh")}>Backhand</button></div>
      <label className="abrir"><span>Abrir as camadas</span><input type="range" min={0} max={1} step={.01} value={aberta} onChange={e => setAberta(+e.target.value)} disabled={!raquete.madeira}/></label>
      <div className="cores" role="group" aria-label="Cor da borracha do forehand">{CORES.map(([c, nome]) => <button key={c} style={{background: c}} aria-label={nome} title={nome} aria-pressed={cor === c} onClick={() => mudarCor(c)}/>)}</div>
    </div>
    {(aberta > .5 || sem3d) && camadas.length > 0 && <div className="camadas"><ol>{camadas.map((c, i) => <li key={i}><i style={{background: c.cor}}/><span>{c.nome}</span><em>{c.mm.toLocaleString("pt-BR", {maximumFractionDigits: 1, minimumFractionDigits: 1})} mm</em></li>)}</ol>
      <p>A espessura da madeira é a do catálogo. A divisão entre as lâminas é típica, não medida: os fabricantes não publicam cada uma.</p></div>}
  </div>;
}
