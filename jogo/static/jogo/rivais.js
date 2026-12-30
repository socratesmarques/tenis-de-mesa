// Adversários: procurar pelo nome, sem ligar para acento
const procurar = document.getElementById("procurar"), rivais = [...document.querySelectorAll(".rivais li")], quantos = document.getElementById("quantos");
const simples = t => t.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim();
procurar.oninput = () => {
  for (const li of rivais) li.hidden = !simples(li.dataset.busca).includes(simples(procurar.value));
  const n = rivais.filter(li => !li.hidden).length;
  quantos.textContent = n ? `${n} adversário${n === 1 ? "" : "s"}` : "Ninguém com esse nome";
};
document.getElementById("busca").hidden = false;
procurar.oninput();                                    // o navegador guarda o que estava escrito quando se volta à página
