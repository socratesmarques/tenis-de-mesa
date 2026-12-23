// A bola atravessa a mesa quicando conforme o trabalho anda. p vai de 0 a 1.
const SALTOS = 5;
function atravessar(p) {
  const caixa = document.querySelector(".travessia"), bola = caixa.querySelector("span"), salto = Math.min(p, .9999) * SALTOS % 1;
  caixa.classList.remove("sem");
  bola.style.left = 100 * p + "%";
  bola.style.setProperty("--altura", p >= 1 ? 0 : 4 * salto * (1 - salto));
}
