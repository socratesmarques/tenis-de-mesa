import {useEffect, useState} from "react";
import {guardarNaConta, site} from "./ambiente.ts";
import {borracha} from "./dados/catalogo.ts";
import type {Lado, Montagem} from "./modelo/tipos.ts";
import {completar, esponjaPerto, guardar, iguais, lerGuardado, type Guardado} from "./montagem.ts";
import {Bancada} from "./telas/Bancada.tsx";
import {Borrachas, Madeiras} from "./telas/Catalogo.tsx";
import {Calculos} from "./telas/Calculos.tsx";
import {Procurar} from "./telas/Procurar.tsx";

const TELAS = {refinar: "Refinar", explorar: "Explorar", borrachas: "Borrachas", madeiras: "Madeiras", calculos: "Cálculos"} as const;
type Tela = keyof typeof TELAS;
const daqui = (): Tela => { const t = location.hash.replace(/^#\/?/, "") as Tela; return t in TELAS ? t : "refinar"; };

export function App() {
  const [tela, setTela] = useState<Tela>(daqui), [g, setG] = useState<Guardado>(lerGuardado);
  useEffect(() => { const f = () => { setTela(daqui()); scrollTo({top: 0, behavior: "instant"}); }; addEventListener("hashchange", f); return () => removeEventListener("hashchange", f); }, []);
  useEffect(() => { guardar(g); }, [g]);
  // no site, a raquete da pessoa só muda quando ela manda guardar; o que se testa na bancada não conta
  const [minha, setMinha] = useState<Montagem | null>(() => site?.guardada ? g.montagem : null), [aviso, setAviso] = useState("");
  const guardarMinha = async () => { const m = g.montagem; setAviso("Guardando."); const certo = await guardarNaConta({montagem: m, cor: g.cor}); if (certo) setMinha(m); setAviso(certo ? "" : "Não deu para guardar. Veja se você ainda está na sua conta e tente de novo."); };
  useEffect(() => { document.title = `${TELAS[tela]} | Montador de raquete`; }, [tela]);
  // ao trocar uma peça, a raquete de antes fica para comparar; fixada, ela não muda mais
  const trocar = (m: Montagem) => setG(x => iguais(m, x.montagem) ? x : {...x, montagem: m, anterior: x.fixa && x.anterior ? x.anterior : completar(x.montagem).perfis ? x.montagem : x.anterior});
  const montar = (m: Montagem) => { trocar(m); if (tela === "refinar") scrollTo({top: 0}); else location.hash = "#/refinar"; };
  const usarBorracha = (id: string, l: Lado) => montar({...g.montagem, [l]: {borracha: id, esponja: esponjaPerto(borracha(id)!, 2)}});
  const Miolo = site ? "div" : "main";              // no site já existe um <main> em volta
  return <>
    {!site && <a className="pular" href="#conteudo" onClick={e => { e.preventDefault(); document.getElementById("conteudo")!.focus(); }}>Ir para o conteúdo</a>}
    <header className={site ? "barra" : "barra noite"}><div className="dentro">{!site && <a className="marca" href="#/refinar"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M20 21l5.5 8" className="cabo"/><ellipse cx="17.5" cy="12" rx="9.5" ry="10" className="tras"/><ellipse cx="13" cy="12" rx="9.5" ry="10" className="frente"/></svg>Montador de raquete</a>}{site && <strong>Raquete</strong>}
      <nav aria-label={site ? "Montador de raquete" : "Principal"}>{(Object.keys(TELAS) as Tela[]).map(t => <a key={t} href={`#/${t}`} aria-current={t === tela ? "page" : undefined}>{TELAS[t]}</a>)}</nav></div></header>
    <Miolo id={site ? undefined : "conteudo"} tabIndex={site ? undefined : -1}>
      {tela === "refinar" && <><Bancada montagem={g.montagem} trocar={trocar} anterior={g.anterior} fixa={g.fixa} fixar={f => setG(x => ({...x, fixa: f}))} esquecer={() => setG(x => ({...x, anterior: null, fixa: false}))} cor={g.cor} mudarCor={cor => setG(x => ({...x, cor}))} conta={site ? {minha, guardar: guardarMinha, aviso} : undefined}/><Procurar key="refinar" modo="refinar" atual={g.montagem} montar={montar}/></>}
      {tela === "explorar" && <><section className="abertura noite"><div className="dentro"><h1>Ache uma raquete para o seu jogo</h1><p>Diga como você joga. A busca compara milhares de combinações de madeira e borrachas e mostra o porquê de cada sugestão.</p></div></section><Procurar key="explorar" modo="explorar" atual={g.montagem} montar={montar}/></>}
      {tela === "borrachas" && <Borrachas usar={usarBorracha}/>}
      {tela === "madeiras" && <Madeiras usar={id => montar({...g.montagem, madeira: id})}/>}
      {tela === "calculos" && <Calculos/>}
    </Miolo></>;
}
