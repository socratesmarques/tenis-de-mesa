// Os filtros do saque e dos momentos: mudar um recarrega a tela. No computador ficam abertos; no celular, o desenho vem primeiro.
const form = $("filtros");
form.onchange = () => form.requestSubmit();
const largo = matchMedia("(min-width:900px)"), abrirFiltros = () => { $("mais-filtros").open = largo.matches; $("mais-filtros").firstElementChild.hidden = largo.matches; };
largo.onchange = abrirFiltros;
abrirFiltros();
const ligados = [...form.querySelectorAll("select")].filter(s => s.value).map(s => s.name === "contra" ? s.selectedOptions[0].textContent : s.selectedOptions[0].textContent.toLowerCase());
if (form.elements.conferidos.checked) ligados.push("só conferidos");
$("ligados").textContent = ligados.join(", ") || "nenhum";
