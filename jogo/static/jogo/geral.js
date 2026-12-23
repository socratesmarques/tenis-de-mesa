// Copiar o link do convite e mostrar só os sets que a partida pode ter.
for (const b of document.querySelectorAll("[data-copiar]")) b.onclick = async () => {
  const campo = b.previousElementSibling;
  campo.select();
  try { await navigator.clipboard.writeText(campo.value); } catch { document.execCommand("copy"); }
  b.textContent = "Copiado";
};

const melhorDe = document.getElementById("id_melhor_de");
if (melhorDe) {
  const mostrar = () => {
    for (const s of document.querySelectorAll("[data-set]")) {
      const sobra = +s.dataset.set > +melhorDe.value, preenchido = [...s.querySelectorAll("input")].some(i => i.value !== "");
      s.hidden = sobra && !preenchido;             // o que já foi digitado nunca some sem a pessoa ver
    }
  };
  melhorDe.onchange = mostrar;
  mostrar();
  const nome = document.getElementById("id_adversario_nome"), titulo = document.querySelector(".grade>.dois"), padrao = titulo.textContent;
  nome.oninput = () => { titulo.textContent = nome.value.trim() || padrao; };
  nome.oninput();
}
