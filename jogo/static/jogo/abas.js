// Transforma as partes de uma tela em abas. O endereço guarda a aba aberta, para o "voltar" cair no mesmo lugar.
for (const caixa of document.querySelectorAll("[data-abas]")) {
  const partes = [...caixa.querySelectorAll(":scope>[data-aba]")], fila = document.createElement("div");
  fila.className = partes.length > 2 ? "abas" : "abas par";
  fila.setAttribute("role", "tablist");
  const botoes = partes.map(parte => {
    const b = document.createElement("button");
    Object.assign(b, {type: "button", id: `aba-${parte.id}`, textContent: parte.dataset.aba});
    b.setAttribute("role", "tab");
    b.setAttribute("aria-controls", parte.id);
    parte.setAttribute("role", "tabpanel");
    parte.setAttribute("aria-labelledby", b.id);
    b.onclick = () => abrir(parte.id, true);
    fila.append(b);
    return b;
  });
  function abrir(id, guardar) {
    if (!partes.some(p => p.id === id)) id = partes[0].id;
    partes.forEach((p, n) => { p.hidden = p.id !== id; botoes[n].setAttribute("aria-selected", p.id === id); botoes[n].tabIndex = p.id === id ? 0 : -1; });
    if (guardar) history.replaceState(null, "", "#" + id);
  }
  fila.onkeydown = e => {
    const passo = {ArrowRight: 1, ArrowLeft: -1}[e.key];
    if (!passo) return;
    const b = botoes[(botoes.indexOf(document.activeElement) + passo + botoes.length) % botoes.length];
    b.focus();
    b.click();
  };
  caixa.prepend(fila);
  abrir(caixa.dataset.abrir || location.hash.slice(1));
}
