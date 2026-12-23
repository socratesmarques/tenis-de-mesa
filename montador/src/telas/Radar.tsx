// O radar dos nove atributos. Com `mudar`, os pontos do alvo se arrastam com o dedo, o mouse ou as setas do teclado.
import {useRef, type KeyboardEvent, type PointerEvent} from "react";
import {NOMES} from "../busca/explicar.ts";
import {ATRIBUTOS, type Atributo, type Perfil} from "../modelo/formulas.ts";

export type Serie = {nome: string; perfil: Perfil; tipo: "fh" | "bh" | "antes" | "achado"};
type Alvo = {perfil: Perfil; lado: "fh" | "bh"; nome: string; mudar: (a: Atributo, v: number) => void; destaques: Atributo[]};
const CX = 200, CY = 178, R = 126, angulo = (i: number) => -Math.PI / 2 + i * 2 * Math.PI / ATRIBUTOS.length;
const ponto = (i: number, v: number) => [CX + Math.cos(angulo(i)) * R * v / 100, CY + Math.sin(angulo(i)) * R * v / 100];
const linha = (p: Perfil) => ATRIBUTOS.map((a, i) => ponto(i, p[a]).map(n => n.toFixed(1)).join(",")).join(" ");
const CURTO: Record<Atributo, string[]> = {...Object.fromEntries(ATRIBUTOS.map(a => [a, [NOMES[a]]])) as Record<Atributo, string[]>, contato: ["Tempo de ", "contato"]};

export function Radar({series, alvo, titulo}: {series: Serie[]; alvo?: Alvo; titulo: string}) {
  const svg = useRef<SVGSVGElement>(null);
  const puxar = (i: number) => (e: PointerEvent<SVGGElement>) => {
    if (e.type === "pointerdown") { e.currentTarget.setPointerCapture(e.pointerId); e.currentTarget.focus({preventScroll: true}); }
    else if (!e.currentTarget.hasPointerCapture(e.pointerId)) return;
    const c = svg.current!.getBoundingClientRect(), k = 400 / c.width, x = (e.clientX - c.left) * k - CX, y = (e.clientY - c.top) * k - CY;
    alvo!.mudar(ATRIBUTOS[i], Math.round(Math.min(99, Math.max(1, (x * Math.cos(angulo(i)) + y * Math.sin(angulo(i))) / R * 100))));
  };
  const teclar = (a: Atributo) => (e: KeyboardEvent) => {
    const passo = ({ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1, PageUp: 10, PageDown: -10} as Record<string, number>)[e.key];
    if (!passo) return;
    e.preventDefault();
    alvo!.mudar(a, Math.min(99, Math.max(1, Math.round(alvo!.perfil[a]) + passo)));
  };
  return <svg ref={svg} className="radar" viewBox="0 0 400 356" role={alvo ? "group" : "img"} aria-label={titulo}>
    {[25, 50, 75, 100].map(v => <polygon key={v} className="teia" points={ATRIBUTOS.map((_, i) => ponto(i, v).join(",")).join(" ")}/>)}
    {ATRIBUTOS.map((a, i) => <line key={a} className="teia" x1={CX} y1={CY} x2={ponto(i, 100)[0]} y2={ponto(i, 100)[1]}/>)}
    {alvo && <polygon className={`alvo ${alvo.lado}`} points={linha(alvo.perfil)}/>}
    {series.map(s => <polygon key={s.tipo + s.nome} className={`serie ${s.tipo}`} points={linha(s.perfil)}/>)}
    {series.filter(s => s.tipo !== "antes").map(s => ATRIBUTOS.map((a, i) => <circle key={s.tipo + a} className={`no ${s.tipo}`} cx={ponto(i, s.perfil[a])[0]} cy={ponto(i, s.perfil[a])[1]} r={alvo ? 2.6 : 3.6}/>))}
    {ATRIBUTOS.map((a, i) => {
      const x = CX + Math.cos(angulo(i)) * (R + 17), y = CY + Math.sin(angulo(i)) * (R + 17), lado = Math.abs(Math.cos(angulo(i))) < .2 ? "middle" : Math.cos(angulo(i)) > 0 ? "start" : "end", l = CURTO[a];
      return <text key={a} className={alvo?.destaques.includes(a) ? "destacado" : undefined} x={x} y={y + (l.length > 1 ? -4 : 5) + (i === 0 ? -5 : 0)} textAnchor={lado}>{l.map((t, k) => <tspan key={t} x={x} dy={k ? 16 : 0}>{t}</tspan>)}</text>;
    })}
    {alvo && ATRIBUTOS.map((a, i) => {
      const [x, y] = ponto(i, alvo.perfil[a]);
      return <g key={a} className={`pega ${alvo.lado}`} role="slider" tabIndex={0} aria-label={`${NOMES[a]} no ${alvo.nome}`} aria-valuemin={1} aria-valuemax={99} aria-valuenow={Math.round(alvo.perfil[a])} onPointerDown={puxar(i)} onPointerMove={puxar(i)} onKeyDown={teclar(a)}>
        <circle className="toque" cx={x} cy={y} r={19}/><circle className="bolinha" cx={x} cy={y} r={7}/></g>;
    })}
  </svg>;
}
