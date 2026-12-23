// Copiar o link do convite e mostrar só os sets que a partida pode ter.
for (const b of document.querySelectorAll("[data-copiar]")) b.onclick = async () => {
  const campo = b.previousElementSibling;
  campo.select();
  try { await navigator.clipboard.writeText(campo.value); } catch { document.execCommand("copy"); }
  b.textContent = "Copiado";
};

// nova partida: quem já jogou comigo entra com um toque, e o marcador só mostra os sets que a partida pode ter
const ficha = document.getElementById("form-partida");
if (ficha) {
  const grade = ficha.querySelector(".grade"), sets = [...ficha.querySelectorAll("[data-set]")], nome = ficha.elements.adversario_nome, titulo = grade.querySelector(".dois"), padrao = titulo.textContent;
  const atalhos = [...ficha.querySelectorAll("[data-nome]")];
  const mostrar = () => {
    const quantos = +ficha.elements.melhor_de.value;
    for (const s of sets) s.hidden = +s.dataset.set > quantos && ![...s.querySelectorAll("input")].some(i => i.value !== "");       // o que já foi digitado nunca some sem a pessoa ver
    for (const s of sets) for (const [i, campo] of [...s.querySelectorAll("input")].entries()) {
      const [meu, dele] = s.querySelectorAll("input");
      campo.classList.toggle("ganhou", meu.value !== "" && dele.value !== "" && (i ? +dele.value > +meu.value : +meu.value > +dele.value));
    }
  };
  const batizar = () => {
    titulo.textContent = nome.value.trim() || padrao;
    for (const b of atalhos) b.setAttribute("aria-pressed", b.dataset.nome === nome.value.trim());
  };
  ficha.addEventListener("input", () => { mostrar(); batizar(); });
  for (const b of atalhos) b.onclick = () => { nome.value = b.dataset.nome; batizar(); };
  mostrar();
  batizar();
}
