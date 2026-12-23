// O mapa de calor: filtros, zonas da mesa, as 3 situações e os vídeos de cada zona.
const $ = id => document.getElementById(id), ler = id => JSON.parse($(id).textContent);
const form = $("filtros"), mesa = document.querySelector(".mesao"), mao = ler("mao");
let dados = ler("dados"), aberta = null, fila = [], tocando = 0, pedido = 0;
const lado = () => form.elements.lado.value, plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;

montarZonas(mesa, ({zona, meu}) => { if (meu === (lado() === "perdi")) abrir(zona); });

function nomeDaZona(zona) {
  const [f, a] = zona.split("-"), ala = dados[lado()].alas[a], meu = lado() === "perdi", bola = `Bola ${f.replace("media", "média")}`;
  if (zona === "saque") return meu ? "Erro no seu saque" : "Erro no saque do adversário";
  if (ala === "meio") return `${bola} no meio`;
  const na = ala === "esquerda" || ala === "direita";
  return meu ? `${bola} ${na ? "na sua" : "no seu"} ${ala}` : `${bola} ${na ? "na" : "no"} ${ala} do adversário`;
}

// no computador os filtros ficam abertos; no celular, a mesa vem primeiro
const largo = matchMedia("(min-width:900px)"), abrirFiltros = () => { $("mais-filtros").open = largo.matches; $("mais-filtros").firstElementChild.hidden = largo.matches; };
largo.onchange = abrirFiltros;
abrirFiltros();

function mostrar() {
  const ligados = [...form.querySelectorAll("select")].filter(s => s.value).map(s => s.selectedOptions[0].textContent.toLowerCase().replace(/^./, c => s.name === "contra" ? c.toUpperCase() : c));
  if (form.elements.conferidos.checked) ligados.push("só conferidos");
  $("ligados").textContent = ligados.join(", ") || "nenhum";
  const d = dados[lado()], perdi = lado() === "perdi", verbo = perdi ? "perdido" : "ganho";
  mesa.dataset.lado = lado();
  document.querySelector(".com-nomes").dataset.lado = lado();
  $("titulo").textContent = dados.todos ? d.manchete.titulo : `Nenhum ponto ${verbo} com esses filtros`;
  $("conta").textContent = dados.todos ? d.manchete.texto : "Tire um filtro para ver mais pontos.";
  pintar(true);
  for (const b of mesa.querySelectorAll("button")) {
    const daqui = !!b.closest(".minha") === perdi, z = daqui && d.zonas[b.dataset.zona];
    b.innerHTML = z ? `<span>${z.n}</span>` : "";
    b.disabled = !z;
    b.ariaLabel = daqui ? `${nomeDaZona(b.dataset.zona)}: ${z ? plural(z.n, "ponto", "pontos") + `, ${z.pct}%. Ver os vídeos` : "nenhum ponto"}` : "";
    b.setAttribute("aria-pressed", daqui && b.dataset.zona === aberta);
  }
  const alas = [...document.querySelectorAll(".alas span")], ordem = perdi ? ["esquerda", "meio", "direita"] : ["direita", "meio", "esquerda"];
  alas.forEach((s, i) => { s.textContent = d.alas[ordem[i]].replace(/^./, c => c.toUpperCase()); });
  $("estimativa").textContent = d.alas.direita !== "direita" ? `Forehand e backhand são estimativa: contam ${perdi ? `a sua mão (${mao})` : "a mão do adversário"} e o lado em que a bola caiu.` :
    `Esquerda e direita ${perdi ? "suas" : "do adversário, que está de frente para você"}.`;
  const fora = [d.erros_de_saque && plural(d.erros_de_saque, "erro de saque", "erros de saque"), d.sem_lugar && `${plural(d.sem_lugar, "ponto", "pontos")} em que não deu para ver onde a bola caiu`].filter(Boolean);
  $("fora-do-mapa").textContent = (fora.length ? `Fora do mapa: ${fora.join(" e ")}.` : "") + (dados.sem_palpite ? ` Em ${plural(dados.sem_palpite, "ponto", "pontos")} a imagem não disse quem ganhou.` : "");
  situacoes(d, perdi);
  const {quem, como} = dados.acerto, pct = ([a, b]) => `${a} de ${b}`;
  $("acerto").textContent = !quem[1] ? "Confira alguns pontos e eu conto aqui quanto os palpites acertam nos seus vídeos." :
    `Nos ${plural(quem[1], "palpite que você conferiu", "palpites que você conferiu")}, quem ganhou estava certo em ${pct(quem)}` + (como[1] ? ` e como terminou, em ${pct(como)}.` : ".") + (quem[1] < 20 ? " Ainda é pouco para tirar uma média." : "");
}

// o tipo de mapa muda só o desenho: os pontos, as zonas e as contas são os mesmos
for (const opcao of document.querySelectorAll("#tipos input")) {
  opcao.checked = opcao.value === tipoDeMapa;
  opcao.onchange = () => { escolherTipo(opcao.value); pintar(true); };
}

