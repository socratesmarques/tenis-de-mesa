// Os catálogos de borrachas e de madeiras: busca, filtros, detalhes com a fonte de cada valor e comparação lado a lado.
import {Fragment, useMemo, useState, type ReactNode} from "react";
import {NOMES} from "../busca/explicar.ts";
import {BORRACHAS, borracha, emDinheiro, FAMILIAS, madeira, MADEIRAS, precoLa, procurar, reais, TIPOS} from "../dados/catalogo.ts";
import {ATRIBUTOS, avaliarLado, durezaESN, pesoDaBorracha, reacaoDa, type Resultado} from "../modelo/formulas.ts";
import type {Borracha, Lado, Madeira, Tipo, Valor} from "../modelo/tipos.ts";
import {esponjaPerto} from "../montagem.ts";
import {Dado, Faixa, numero, Opcoes, Origem} from "./pecas.tsx";
import {Radar, type Serie} from "./Radar.tsx";

// todas as borrachas na mesma madeira e todas as madeiras com a mesma borracha: só assim as notas se comparam
const BASE = madeira("generica-all-mais")!, PROVA = borracha("yasaka-rakza-7")!, PROVA_MM = PROVA.espessuras.valor[esponjaPerto(PROVA, 2)];
type LinhaB = {b: Borracha; r: Resultado; geral: number; esn: number | null; reais: number; mm: string};
type LinhaM = {m: Madeira; r: Resultado; reais: number; reacao: number};
const LINHAS_B: LinhaB[] = BORRACHAS.map(b => { const e = b.espessuras.valor[esponjaPerto(b, 2)], r = avaliarLado(b, e, BASE), p = r.perfil; return {b, r, geral: (p.velocidade + p.efeito + p.controle) / 3, esn: b.dureza ? durezaESN(b.dureza, b.tipo) : null, reais: reais(b.preco), mm: e.rotulo}; });
const LINHAS_M: LinhaM[] = MADEIRAS.map(m => ({m, r: avaliarLado(PROVA, PROVA_MM, m), reais: reais(m.preco), reacao: reacaoDa(m)}));
const cem: [number, number] = [0, 100], naFaixa = (v: number, [a, b]: [number, number]) => v >= a && v <= b;
const topo = (l: {reais: number}[]) => Math.ceil(Math.max(...l.map(x => x.reais)) / 100) * 100;
const COR = ["fh", "bh", "achado"] as const;

