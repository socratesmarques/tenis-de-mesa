// A busca de raquetes, para os dois modos: o alvo, as restrições, o andamento e o relatório.
import {useEffect, useMemo, useRef, useState} from "react";
import {contraAMinha, contraAPrimeira, contraOAlvo, NOME_DO_LADO, NOMES} from "../busca/explicar.ts";
import {site} from "../ambiente.ts";
import {ESTILOS, estiloDoPerfil, FILTROS, type Filtro} from "../busca/estilos.ts";
import {NIVEIS, type Achado, type Nivel, type Orcamento, type Pedido} from "../busca/genetico.ts";
import {usarBusca} from "../busca/usarBusca.ts";
import {borracha, emDinheiro, madeira, MARCAS} from "../dados/catalogo.ts";
import {ATRIBUTOS, type Atributo, type Perfil} from "../modelo/formulas.ts";
import type {Lado, Montagem} from "../modelo/tipos.ts";
import {completar, LADOS} from "../montagem.ts";
import {Opcoes, numero} from "./pecas.tsx";
import {Radar, type Serie} from "./Radar.tsx";

const DESEJOS: [string, Partial<Record<Atributo, number>>, Atributo[]][] = [
  ["Mais velocidade", {velocidade: 9, catapulta: 5}, ["velocidade"]], ["Mais efeito", {efeito: 8, arco: 5}, ["efeito"]], ["Mais controle", {controle: 14, contato: 5, velocidade: -7, catapulta: -6}, ["controle"]],
  ["Perdoar mais", {tolerancia: 14, controle: 9, catapulta: -8, velocidade: -6}, ["tolerancia"]], ["Bola mais tempo na raquete", {contato: 14, nitidez: -6}, ["contato"]], ["Batida mais seca", {nitidez: 14, contato: -8}, ["nitidez"]], ["Mais arco", {arco: 8, efeito: 3}, ["arco"]],
];
const conter = (v: number) => Math.min(99, Math.max(1, Math.round(v)));
const arredondar = (p: Perfil) => Object.fromEntries(ATRIBUTOS.map(a => [a, Math.round(p[a])])) as Perfil;
const estiloDa = (classe: string) => ESTILOS.find(e => e.nome === classe) ?? ESTILOS.find(e => e.nome === "ALL+")!;
function filtroDe(m: Montagem, l: Lado, padrao: Filtro): Filtro {
  const x = completar(m)[l];
  return !x ? padrao : x[0].tipo === "pinos-longos" ? (x[1].mm ? "longos-com" : "longos-sem") : x[0].tipo;
}
type Escolhas = Pick<Pedido, "alvo" | "destaques" | "tipos" | "borrachas" | "marcas" | "nivel"> & {orcamento: Orcamento["tipo"]; teto: number};

