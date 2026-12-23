// Como calculamos: o que é dado, o que é conta e o que é palpite, em palavras simples, mais o conversor de dureza.
import {useState} from "react";
import {BORRACHAS, CAMBIO, FONTES, MADEIRAS} from "../dados/catalogo.ts";
import {ESCALAS_DE_DUREZA} from "../modelo/formulas.ts";
import {numero} from "./pecas.tsx";

const valores = [...BORRACHAS, ...MADEIRAS].flatMap(x => Object.values(x).filter(v => v && typeof v === "object" && "valor" in v)) as {estimado?: string}[], palpites = valores.filter(v => v.estimado).length;
export function Calculos() {
  const [v, setV] = useState("39"), [de, setDe] = useState("shoreA"), esn = ESCALAS_DE_DUREZA[de].para(Number(v.replace(",", ".")) || 0);
  return <article className="tela dentro texto"><h1>Como calculamos</h1>
    <h2>De onde vêm os dados</h2>
    <p>O catálogo tem {MADEIRAS.length} madeiras e {BORRACHAS.length} borrachas. De {valores.length} valores, {valores.length - palpites} foram lidos nas páginas dos fabricantes em 23 de dezembro de 2026, e cada um guarda o endereço de onde saiu. Os outros {palpites} são estimativas nossas, sempre marcadas com ≈ e com o motivo.</p>
    <p>Preços são os das lojas e sites oficiais lá fora, convertidos pelo câmbio do Banco Central de {CAMBIO.data.split("-").reverse().join("/")} (dólar a R$ {numero(CAMBIO.reais.USD, 2)} e euro a R$ {numero(CAMBIO.reais.EUR, 2)}). Não incluem frete nem imposto.</p>
    <h2>Como sai cada nota</h2>
    <p>Cada marca dá notas na sua própria régua. Primeiro levamos todas para uma régua só. Depois simulamos a batida: a bola encosta, a esponja afunda, a madeira cede, e tudo empurra de volta. De lado, a borracha segura a bola até o limite do atrito; daí ela escorrega.</p>
    <p>Fazemos quatro batidas: um toque leve, um topspin, uma raspada fina e uma batida forte. Repetimos com efeito contrário e com mais força para ver o quanto a raquete perdoa. Os nove atributos saem dessas batidas.</p>
    <p>O tamanho do rebote e do atrito foi acertado com um estudo de 2026 que filmou batidas em dez raquetes: <a href="https://arxiv.org/abs/2604.11349" target="_blank" rel="noreferrer">Learning Racket-Ball Bounce Dynamics Across Diverse Rubbers</a>. O resto das contas é nosso.</p>
    <h2>O que isso não é</h2>
    <p>Não é medida de laboratório nem opinião de quem jogou com a raquete. Serve para comparar uma montagem com outra e achar o que testar. Uma diferença de 2 ou 3 pontos não quer dizer nada: duas raquetes do mesmo modelo já variam mais do que isso.</p>
    <p>Não há notas de jogadores aqui. Preferimos deixar de fora a inventar.</p>
    <h2>Converter a dureza da esponja</h2>
    <div className="conversor"><label>Dureza<input inputMode="decimal" value={v} onChange={e => setV(e.target.value)}/></label><label>Escala<select value={de} onChange={e => setDe(e.target.value)}>{Object.entries(ESCALAS_DE_DUREZA).map(([k, e]) => <option key={k} value={k}>{e.nome}</option>)}</select></label></div>
    <table className="valores"><tbody>{Object.entries(ESCALAS_DE_DUREZA).filter(([k]) => k !== de).map(([k, e]) => <tr key={k}><th scope="row">{e.nome}</th><td>≈ {numero(e.de(esn))}°</td></tr>)}</tbody></table>
    <p className="nota">Só a conversão da Nittaku para a ESN vem do fabricante, que publica as duas. As outras são aproximações: não existe tabela oficial.</p>
    <h2>Fontes</h2>
    <details><summary>As {Object.keys(FONTES).length} páginas lidas</summary><ul className="fontes">{Object.values(FONTES).map(f => <li key={f.url}><a href={f.url} target="_blank" rel="noreferrer">{f.nome}</a></li>)}</ul></details>
    <p className="nota">Nomes e marcas são dos seus donos. Este montador não tem ligação com nenhum fabricante.</p>
  </article>;
}