type Coluna<T> = {id: string; nome: string; valor: (x: T) => number | string; mostrar: (x: T) => ReactNode; desce?: boolean};
type Item = {id: string; nome: string; marca: string};
function Tabela<T>({linhas, colunas, item, ficha, comparar, alternar, usar}: {linhas: T[]; colunas: Coluna<T>[]; item: (x: T) => Item; ficha: (x: T) => ReactNode; comparar: string[]; alternar: (id: string) => void; usar: (x: T) => ReactNode}) {
  const [ordem, setOrdem] = useState<{id: string; desce: boolean} | null>(null), [aberta, setAberta] = useState<string | null>(null);
  const lista = useMemo(() => { const c = colunas.find(x => x.id === ordem?.id); return c ? [...linhas].sort((a, b) => { const x = c.valor(a), y = c.valor(b), d = typeof x === "string" ? x.localeCompare(String(y), "pt-BR") : x - (y as number); return ordem!.desce ? -d : d; }) : linhas; }, [linhas, ordem]);
  const ordenar = (c: Coluna<T>) => setOrdem(o => o?.id === c.id ? {id: c.id, desce: !o.desce} : {id: c.id, desce: c.desce ?? true});
  return <><label className="ordenar">Ordenar por<select value={ordem?.id ?? ""} onChange={e => { const c = colunas.find(x => x.id === e.target.value); setOrdem(c ? {id: c.id, desce: c.desce ?? true} : null); }}><option value="">Mais usadas</option>{colunas.map(c => <option key={c.id} value={c.id}>{c.nome}</option>)}</select></label>
    <table className="catalogo"><thead><tr>{colunas.map(c => <th key={c.id} scope="col" aria-sort={ordem?.id === c.id ? ordem.desce ? "descending" : "ascending" : undefined}><button type="button" onClick={() => ordenar(c)}>{c.nome}</button></th>)}<th scope="col"><span className="so-leitor">Comparar</span></th></tr></thead>
      <tbody>{lista.map(x => { const i = item(x), sim = comparar.includes(i.id); return <Fragment key={i.id}>
        <tr className={aberta === i.id ? "aberta" : undefined}>{colunas.map((c, k) => k ? <td key={c.id} data-nome={c.nome}>{c.mostrar(x)}</td> : <th key={c.id} scope="row"><button type="button" aria-expanded={aberta === i.id} onClick={() => setAberta(aberta === i.id ? null : i.id)}><b>{i.nome}</b><small>{i.marca}</small></button></th>)}
          <td className="comparar" data-nome="Comparar"><label><input type="checkbox" checked={sim} disabled={!sim && comparar.length >= 3} onChange={() => alternar(i.id)} aria-label={`Comparar ${i.nome}`}/><span aria-hidden="true">Comparar</span></label></td></tr>
        {aberta === i.id && <tr className="ficha"><td colSpan={colunas.length + 1}>{ficha(x)}<div className="usar">{usar(x)}</div></td></tr>}</Fragment>; })}</tbody></table></>;
}
const Linha = ({nome, v, children}: {nome: string; v: Valor<unknown> | null; children: ReactNode}) => <tr><th scope="row">{nome}</th><td><Dado v={v}>{children}</Dado></td><td className="origem"><Origem v={v}/></td></tr>;
const Ficha = ({children}: {children: ReactNode}) => <table className="valores"><thead><tr><th scope="col">O que</th><th scope="col">Valor</th><th scope="col">De onde vem</th></tr></thead><tbody>{children}</tbody></table>;
const REGUA: Record<string, string> = {butterfly: "régua da Butterfly", "butterfly-pinos": "régua de pinos da Butterfly", nittaku: "régua da Nittaku", yasaka: "régua da Yasaka, até 100", tibhar: "régua da Tibhar", spinlord: "régua da SpinLord", stiga: "régua da Stiga, até 10", comum: "nossa régua", esn: "ESN"};
/** O mesmo valor, marcado como aproximado quando passou por uma conversão que não é do fabricante. */
const convertido = (v: Valor, exatas: string[]): Valor => v.estimado || exatas.includes(v.escala ?? "") ? v : {...v, estimado: `convertido da ${REGUA[v.escala ?? ""] ?? "descrição do fabricante"}`};
const emESN = (b: Borracha) => convertido(b.dureza!, ["esn", "nittaku"]), naReacao = (m: Madeira) => convertido(m.reacao, ["butterfly"]);
const comRegua = (v: Valor) => v.texto ?? `${numero(v.valor, 2)}${v.escala && REGUA[v.escala] ? `, ${REGUA[v.escala]}` : ""}`;