export function Procurar({modo, atual, montar}: {modo: "refinar" | "explorar"; atual: Montagem; montar: (m: Montagem) => void}) {
  const refinar = modo === "refinar", minha = useMemo(() => completar(atual), [atual]), [estilo, setEstilo] = useState(() => site ? estiloDoPerfil(site.estilo, site.nivel) : "off0");
  const partida = (): Escolhas => {
    const e = refinar ? estiloDa(minha.madeira?.classe ?? "ALL+") : ESTILOS.find(x => x.id === estilo)!;
    return {alvo: refinar && minha.perfis ? {fh: arredondar(minha.perfis.fh), bh: arredondar(minha.perfis.bh)} : {fh: e.fh, bh: e.bh}, destaques: refinar ? {fh: [], bh: []} : e.destaques, tipos: refinar ? {fh: filtroDe(atual, "fh", e.tipos.fh), bh: filtroDe(atual, "bh", e.tipos.bh)} : e.tipos,
      borrachas: "tanto-faz", marcas: [], nivel: "rapido", orcamento: "livre", teto: 1200};
  };
  const [q, setQ] = useState<Escolhas>(partida), [mexido, setMexido] = useState(false), [onde, setOnde] = useState<Lado | "dois">("dois"), [vendo, setVendo] = useState(0), busca = usarBusca(), topo = useRef<HTMLElement>(null), lista = useRef<HTMLDivElement>(null);
  const muda = (p: Partial<Escolhas>) => setQ(x => ({...x, ...p}));
  // enquanto a pessoa não mexe no alvo, ele acompanha a raquete da bancada
  useEffect(() => { if (refinar && !mexido) { const p = partida(); muda({alvo: p.alvo, tipos: p.tipos}); } }, [atual]);
  const escolherEstilo = (id: string) => { const e = ESTILOS.find(x => x.id === id)!; setEstilo(id); setMexido(false); muda({alvo: {fh: e.fh, bh: e.bh}, destaques: e.destaques, tipos: e.tipos}); };
  const mudarAlvo = (l: Lado) => (a: Atributo, v: number) => { setMexido(true); setQ(x => ({...x, alvo: {...x.alvo, [l]: {...x.alvo[l], [a]: v}}})); };
  const destacar = (l: Lado, a: Atributo) => { setMexido(true); setQ(x => ({...x, destaques: {...x.destaques, [l]: x.destaques[l].includes(a) ? x.destaques[l].filter(y => y !== a) : [...x.destaques[l], a]}})); };
  const desejar = ([, soma, foco]: (typeof DESEJOS)[number]) => { setMexido(true); setQ(x => { const n = {...x, alvo: {...x.alvo}, destaques: {...x.destaques}}; for (const l of onde === "dois" ? LADOS : [onde]) { n.alvo[l] = Object.fromEntries(ATRIBUTOS.map(a => [a, conter(x.alvo[l][a] + (soma[a] ?? 0))])) as Perfil; n.destaques[l] = [...new Set([...x.destaques[l], ...foco])]; } return n; }); };
  const pedido: Pedido = {modo, nivel: q.nivel, alvo: q.alvo, destaques: q.destaques, tipos: q.tipos, borrachas: q.borrachas, marcas: q.marcas, orcamento: q.orcamento === "maximo" ? {tipo: "maximo", reais: q.teto} : {tipo: q.orcamento}, atual: refinar ? atual : null};
  const procurar = () => { setVendo(0); busca.procurar({...pedido, semente: 1 + Math.floor(Math.random() * 1e6)}); topo.current?.scrollIntoView({block: "center"}); };
  const pronto = busca.situacao === "pronta" ? busca.relatorio : null, achado = pronto?.achados[vendo] ?? null, velho = !!pronto && JSON.stringify({...busca.pedido, semente: 0}) !== JSON.stringify({...pedido, semente: 0});
  // quando a lista chega, ela vem para a tela
  useEffect(() => { if (busca.situacao === "pronta") setVendo(Math.max(0, busca.relatorio!.achados.findIndex(a => a.mantemMadeira))); if (busca.situacao === "pronta") lista.current?.scrollIntoView({block: "start"}); }, [busca.situacao]);
  const semMadeira = refinar && !minha.madeira;

  return <section className="procurar dentro" id="procurar">
    <header className="cabeca"><h2>{refinar ? "O que você quer mudar?" : "Como você joga?"}</h2><p>{refinar ? "Diga o que falta na sua raquete. A busca troca primeiro as borrachas na sua madeira e depois testa outras madeiras." : "Escolha um estilo e ajuste o que quiser. Não precisa ter raquete."}</p>
      {!refinar && site && <p className="nota">{site.estilo ? <>A tela abre no estilo mais perto do seu <a href={site.perfil}>perfil</a>.</> : <>Diga o seu estilo no <a href={site.perfil}>perfil</a> e a tela abre nele.</>}{site.caneta && " As madeiras daqui são de cabo clássico; ainda não há de caneta."}</p>}</header>
    {refinar ? <div className="desejos"><Opcoes nome="Em qual lado" valor={onde} lista={[["dois", "Nos dois lados"], ["fh", "Forehand"], ["bh", "Backhand"]]} mudar={setOnde}/><div className="fichas">{DESEJOS.map(d => <button type="button" key={d[0]} onClick={() => desejar(d)}>{d[0]}</button>)}</div></div>
      : <div className="estilos" role="group" aria-label="Estilo de jogo">{ESTILOS.map(e => <button type="button" key={e.id} aria-pressed={e.id === estilo} onClick={() => escolherEstilo(e.id)}><b>{e.nome}</b><span>{e.resumo}</span></button>)}</div>}

    <div className="alvos">{LADOS.map(l => {
      const series: Serie[] = achado ? [{nome: "sugestão", perfil: achado.perfil[l], tipo: "achado"}] : refinar && minha.perfis ? [{nome: "a sua hoje", perfil: minha.perfis[l], tipo: "antes"}] : [];
      return <div className={`alvo-do-lado noite ${l}`} key={l}>
        <div className="titulo-do-alvo"><h3>{l === "fh" ? "Forehand" : "Backhand"}</h3><label>Borracha<select value={q.tipos[l]} onChange={e => { const v = e.target.value as Filtro; setQ(x => ({...x, tipos: {...x.tipos, [l]: v}})); }}>{Object.entries(FILTROS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></label></div>
        <Radar titulo={`Alvo do ${NOME_DO_LADO[l]}: arraste os pontos`} series={series} alvo={{perfil: q.alvo[l], lado: l, nome: NOME_DO_LADO[l], mudar: mudarAlvo(l), destaques: q.destaques[l]}}/>
        <p className="legenda"><span className={l}>Alvo</span>{series[0] && <span className={series[0].tipo}>{series[0].tipo === "achado" ? "Sugestão escolhida" : "A sua hoje"}</span>}</p>
        <ul className="barras">{ATRIBUTOS.map(a => <li key={a}><button type="button" className="destaque" aria-pressed={q.destaques[l].includes(a)} aria-label={`Priorizar ${NOMES[a].toLowerCase()} no ${NOME_DO_LADO[l]}`} title="Priorizar" onClick={() => destacar(l, a)}><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 2l2.5 5.2 5.7.7-4.2 3.9 1.1 5.6L10 14.7l-5.1 2.7L6 11.8 1.8 7.9l5.7-.7z"/></svg></button>
          <label>{NOMES[a]}<input type="range" min={1} max={99} value={Math.round(q.alvo[l][a])} onChange={e => mudarAlvo(l)(a, +e.target.value)}/></label><b>{Math.round(q.alvo[l][a])}</b></li>)}</ul></div>; })}
    </div>
    <p className="nota">Arraste os pontos do radar ou as barras. A estrela marca o que a busca deve priorizar: vale três vezes mais. {mexido && <button type="button" className="em-texto" onClick={() => { setMexido(false); const p = partida(); muda({alvo: p.alvo, destaques: p.destaques, tipos: p.tipos}); }}>{refinar ? "Voltar ao que a minha raquete é hoje" : "Voltar ao estilo escolhido"}</button>}</p>

    <div className="restricoes">
      <fieldset><legend>Borrachas dos dois lados</legend><Opcoes nome="Borrachas dos dois lados" valor={q.borrachas} lista={[["tanto-faz", "Tanto faz"], ["iguais", "Iguais"], ["diferentes", "Diferentes"]]} mudar={v => muda({borrachas: v})}/>{q.borrachas === "iguais" && <p className="nota">A mesma borracha nos dois lados. A esponja ainda pode mudar.</p>}</fieldset>
      <fieldset><legend>Orçamento</legend><Opcoes nome="Orçamento" valor={q.orcamento} lista={[["livre", "Sem limite"], ["maximo", "Preço máximo"], ["custo", "Custo-benefício"]]} mudar={v => muda({orcamento: v})}/>
        {q.orcamento === "maximo" && <label className="teto">Até R$<input type="number" inputMode="numeric" min={100} step={50} value={q.teto || ""} onChange={e => muda({teto: Math.max(0, +e.target.value)})}/></label>}
        {q.orcamento !== "livre" && <p className="nota">{refinar ? "Conta só as peças que você teria de comprar. " : "Conta a madeira e as duas borrachas. "}Preço lá fora convertido para reais, sem frete nem imposto.</p>}</fieldset>
      <fieldset><legend>Marcas <em>{q.marcas.length ? `${q.marcas.length} escolhida${q.marcas.length > 1 ? "s" : ""}` : "todas"}</em></legend><div className="fichas">{MARCAS.map(m => <button type="button" key={m} aria-pressed={q.marcas.includes(m)} onClick={() => setQ(x => ({...x, marcas: x.marcas.includes(m) ? x.marcas.filter(y => y !== m) : [...x.marcas, m]}))}>{m}</button>)}</div></fieldset>
      <fieldset><legend>Quanto procurar</legend><Opcoes nome="Quanto procurar" valor={q.nivel} lista={(Object.keys(NIVEIS) as Nivel[]).map(n => [n, NIVEIS[n].nome])} mudar={v => muda({nivel: v})}/><p className="nota">{NIVEIS[q.nivel].resumo}</p></fieldset>
    </div>

    <section className="resultado" ref={topo} aria-live="polite">
      {busca.situacao === "andando" ? <div className="andando noite"><h3>{busca.andamento?.melhor ? `Melhor até agora: ${numero(busca.andamento.melhor)}% de encaixe` : "Montando as primeiras raquetes"}</h3><progress max={1} value={busca.andamento?.feito ?? 0} aria-label="Andamento da busca"/><p>{busca.andamento ? `Geração ${busca.andamento.geracao}, ${busca.andamento.avaliadas.toLocaleString("pt-BR")} raquetes comparadas.` : "Começando."}</p><button type="button" className="fraco" onClick={busca.parar}>Parar</button></div>
        : <button type="button" className="principal" onClick={procurar} disabled={semMadeira}>{pronto ? velho ? "Procurar com as novas escolhas" : "Procurar de novo" : refinar ? "Procurar trocas" : "Procurar raquetes"}</button>}
      {semMadeira && <p className="nota">Escolha a sua madeira lá em cima. Sem saber o modelo, use a classe dela.</p>}
      {busca.situacao === "erro" && <p className="recado">A busca parou por um erro no navegador. Procure de novo; se repetir, recarregue a página.</p>}
      {pronto?.motivo && <p className="recado">{pronto.motivo}</p>}
      {pronto && pronto.achados.length > 0 && <div ref={lista} className="chegada"><Relatorio achados={pronto.achados} pedido={busca.pedido!} vendo={vendo} ver={setVendo} montar={montar} velho={velho} resumo={`${pronto.avaliadas.toLocaleString("pt-BR")} raquetes comparadas em ${pronto.geracoes} gerações, de ${pronto.possiveis.toLocaleString("pt-BR")} possíveis, em ${numero(pronto.ms / 1000)} s.`}/></div>}
    </section>
  </section>;
}

function Relatorio({achados, pedido, vendo, ver, montar, velho, resumo}: {achados: Achado[]; pedido: Pedido; vendo: number; ver: (i: number) => void; montar: (m: Montagem) => void; velho: boolean; resumo: string}) {
  const minha = pedido.atual ? completar(pedido.atual) : null, comigo = minha?.perfis ?? null;
  const cartao = (a: Achado, i: number, lugar: number, primeira: Achado) => {
    const m = a.montagem, base = madeira(m.madeira)!, F = borracha(m.fh.borracha)!, B = borracha(m.bh.borracha)!;
    return <li key={i} className={i === vendo ? "vendo" : undefined}>
      <button type="button" className="abre" aria-expanded={i === vendo} onClick={() => ver(i)}><span className="lugar">{lugar + 1}</span>
        <span className="nomes"><b>{base.nome}</b><span><i className="fh"/>{F.nome} <small>{F.espessuras.valor[m.fh.esponja].rotulo}</small></span><span><i className="bh"/>{B.nome} <small>{B.espessuras.valor[m.bh.esponja].rotulo}</small></span></span>
        <span className="encaixe"><b>{numero(a.encaixe)}%</b><small>de encaixe</small></span></button>
      {i === vendo && <div className="porque">
        <p>{contraOAlvo(a, pedido)}</p>{comigo && <p><b>Contra a sua:</b> {contraAMinha(a, comigo, pedido.atual!)}</p>}{lugar > 0 && <p>{contraAPrimeira(a, primeira)}</p>}
        <p className="conta">{pedido.modo === "refinar" ? <>Peças novas: <b>≈ {emDinheiro(a.comprar)}</b>. Raquete inteira: ≈ {emDinheiro(a.preco)}.</> : <>Madeira e borrachas: <b>≈ {emDinheiro(a.preco)}</b>.</>} Peso montado: <b>≈ {numero(a.peso, 0)} g</b>.</p>
        <button type="button" className="principal" onClick={() => montar(a.montagem)}>Montar esta</button></div>}
    </li>;
  };
  const casa = achados.map((a, i) => [a, i] as const).filter(([a]) => a.mantemMadeira), fora = achados.map((a, i) => [a, i] as const).filter(([a]) => !a.mantemMadeira);
  return <div className="relatorio">
    {velho && <p className="recado">Você mudou as escolhas depois desta busca. Procure de novo para a lista acompanhar.</p>}
    <h3>{achados.length} {pedido.modo === "refinar" ? "trocas" : "raquetes"} para o que você pediu</h3><p className="nota">{pedido.orcamento.tipo === "custo" ? "A ordem junta o encaixe no alvo e o preço." : "Em ordem de encaixe no alvo."} {resumo}</p>
    {casa.length > 0 ? <><h4>Ficando com a sua madeira</h4><ol>{casa.map(([a, i], k) => cartao(a, i, k, casa[0][0]))}</ol>{fora.length > 0 && <><h4>Trocando a madeira</h4><ol>{fora.map(([a, i], k) => cartao(a, i, k, fora[0][0]))}</ol></>}</> : <ol>{fora.map(([a, i], k) => cartao(a, i, k, fora[0][0]))}</ol>}
  </div>;
}
