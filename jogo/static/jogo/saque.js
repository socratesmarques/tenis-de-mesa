// O raio-x do saque: uma marca por saque na mesa do adversário, a conta de cada zona e os vídeos.
const pontos = ler("pontos"), zonas = ler("zonas"), form = $("filtros"), mesa = document.querySelector(".mesao"), tela = mesa.querySelector("canvas");
let aberta = null;

form.onchange = () => form.requestSubmit();
const largo = matchMedia("(min-width:900px)"), abrirFiltros = () => { $("mais-filtros").open = largo.matches; $("mais-filtros").firstElementChild.hidden = largo.matches; };
largo.onchange = abrirFiltros;
abrirFiltros();
const ligados = [...form.querySelectorAll("select")].filter(s => s.value).map(s => s.name === "contra" ? s.selectedOptions[0].textContent : s.selectedOptions[0].textContent.toLowerCase());
if (form.elements.conferidos.checked) ligados.push("só conferidos");
$("ligados").textContent = ligados.join(", ") || "nenhum";

// bola dourada: ganhei o ponto. Xis: perdi. Sem saber quem ganhou, só um pontinho
function pintar() {
  pintarCalor(tela, [], {metade: false});
  const c = tela.getContext("2d"), L = tela.width, A = tela.height, raio = Math.max(11, 25 - pontos.length / 12);
  for (const p of pontos) {
    const [x, y] = noTampo(p.lugar, false);
    c.globalAlpha = aberta && p.zona !== aberta ? .22 : 1;
    c.beginPath();
    if (p.ganhou === false) {
      const d = raio * .72;
      c.moveTo(x * L - d, y * A - d); c.lineTo(x * L + d, y * A + d); c.moveTo(x * L + d, y * A - d); c.lineTo(x * L - d, y * A + d);
      c.strokeStyle = "#f6f4f1"; c.lineWidth = raio * .42; c.lineCap = "round"; c.stroke();
    } else {
      c.arc(x * L, y * A, p.ganhou ? raio : raio * .35, 0, 7);
      c.fillStyle = p.ganhou ? "#ffb000" : "#b4bccf"; c.fill();
      if (p.ganhou) { c.strokeStyle = "#26386e"; c.lineWidth = raio * .2; c.stroke(); }
    }
  }
  c.globalAlpha = 1;
}

function abrir(zona) {
  aberta = zona;
  pintar();
  fila = pontos.filter(p => p.zona === zona);
  marcar();
  abrirVideos(`Saque ${zonas[zona].nome}: ${plural(fila.length, "ponto", "pontos")}`);
}
function fechar() { aberta = null; pintar(); marcar(); fecharVideos(); }
function marcar() { for (const b of document.querySelectorAll(".metade.dele button, #saques button")) b.setAttribute("aria-pressed", !b.disabled && b.dataset.zona === aberta); }

montarZonas(mesa, ({zona, meu}) => { if (!meu) abrir(zona); });
for (const b of mesa.querySelectorAll(".metade button")) {
  const z = !b.closest(".minha") && zonas[b.dataset.zona];
  b.disabled = !z;
  if (!z) continue;
  b.innerHTML = `<span>${z.ganhos}/${z.n}</span>`;
  b.ariaLabel = `Saque ${z.nome}: ganhei ${z.ganhos} de ${z.n}. Ver os vídeos`;
}
for (const b of document.querySelectorAll("#saques button")) b.onclick = () => abrir(b.dataset.zona);
$("fechar").onclick = fechar;
pintar();
