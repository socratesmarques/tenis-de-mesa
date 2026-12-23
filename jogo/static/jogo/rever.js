// Os vídeos de uma zona, um atrás do outro. Serve ao mapa e ao raio-x do saque; o desenho está em rever.html.
const $ = id => document.getElementById(id), ler = id => JSON.parse($(id).textContent), plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;
let fila = [], tocando = 0;

function abrirVideos(titulo) {
  $("rever").hidden = false;
  $("titulo-rever").textContent = titulo;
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
function fecharVideos() { $("clipe").pause(); $("rever").hidden = true; }