function Comparacao({series, linhas, nomes, fechar, nota}: {series: Serie[]; linhas: [string, ReactNode[]][]; nomes: string[]; fechar: () => void; nota: string}) {
  return <section className="comparacao" aria-label="Comparação lado a lado"><div className="noite"><Radar series={series} titulo={`Comparação de ${nomes.join(", ")}`}/><p className="legenda">{series.map(s => <span key={s.nome} className={s.tipo}>{s.nome}</span>)}</p></div>
    <div><div className="cabeca-da-comparacao"><h2>Lado a lado</h2><button type="button" className="fraco" onClick={fechar}>Fechar</button></div>
      <div className="rola"><table><thead><tr><td/>{nomes.map((n, i) => <th key={n} scope="col"><i className={COR[i]}/>{n}</th>)}</tr></thead><tbody>{ATRIBUTOS.map(a => { const v = series.map(s => Math.round(s.perfil[a])), m = Math.max(...v); return <tr key={a}><th scope="row">{NOMES[a]}</th>{v.map((x, i) => <td key={i} className={x === m && v.length > 1 ? "maior" : undefined}>{x}</td>)}</tr>; })}
        {linhas.map(([n, l]) => <tr key={n}><th scope="row">{n}</th>{l.map((x, i) => <td key={i}>{x}</td>)}</tr>)}</tbody></table></div><p className="nota">{nota}</p></div></section>;
}
function useComparar() {
  const [ids, setIds] = useState<string[]>([]), [ver, setVer] = useState(false);
  return {ids, ver: ver && ids.length > 1, abrir: () => setVer(true), fechar: () => setVer(false), limpar: () => { setIds([]); setVer(false); }, alternar: (id: string) => setIds(l => l.includes(id) ? l.filter(x => x !== id) : l.length < 3 ? [...l, id] : l)};
}
const Barra = ({c}: {c: ReturnType<typeof useComparar>}) => c.ids.length > 0 && !c.ver ? <div className="bandeja" role="status"><p>{c.ids.length === 1 ? "1 escolhida. Marque mais uma para comparar." : `${c.ids.length} escolhidas`}</p>{c.ids.length > 1 && <button type="button" className="principal" onClick={() => { c.abrir(); scrollTo({top: 0}); }}>Comparar</button>}<button type="button" className="fraco" onClick={c.limpar}>Limpar</button></div> : null;
const Contagem = ({n, de, limpar}: {n: number; de: number; limpar: () => void}) => <p className="contagem" role="status">{n === de ? `${de} no catálogo.` : <>{n} de {de}. <button type="button" className="em-texto" onClick={limpar}>Limpar filtros</button></>}</p>;

