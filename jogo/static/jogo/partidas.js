// Minhas partidas: procurar pelo nome e mostrar só as vitórias, as derrotas ou as que têm vídeo
const peneira = document.getElementById("peneira");
if (peneira) {
  const procurar = document.getElementById("procurar"), nada = document.getElementById("nada"), botoes = [...peneira.querySelectorAll("[data-so]")], jogos = [...document.querySelectorAll("#jogos .jogo")];
  const simples = t => t.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim();      // "joao" acha "João"
  let so = "";
  function filtrar() {
    const busca = simples(procurar.value);
    for (const j of jogos) j.hidden = !(!so || j.dataset.que.split(" ").includes(so)) || !simples(j.dataset.busca).includes(busca);
    for (const b of botoes) b.setAttribute("aria-pressed", b.dataset.so === so);
    nada.hidden = jogos.some(j => !j.hidden);
  }
  for (const b of botoes) b.onclick = () => { so = b.dataset.so; filtrar(); };
  procurar.oninput = filtrar;
  document.getElementById("limpar").onclick = () => { so = procurar.value = ""; filtrar(); };
  peneira.hidden = false;
  filtrar();                                           // o navegador guarda o que estava escrito quando se volta à página
}
