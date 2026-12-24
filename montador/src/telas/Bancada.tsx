// A faixa de cima do Refinar: as três peças, a raquete em 3D e como ela joga.
import {Fragment, useMemo, useState} from "react";
import {EXPLICA, NOMES} from "../busca/explicar.ts";
import {emDinheiro, precoCurto, precoLa} from "../dados/catalogo.ts";
import {ATRIBUTOS} from "../modelo/formulas.ts";
import type {Lado, Montagem} from "../modelo/tipos.ts";
import {completar, esponjaPerto, EXEMPLO, frase, iguais, LADOS, nomeDa, VAZIA} from "../montagem.ts";
import {borracha} from "../dados/catalogo.ts";
import {Escolher} from "./Escolher.tsx";
import {Palco} from "./Palco.tsx";
import {Radar, type Serie} from "./Radar.tsx";
import {Dado, numero} from "./pecas.tsx";

type Props = {montagem: Montagem; trocar: (m: Montagem) => void; anterior: Montagem | null; fixa: boolean; fixar: (f: boolean) => void; esquecer: () => void; cor: string; mudarCor: (c: string) => void; conta?: {minha: Montagem | null; guardar: () => void; aviso: string}};
const NOME: Record<Lado, string> = {fh: "Forehand", bh: "Backhand"};
export function Bancada({montagem, trocar, anterior, fixa, fixar, esquecer, cor, mudarCor, conta}: Props) {
  const [abrindo, setAbrindo] = useState<"madeira" | Lado | null>(null), [olhar, setOlhar] = useState<{vista: Lado; vez: number}>({vista: "fh", vez: 0}), [sobre, setSobre] = useState<string | null>(null);
  const r = useMemo(() => completar(montagem), [montagem]), a = useMemo(() => anterior && completar(anterior), [anterior]), antes = a?.perfis ? a : null;
  const falta = [!r.madeira && "a madeira", !r.fh && "a borracha do forehand", !r.bh && "a borracha do backhand"].filter(Boolean) as string[];
  const [titulo, resto] = r.perfis ? frase(r.perfis) : ["Monte a sua raquete", `Falta escolher ${falta.join(" e ")}.`];
  const pecas = [r.madeira?.generica ? null : r.madeira, r.fh?.[0], r.bh?.[0]].filter(x => !!x);
  const escolher = (id: string) => {
    if (abrindo === "madeira") return trocar({...montagem, madeira: id});
    if (!abrindo) return;
    const b = borracha(id)!; trocar({...montagem, [abrindo]: {borracha: id, esponja: esponjaPerto(b, r[abrindo]?.[1].mm ?? 2)}}); setOlhar(o => ({vista: abrindo, vez: o.vez + 1}));
  };
  const series: Serie[] = [...(antes ? LADOS.map(l => ({nome: `antes, ${NOME[l]}`, perfil: antes.perfis![l], tipo: "antes" as const})) : []), ...LADOS.flatMap(l => r.lados[l] ? [{nome: NOME[l], perfil: r.lados[l]!.perfil, tipo: l}] : [])];
  const vaga = (l: Lado) => { const x = r[l]; return <div className={`vaga ${l}`} key={l}>
    <button type="button" className="peca" onClick={() => setAbrindo(l)}><small>{NOME[l]}</small><b>{x ? x[0].nome : "Escolher borracha"}</b>{x && <span>{x[0].marca}, {precoCurto(x[0].preco)}</span>}</button>
    {x && x[0].espessuras.valor.length > 1 && <label className="esponja">Esponja<select value={montagem[l]!.esponja} onChange={e => trocar({...montagem, [l]: {...montagem[l]!, esponja: +e.target.value}})}>{x[0].espessuras.valor.map((e, i) => <option key={i} value={i}>{e.rotulo}</option>)}</select></label>}
  </div>; };
  const leitura = (nome: string, f: (l: Lado) => string) => <tr><th scope="row">{nome}</th>{LADOS.map(l => <td key={l}>{r.lados[l] ? f(l) : ""}</td>)}</tr>;

  return <section className="bancada noite">
    <div className="dentro">
      <header className="frase"><h1>{titulo}</h1><p>{resto}</p></header>
      <div className="coluna-3d">
        <Palco raquete={r} cor={cor} mudarCor={mudarCor} olhar={olhar}/>
        <div className="vagas">
          <div className="vaga madeira"><button type="button" className="peca" onClick={() => setAbrindo("madeira")}><small>Madeira</small><b>{r.madeira?.nome ?? "Escolher madeira"}</b>{r.madeira && <span>{r.madeira.generica ? "Classe genérica" : `${r.madeira.marca}, ${precoCurto(r.madeira.preco)}`}</span>}</button></div>
          {vaga("fh")}{vaga("bh")}
        </div>
        <div className="totais"><dl>
          <div><dt>Peso montado</dt><dd>{r.peso ? <>≈ {numero(r.peso, 0)} g{antes && <Troca v={r.peso - antes.peso!} un=" g"/>}</> : "–"}</dd></div>
          <div><dt>Preço lá fora, em reais</dt><dd>{r.preco ? <>≈ {emDinheiro(r.preco)}{antes && <Troca v={r.preco - antes.preco} un="" dinheiro/>}</> : "–"}</dd></div></dl>
          <div className="acoes"><button type="button" className="fraco" onClick={() => trocar(VAZIA)} disabled={!r.madeira && !r.fh && !r.bh}>Começar do zero</button></div>
        </div>
        {conta && <div className="da-conta" role="status">{conta.minha && iguais(conta.minha, montagem) ? <p>Esta é a sua raquete, guardada na sua conta.</p>
          : <>{!conta.minha && iguais(montagem, EXEMPLO) && <p>Esta é uma raquete de exemplo. Troque as peças pelas suas e guarde.</p>}
            {r.perfis && <button type="button" className="principal" onClick={conta.guardar}>Guardar como a minha raquete</button>}{conta.minha && <button type="button" className="fraco" onClick={() => trocar(conta.minha!)}>Voltar para a minha</button>}</>}{conta.aviso && <p>{conta.aviso}</p>}</div>}
      </div>
      <div className="coluna-notas">
        <Radar series={series} titulo={r.perfis ? `Radar dos nove atributos. ${ATRIBUTOS.map(x => `${NOMES[x]}: forehand ${numero(r.perfis!.fh[x], 0)}, backhand ${numero(r.perfis!.bh[x], 0)}`).join(". ")}` : "Radar dos nove atributos, ainda vazio"}/>
        <p className="legenda"><span className="fh">Forehand</span><span className="bh">Backhand</span>{antes && <span className="antes">Antes</span>}</p>
        {anterior && <div className="comparando"><p>{fixa ? "Comparando sempre com" : "Antes era"} <b>{nomeDa(anterior) || "uma raquete vazia"}</b></p>
          <div><button type="button" className="fraco" onClick={() => trocar(anterior)}>Voltar para ela</button><button type="button" className="fraco" onClick={() => fixar(!fixa)}>{fixa ? "Soltar" : "Fixar"}</button><button type="button" className="fraco" onClick={esquecer}>Parar</button></div></div>}
        <table className="notas"><thead><tr><th scope="col">De 0 a 100</th><th scope="col">Forehand</th><th scope="col">Backhand</th></tr></thead>
          <tbody>{ATRIBUTOS.map(x => <tr key={x} className={sobre === x ? "aberto" : undefined}><th scope="row"><button type="button" aria-expanded={sobre === x} onClick={() => setSobre(sobre === x ? null : x)}>{NOMES[x]}</button>{sobre === x && <p>{EXPLICA[x]}</p>}</th>
            {LADOS.map(l => <td key={l} className={l}>{r.lados[l] ? <><b>{numero(r.lados[l]!.perfil[x], 0)}</b>{antes && <Troca v={r.lados[l]!.perfil[x] - antes.perfis![l][x]}/>}<i style={{width: `${r.lados[l]!.perfil[x]}%`}}/></> : "–"}</td>)}</tr>)}</tbody></table>
        <details className="leituras"><summary>O que a simulação da batida mostra</summary>
          <table><thead><tr><td/><th scope="col">Forehand</th><th scope="col">Backhand</th></tr></thead><tbody>
            {leitura("Bola na raquete, no topspin", l => `${numero(r.lados[l]!.leitura.contato, 2)} ms`)}{leitura("Velocidade que volta, no toque leve", l => `${numero(100 * r.lados[l]!.leitura.rebote, 0)}%`)}{leitura("Velocidade que volta, na batida forte", l => `${numero(100 * r.lados[l]!.leitura.reboteForte, 0)}%`)}
            {leitura("Giro numa raspada", l => `${numero(r.lados[l]!.leitura.giro, 0)} voltas/s`)}{leitura("Ângulo de saída no topspin", l => `${numero(r.lados[l]!.leitura.angulo, 0)}°`)}{leitura("Dureza na escala ESN", l => r[l]?.[0].dureza ? `${["esn", "nittaku"].includes(r[l]![0].dureza!.escala ?? "") ? "" : "≈ "}${numero(r.lados[l]!.leitura.esn)}°` : "sem esponja")}
          </tbody></table><p>São contas do nosso modelo, não medidas de laboratório. <a href="#/calculos">Como calculamos</a></p></details>
        {pecas.length > 0 && <p className="nota">Lá fora: {pecas.map((x, i) => <Fragment key={i}>{i > 0 && "; "}{x.nome}, <Dado v={x.preco}>{precoLa(x.preco)}</Dado></Fragment>)}. Sem frete nem imposto: no Brasil costuma sair mais caro.</p>}
      </div>
    </div>
    {abrindo && <Escolher o={abrindo} atual={abrindo === "madeira" ? montagem.madeira : montagem[abrindo]?.borracha ?? null} escolher={escolher} fechar={() => setAbrindo(null)}/>}
  </section>;
}
function Troca({v, un = "", dinheiro}: {v: number; un?: string; dinheiro?: boolean}) {
  const n = Math.round(v);
  return n ? <small className={n > 0 ? "mais" : "menos"}>{n > 0 ? "+" : "−"}{dinheiro ? emDinheiro(Math.abs(n)) : Math.abs(n)}{un}</small> : <small className="igual">igual</small>;
}