export function Borrachas({usar}: {usar: (id: string, l: Lado) => void}) {
  const TETO = topo(LINHAS_B), zero = {texto: "", marca: "", tipo: "" as Tipo | "", familia: "" as Borracha["familia"] | "", vel: cem, efe: cem, ctr: cem, dur: [30, 60] as [number, number], preco: [0, TETO] as [number, number]};
  const [f, setF] = useState(zero), c = useComparar(), muda = (p: Partial<typeof zero>) => setF(x => ({...x, ...p}));
  const linhas = useMemo(() => {
    const ordem = f.texto ? new Map(procurar(BORRACHAS, f.texto).map((b, i) => [b.id, i])) : null, todaDureza = f.dur[0] === 30 && f.dur[1] === 60;
    const l = LINHAS_B.filter(x => (!ordem || ordem.has(x.b.id)) && (!f.marca || x.b.marca === f.marca) && (!f.tipo || x.b.tipo === f.tipo) && (!f.familia || x.b.familia === f.familia) && naFaixa(x.r.perfil.velocidade, f.vel) && naFaixa(x.r.perfil.efeito, f.efe) && naFaixa(x.r.perfil.controle, f.ctr) && (todaDureza || (x.esn !== null && naFaixa(x.esn, f.dur))) && naFaixa(x.reais, f.preco));
    return l.sort((a, b) => ordem ? ordem.get(a.b.id)! - ordem.get(b.b.id)! : +b.b.popular - +a.b.popular);
  }, [f]);
  const nota = (id: string, nome: string, valor: (x: LinhaB) => number): Coluna<LinhaB> => ({id, nome, valor, mostrar: x => <span className="nota-barra"><i style={{width: `${valor(x)}%`}}/>{Math.round(valor(x))}</span>});
  const colunas: Coluna<LinhaB>[] = [{id: "nome", nome: "Borracha", valor: x => x.b.nome, mostrar: x => x.b.nome, desce: false}, nota("vel", "Velocidade", x => x.r.perfil.velocidade), nota("efe", "Efeito", x => x.r.perfil.efeito), nota("ctr", "Controle", x => x.r.perfil.controle), nota("geral", "Geral", x => x.geral),
    {id: "dur", nome: "Dureza ESN", valor: x => x.esn ?? 0, mostrar: x => x.b.dureza ? <Dado v={emESN(x.b)}>{numero(x.esn!)}°</Dado> : <span className="nada">sem esponja</span>}, {id: "tipo", nome: "Tipo", valor: x => TIPOS[x.b.tipo] + x.b.familia, mostrar: x => <>{TIPOS[x.b.tipo]}{x.b.tipo === "lisa" && <small> {FAMILIAS[x.b.familia].toLowerCase()}</small>}</>, desce: false},
    {id: "preco", nome: "Preço", valor: x => x.reais, mostrar: x => <Dado v={x.b.preco}>{emDinheiro(x.reais)}</Dado>, desce: false}];
  const ficha = ({b}: LinhaB) => <Ficha><Linha nome="Velocidade" v={b.velocidade}>{comRegua(b.velocidade)}</Linha><Linha nome="Efeito" v={b.efeito}>{comRegua(b.efeito)}</Linha>{b.controle && <Linha nome="Controle" v={b.controle}>{comRegua(b.controle)}</Linha>}{b.arco && <Linha nome="Arco" v={b.arco}>{comRegua(b.arco)}</Linha>}
    {b.dureza ? <Linha nome="Dureza da esponja" v={b.dureza}>{comRegua(b.dureza)}</Linha> : <tr><th scope="row">Dureza da esponja</th><td>sem esponja</td><td className="origem">Esta borracha é só a folha de pinos.</td></tr>}<Linha nome="Espessuras" v={b.espessuras}>{b.espessuras.valor.map(e => e.rotulo).join("; ")}</Linha><Linha nome="Preço" v={b.preco}>{precoLa(b.preco)}</Linha></Ficha>;
  const vistas = c.ids.map(id => LINHAS_B.find(x => x.b.id === id)!);
  return <section className="tela dentro"><header className="cabeca"><h1>Borrachas</h1><p>As notas são da nossa simulação, com todas na mesma madeira e com esponja perto de 2 mm, porque cada marca usa uma régua. Toque no nome para ver os números do fabricante e a fonte.</p></header>
    {c.ver && <Comparacao fechar={c.fechar} nomes={vistas.map(x => x.b.nome)} series={vistas.map((x, i) => ({nome: x.b.nome, perfil: x.r.perfil, tipo: COR[i]}))} nota="Todas na mesma madeira genérica (Allround rápida), com a esponja mais perto de 2 mm." linhas={[["Tipo", vistas.map(x => `${TIPOS[x.b.tipo]}${x.b.tipo === "lisa" ? ` ${FAMILIAS[x.b.familia].toLowerCase()}` : ""}`)], ["Dureza ESN", vistas.map(x => x.b.dureza ? <Dado v={emESN(x.b)}>{numero(x.esn!)}°</Dado> : "sem esponja")], ["Esponja usada", vistas.map(x => x.mm)], ["Peso cortada", vistas.map(x => `≈ ${numero(pesoDaBorracha(x.b, x.b.espessuras.valor[esponjaPerto(x.b, 2)], BASE), 0)} g`)], ["Preço", vistas.map(x => <Dado v={x.b.preco}>{emDinheiro(x.reais)}</Dado>)]]}/>}
    <div className="filtros"><input type="search" placeholder="Nome ou apelido: T05, Rakza, Fastarc" aria-label="Procurar borracha" value={f.texto} onChange={e => muda({texto: e.target.value})}/>
      <Opcoes nome="Tipo" valor={f.tipo} lista={[["", "Todas"], ...Object.entries(TIPOS) as [Tipo, string][]]} mudar={v => muda({tipo: v, familia: ""})}/>
      <div className="dupla"><label>Marca<select value={f.marca} onChange={e => muda({marca: e.target.value})}><option value="">Todas</option>{[...new Set(BORRACHAS.map(b => b.marca))].sort().map(m => <option key={m}>{m}</option>)}</select></label><label>Família<select value={f.familia} onChange={e => muda({familia: e.target.value as Borracha["familia"] | ""})}><option value="">Todas</option>{Object.entries(FAMILIAS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></label></div>
      <details className="mais-filtros"><summary>Filtrar por faixa</summary><div><Faixa nome="Velocidade" de={0} ate={100} valor={f.vel} mudar={v => muda({vel: v})}/><Faixa nome="Efeito" de={0} ate={100} valor={f.efe} mudar={v => muda({efe: v})}/><Faixa nome="Controle" de={0} ate={100} valor={f.ctr} mudar={v => muda({ctr: v})}/><Faixa nome="Dureza ESN" de={30} ate={60} valor={f.dur} mudar={v => muda({dur: v})}/><Faixa nome="Preço" de={0} ate={TETO} passo={20} valor={f.preco} mudar={v => muda({preco: v})} mostrar={emDinheiro}/></div></details></div>
    <Contagem n={linhas.length} de={LINHAS_B.length} limpar={() => setF(zero)}/>
    <Tabela linhas={linhas} colunas={colunas} item={x => x.b} ficha={ficha} comparar={c.ids} alternar={c.alternar} usar={x => <><button type="button" className="principal" onClick={() => usar(x.b.id, "fh")}>Pôr no forehand</button><button type="button" className="fraco" onClick={() => usar(x.b.id, "bh")}>Pôr no backhand</button></>}/>
    <p className="nota">Geral é a média de velocidade, efeito e controle. Pinos longos e anti servem para outra coisa e ficam com geral baixa por isso. ≈ quer dizer estimado.</p><Barra c={c}/></section>;
}

export function Madeiras({usar}: {usar: (id: string) => void}) {
  const TETO = topo(LINHAS_M), zero = {texto: "", marca: "", classe: "", feita: "" as "" | "madeira" | "interna" | "externa", rea: [5, 13] as [number, number], peso: [70, 95] as [number, number], esp: [5, 7] as [number, number], preco: [0, TETO] as [number, number]};
  const [f, setF] = useState(zero), c = useComparar(), muda = (p: Partial<typeof zero>) => setF(x => ({...x, ...p}));
  const linhas = useMemo(() => {
    const ordem = f.texto ? new Map(procurar(MADEIRAS, f.texto).map((m, i) => [m.id, i])) : null;
    return LINHAS_M.filter(x => (!ordem || ordem.has(x.m.id)) && (!f.marca || x.m.marca === f.marca) && (!f.classe || x.m.classe === f.classe) && (!f.feita || (f.feita === "madeira" ? !x.m.fibra : x.m.posicaoDaFibra === f.feita)) && naFaixa(x.reacao, f.rea) && naFaixa(x.m.peso.valor, f.peso) && naFaixa(x.m.espessura.valor, f.esp) && naFaixa(x.reais, f.preco)).sort((a, b) => ordem ? ordem.get(a.m.id)! - ordem.get(b.m.id)! : +b.m.popular - +a.m.popular);
  }, [f]);
  const feita = (m: Madeira) => m.fibra ? `${m.camadas} + 2 ${m.fibra}, ${m.posicaoDaFibra}` : `${m.camadas}, só madeira`;
  const colunas: Coluna<LinhaM>[] = [{id: "nome", nome: "Madeira", valor: x => x.m.nome, mostrar: x => x.m.nome, desce: false}, {id: "classe", nome: "Classe", valor: x => x.reacao, mostrar: x => x.m.classe}, {id: "rea", nome: "Reação", valor: x => x.reacao, mostrar: x => <span className="nota-barra"><i style={{width: `${(x.reacao - 5) / 8 * 100}%`}}/><Dado v={naReacao(x.m)}>{numero(x.reacao)}</Dado></span>},
    {id: "vib", nome: "Vibração", valor: x => x.m.vibracao.valor, mostrar: x => <Dado v={x.m.vibracao}>{x.m.vibracao.texto ?? numero(x.m.vibracao.valor)}</Dado>}, {id: "feita", nome: "Construção", valor: x => feita(x.m), mostrar: x => feita(x.m), desce: false}, {id: "esp", nome: "Espessura", valor: x => x.m.espessura.valor, mostrar: x => <Dado v={x.m.espessura}>{numero(x.m.espessura.valor, 2)} mm</Dado>},
    {id: "peso", nome: "Peso", valor: x => x.m.peso.valor, mostrar: x => <Dado v={x.m.peso}>{numero(x.m.peso.valor)} g</Dado>, desce: false}, {id: "preco", nome: "Preço", valor: x => x.reais, mostrar: x => <Dado v={x.m.preco}>{emDinheiro(x.reais)}</Dado>, desce: false}];
  const ficha = ({m}: LinhaM) => <Ficha><Linha nome="Reação ou velocidade" v={m.reacao}>{comRegua(m.reacao)}</Linha><Linha nome="Vibração ou toque" v={m.vibracao}>{comRegua(m.vibracao)}</Linha><Linha nome="Espessura" v={m.espessura}>{numero(m.espessura.valor, 2)} mm</Linha><Linha nome="Peso" v={m.peso}>{numero(m.peso.valor)} g</Linha><Linha nome="Cabeça" v={m.face}>{m.face.valor.join(" × ")} mm</Linha><Linha nome="Preço" v={m.preco}>{precoLa(m.preco)}</Linha></Ficha>;
  const vistas = c.ids.map(id => LINHAS_M.find(x => x.m.id === id)!);
  return <section className="tela dentro"><header className="cabeca"><h1>Madeiras</h1><p>Reação é o quanto a madeira devolve, na régua da Butterfly, de uns 5 a 13. As outras marcas foram convertidas. Toque no nome para ver os números do fabricante e a fonte.</p></header>
    {c.ver && <Comparacao fechar={c.fechar} nomes={vistas.map(x => x.m.nome)} series={vistas.map((x, i) => ({nome: x.m.nome, perfil: x.r.perfil, tipo: COR[i]}))} nota="Todas com a mesma borracha, a Yasaka Rakza 7 de 2 mm." linhas={[["Classe", vistas.map(x => x.m.classe)], ["Reação", vistas.map(x => <Dado v={naReacao(x.m)}>{numero(x.reacao)}</Dado>)], ["Construção", vistas.map(x => feita(x.m))], ["Espessura", vistas.map(x => <Dado v={x.m.espessura}>{numero(x.m.espessura.valor, 2)} mm</Dado>)], ["Peso", vistas.map(x => <Dado v={x.m.peso}>{numero(x.m.peso.valor)} g</Dado>)], ["Preço", vistas.map(x => <Dado v={x.m.preco}>{emDinheiro(x.reais)}</Dado>)]]}/>}
    <div className="filtros"><input type="search" placeholder="Nome: Viscaria, Clipper, Acoustic" aria-label="Procurar madeira" value={f.texto} onChange={e => muda({texto: e.target.value})}/>
      <Opcoes nome="Construção" valor={f.feita} lista={[["", "Todas"], ["madeira", "Só madeira"], ["interna", "Fibra interna"], ["externa", "Fibra externa"]]} mudar={v => muda({feita: v})}/>
      <div className="dupla"><label>Marca<select value={f.marca} onChange={e => muda({marca: e.target.value})}><option value="">Todas</option>{[...new Set(MADEIRAS.map(m => m.marca))].sort().map(m => <option key={m}>{m}</option>)}</select></label><label>Classe<select value={f.classe} onChange={e => muda({classe: e.target.value})}><option value="">Todas</option>{["DEF", "DEF+", "ALL", "ALL+", "OFF-", "OFF", "OFF+"].map(k => <option key={k}>{k}</option>)}</select></label></div>
      <details className="mais-filtros"><summary>Filtrar por faixa</summary><div><Faixa nome="Reação" de={5} ate={13} passo={.5} valor={f.rea} mudar={v => muda({rea: v})}/><Faixa nome="Peso em gramas" de={70} ate={95} valor={f.peso} mudar={v => muda({peso: v})}/><Faixa nome="Espessura em mm" de={5} ate={7} passo={.1} valor={f.esp} mudar={v => muda({esp: v})}/><Faixa nome="Preço" de={0} ate={TETO} passo={20} valor={f.preco} mudar={v => muda({preco: v})} mostrar={emDinheiro}/></div></details></div>
    <Contagem n={linhas.length} de={LINHAS_M.length} limpar={() => setF(zero)}/>
    <Tabela linhas={linhas} colunas={colunas} item={x => x.m} ficha={ficha} comparar={c.ids} alternar={c.alternar} usar={x => <button type="button" className="principal" onClick={() => usar(x.m.id)}>Usar esta madeira</button>}/>
    <p className="nota">A classe (DEF, ALL, OFF) é a nossa leitura do que cada fabricante escreve. Em construção, o número são as lâminas de madeira; a fibra pode ficar perto do miolo (interna) ou da superfície (externa). ≈ quer dizer estimado.</p><Barra c={c}/></section>;
}
