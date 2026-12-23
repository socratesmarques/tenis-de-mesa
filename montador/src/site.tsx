// A entrada do montador dentro do site. Ele fica numa "sombra" da página: o estilo do site não mexe nele, nem o dele no site.
import {createRoot} from "react-dom/client";
import {App} from "./App.tsx";
import {entrarNoSite} from "./ambiente.ts";
import estilo from "./estilo.css?inline";
import doSite from "./site.css?inline";

const casa = document.getElementById("raquete")!, folha = new CSSStyleSheet(), app = document.createElement("div");
entrarNoSite({...JSON.parse(document.getElementById("raquete-dados")!.textContent!), ...casa.dataset});
folha.replaceSync(estilo + doSite);
const sombra = casa.attachShadow({mode: "open"});
sombra.adoptedStyleSheets = [folha];
app.className = "app";
sombra.append(app);
casa.removeAttribute("aria-busy");
createRoot(app).render(<App/>);
