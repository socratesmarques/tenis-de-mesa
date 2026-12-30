// Minhas partidas: procurar pelo nome e mostrar só as vitórias, as derrotas ou as que têm vídeo
const peneira = document.getElementById("peneira");
if (peneira) {
  const procurar = document.getElementById("procurar"), quadro = document.getElementById("busca"), nada = document.getElementById("nada"), botoes = [...peneira.querySelectorAll("[data-so]")], jogos = [...document.querySelectorAll("#jogos .jogo")];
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
  peneira.hidden = quadro.hidden = false;
  filtrar();                                           // o navegador guarda o que estava escrito quando se volta à página
}
// o período recarrega a tela: muda também os números, o mapa e a contagem
const periodo = document.getElementById("periodo");
if (periodo) periodo.onchange = () => { if (periodo.elements.dias.value) periodo.submit(); else location.href = periodo.action.split("?")[0]; };
// fechar um aviso: ele não volta até o vídeo mudar de situação
for (const b of document.querySelectorAll("[data-fechar]")) b.onclick = async () => {
  b.disabled = true;
  const corpo = new FormData();
  corpo.append("qual", "fechar_aviso");
  const r = await fetch(b.dataset.fechar, {method: "POST", body: corpo, headers: {"X-CSRFToken": document.querySelector("meta[name=csrf]").content}}).catch(() => null);
  if (!r?.ok) { b.disabled = false; return; }
  const aviso = b.closest("li"), lista = aviso.parentNode;
  aviso.remove();
  if (!lista.children.length) lista.remove();
  document.getElementById("conteudo").focus();         // o botão sumiu: quem usa o teclado continua daqui
};
