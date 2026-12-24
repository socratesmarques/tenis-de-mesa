// O relatório da partida: tocar numa lista abre os vídeos dela.
const porId = new Map(ler("pontos").map(p => [String(p.id), p])), listas = [...document.querySelectorAll("#listas button")];
const marcar = botao => { for (const b of listas) b.setAttribute("aria-pressed", b === botao); };
for (const b of listas) b.onclick = () => {
  marcar(b);
  fila = b.dataset.ids.split(" ").map(id => porId.get(id));
  abrirVideos(`${b.querySelector("b").textContent}: ${plural(fila.length, "ponto", "pontos")}`);
};
$("fechar").onclick = () => { marcar(null); fecharVideos(); };
marcar(null);
