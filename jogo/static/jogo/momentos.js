// Os momentos do jogo: tocar numa coluna ou numa linha abre os vídeos daqueles pontos.
const pontos = ler("pontos"), colunas = [...document.querySelectorAll("#colunas button")], faixas = [...document.querySelectorAll(".quando-ganho [data-grupo]")];
const ULTIMA = colunas.length - 1;

function marcar(botao) { for (const b of [...colunas, ...faixas]) b.setAttribute("aria-pressed", b === botao); }
function abrir(botao, titulo, serve) {
  marcar(botao);
  fila = pontos.filter(serve);
  abrirVideos(`${titulo}: ${plural(fila.length, "ponto", "pontos")}`);
}
for (const b of colunas) {
  const n = +b.dataset.golpes;
  b.onclick = () => abrir(b, n === ULTIMA ? `${n} golpes ou mais` : plural(n, "golpe", "golpes"), p => p.tamanho && Math.min(p.golpes, ULTIMA) === n);
}
for (const b of faixas) b.onclick = () => abrir(b, b.querySelector("b").textContent, p => p[b.dataset.grupo] === b.dataset.qual);
$("fechar").onclick = () => { marcar(null); fecharVideos(); };
marcar(null);