function pintar(crescer) {
  const perdi = lado() === "perdi", solta = aberta && aberta !== "saque";
  $("regua").classList.toggle("em-degraus", tipoDeMapa === "manchas");
  $("regua").hidden = solta;                                      // com uma zona aberta aparecem as bolas de verdade, e a legenda passa a ser delas
  $("chaves").hidden = !solta;
  pintarCalor(mesa.querySelector("canvas"), dados[lado()].pontos.filter(p => p.lugar).map(p => ({lugar: p.lugar, meu: perdi, conferido: p.conferido})),
    {metade: perdi, foco: solta ? aberta : null, crescer});
}

function situacoes(d, perdi) {
  $("titulo-situacoes").textContent = perdi ? "O que mais custa pontos" : "De onde vêm os seus pontos";
  $("aviso-situacoes").textContent = !d.total ? "Mude os filtros ou confira mais pontos." : !d.conclui ? `Com ${plural(d.total, "ponto", "pontos")} não dá para concluir: pode ser acaso. A partir de ${d.total + d.faltam} eu aponto as situações.` :
    !d.situacoes.length ? "Nenhuma situação se repete o bastante: os pontos estão espalhados pela mesa." : !d.destaca ? "Por enquanto a diferença entre as zonas é pequena e ainda pode ser acaso. Mais partidas deixam isso claro." : "";
  $("situacoes").replaceChildren(...(d.conclui ? d.situacoes : []).map(s => {
    const li = document.createElement("li"), b = document.createElement("button"), t = (tag, texto) => { const e = document.createElement(tag); e.textContent = texto; return e; };
    b.type = "button";
    b.append(t("b", s.titulo), t("span", `${plural(s.n, "ponto", "pontos")}, ${s.pct}% dos que você ${perdi ? "perdeu" : "ganhou"}`), t("small", s.detalhe + (s.bolas > s.n ? `${s.detalhe ? ". " : ""}Caíram ali ${s.bolas} bolas ao todo` : "")));
    b.onclick = () => abrir(s.zona);
    b.dataset.zona = s.zona;
    li.append(b);
    return li;
  }));
}

function abrir(zona) {
  aberta = zona;
  pintar(false);
  fila = dados[lado()].pontos.filter(p => p.zona === zona);
  for (const b of mesa.querySelectorAll("button")) b.setAttribute("aria-pressed", !b.disabled && b.dataset.zona === zona);
  $("rever").hidden = false;
  $("titulo-rever").textContent = `${nomeDaZona(zona)}: ${plural(fila.length, "ponto", "pontos")}`;
  $("tiras").replaceChildren(...fila.map((p, i) => {
    const b = document.createElement("button"), img = new Image();
    b.type = "button";
    b.className = p.conferido ? "conferido" : "palpite";
    b.ariaLabel = `${p.frase}. Contra ${p.nome}, set ${p.set}`;
    img.src = p.capa;
    img.alt = "";
    img.loading = "lazy";
    b.append(img);
    b.onclick = () => tocar(i);
    return b;
  }));
  tocar(0);
  if ($("rever").getBoundingClientRect().top < 0 || $("legenda").getBoundingClientRect().bottom > innerHeight - 80) $("rever").scrollIntoView({behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth", block: "start"});
}
function tocar(i) {
  const p = fila[tocando = i], v = $("clipe");
  v.poster = p.capa;
  v.src = p.clipe;
  v.play().catch(() => {});
  [...$("tiras").children].forEach((b, k) => b.toggleAttribute("aria-current", k === i));
  $("tiras").children[i].scrollIntoView({block: "nearest", inline: "center"});
  const a = document.createElement("a");
  a.href = p.conferir;
  a.textContent = p.conferido ? "Mudar" : "Conferir";
  $("legenda").replaceChildren(`${i + 1} de ${fila.length}. ${p.frase}${p.conferido ? "" : ` (palpite, certeza ${p.certeza})`}. Contra ${p.nome}, set ${p.set}, ${p.data}. `, a);
}
$("clipe").onended = () => { if (tocando + 1 < fila.length) tocar(tocando + 1); };
function fechar() { const havia = aberta; aberta = null; if (havia) pintar(false); $("clipe").pause(); $("rever").hidden = true; for (const b of mesa.querySelectorAll("button")) b.setAttribute("aria-pressed", false); }
$("fechar").onclick = fechar;

form.onsubmit = e => e.preventDefault();
form.onchange = async e => {
  fechar();
  if (e.target.name === "lado") return mostrar();
  const q = new URLSearchParams([...new FormData(form)].filter(([k, v]) => v && k !== "lado")), meu = ++pedido;
  history.replaceState(null, "", "?" + q);
  try {
    const r = await fetch(form.dataset.dados + "?" + q);
    if (!r.ok || r.redirected) throw 0;
    const novos = await r.json();
    if (meu !== pedido) return;                            // já mudou de filtro de novo
    dados = novos;
    $("problema").hidden = true;
    mostrar();
  } catch { $("problema").textContent = "Não consegui atualizar o mapa. Confira a conexão e tente de novo."; $("problema").hidden = false; }
};
mostrar();
// veio de uma frase ou de uma situação de outra tela: já abre os vídeos daquele lugar
const pedida = new URLSearchParams(location.search).get("zona");
if (pedida && dados.perdi.pontos.some(p => p.zona === pedida)) abrir(pedida);
