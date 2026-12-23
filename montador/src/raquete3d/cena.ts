// A raquete em 3D. Só desenha quando algo se mexe: parada, não gasta bateria.
import * as THREE from "three";
import {RoomEnvironment} from "three/examples/jsm/environments/RoomEnvironment.js";
import type {Madeira} from "../modelo/tipos.ts";
import {chapa, contornoDaBorracha, contornoDaMadeira, meioCabo, type Camada} from "./formas.ts";

export type Vista = "fh" | "bh";
export type Etiqueta = {x: number; y: number};
export type Cena = {montar: (m: Madeira | null, camadas: Camada[]) => void; ver: (v: Vista) => void; abrir: (quanto: number) => void; girar: (dx: number, dy: number) => void; destruir: () => void};

const parado = matchMedia("(prefers-reduced-motion: reduce)");
const ESPACO = 15;                                                      // milímetros entre uma camada e outra, com a raquete aberta
const sorteio = (s: number) => () => (s = (s * 16807) % 2147483647) / 2147483647;

function veio(cor: string, semente: number): THREE.CanvasTexture {      // a madeira: riscos finos ao longo do comprimento
  const c = document.createElement("canvas"), g = c.getContext("2d")!, r = sorteio(semente); c.width = 256; c.height = 512;
  g.fillStyle = cor; g.fillRect(0, 0, 256, 512);
  for (let i = 0; i < 150; i++) {
    const x = r() * 256, a = 2 + r() * 5, f = r() * 6;
    g.strokeStyle = r() < .6 ? `rgba(88,52,18,${.04 + r() * .13})` : `rgba(255,244,214,${.05 + r() * .14})`; g.lineWidth = .5 + r() * 1.8; g.beginPath();
    for (let y = -10; y <= 522; y += 26) g.lineTo(x + Math.sin(y / 90 + f) * a, y);
    g.stroke();
  }
  return textura(c, 1 / 190, 1 / 330);
}
function trama(): THREE.CanvasTexture {                                  // a fibra: carbono escuro com o fio dourado e verde do tecido
  const c = document.createElement("canvas"), g = c.getContext("2d")!; c.width = c.height = 64;
  g.fillStyle = "#20272d"; g.fillRect(0, 0, 64, 64);
  for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) { g.fillStyle = (i + j) % 2 ? "#3a454d" : i % 2 ? "#6f8a52" : "#2b3339"; g.fillRect(i * 16 + 1, j * 16 + 1, 14, 14); }
  return textura(c, 1 / 14, 1 / 14);
}
function textura(c: HTMLCanvasElement, u: number, v: number) {
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(u, v); t.offset.set(.5, .5); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t;
}
function letreiro(texto: string, claro: boolean): THREE.Mesh {
  const c = document.createElement("canvas"), g = c.getContext("2d")!; c.width = 768; c.height = 96;
  g.font = "600 50px 'Segoe UI Variable Display', system-ui, sans-serif"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillStyle = claro ? "rgba(255,255,255,.82)" : "rgba(20,20,20,.72)"; g.fillText(texto, 384, 50, 740);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  return new THREE.Mesh(new THREE.PlaneGeometry(76, 9.5), new THREE.MeshBasicMaterial({map: t, transparent: true, depthWrite: false}));
}

export function criarCena(caixa: HTMLElement, aoDesenhar: (e: Etiqueta[]) => void): Cena {
  const render = new THREE.WebGLRenderer({antialias: true, alpha: true, powerPreference: "low-power"});
  render.setPixelRatio(Math.min(2, devicePixelRatio)); render.outputColorSpace = THREE.SRGBColorSpace; render.toneMapping = THREE.ACESFilmicToneMapping; render.toneMappingExposure = 1.12;
  render.domElement.setAttribute("aria-hidden", "true"); caixa.append(render.domElement);
  const cena = new THREE.Scene(), camera = new THREE.PerspectiveCamera(26, 1, 50, 3000), pmrem = new THREE.PMREMGenerator(render), sala = pmrem.fromScene(new RoomEnvironment(), .04);
  cena.environment = sala.texture; cena.environmentIntensity = .42;
  const sol = new THREE.DirectionalLight("#fff3dd", 1.15); sol.position.set(180, 320, 420); cena.add(sol);
  const perto = new THREE.PointLight("#ffe9c4", 2.3e5, 0, 2); perto.position.set(-150, 250, 260); cena.add(perto);          // de perto, para a borracha ter um lado claro e um escuro
  const fundo = new THREE.DirectionalLight("#7f9be8", 1.3); fundo.position.set(-320, 60, -260); cena.add(fundo);
  const raiz = new THREE.Group(), pilha = new THREE.Group(); raiz.add(pilha); cena.add(raiz); pilha.position.y = 46;

  type Peca = {obj: THREE.Object3D; z: number; ordem: number; entra: number; chave: string; topo: number};
  let pecas: Peca[] = [], vez = 0, ultimo = 0, vivo = true;
  // onde está e para onde vai: giro de lado, inclinação e quanto está aberta
  const agora = {giro: -.95, tomba: .1, aberta: 0}, alvo = {giro: -.42, tomba: .12, aberta: 0};
  let embalo = 0, arrastando = false;

  function arrumar() {
    const l = caixa.clientWidth, a = caixa.clientHeight;
    if (!l || !a) return;
    render.setSize(l, a, false); camera.aspect = l / a;
    const alto = 292 + 34 * agora.aberta, larg = 212 + 34 * agora.aberta, meio = Math.tan(camera.fov * Math.PI / 360);
    camera.position.set(0, 0, Math.max(alto / 2 / meio, larg / 2 / meio / camera.aspect)); camera.updateProjectionMatrix();
  }
  function quadro(t: number) {
    vez = 0;
    if (!vivo) return;
    const dt = Math.min(.05, (t - ultimo) / 1000 || .016), pressa = parado.matches ? 1 : 1 - Math.exp(-dt * 7);
    ultimo = t;
    if (!arrastando && Math.abs(embalo) > .02) { alvo.giro += embalo * dt; embalo *= Math.exp(-dt * 3.2); }
    let mexe = Math.abs(embalo) > .02 && !arrastando;
    for (const k of ["giro", "tomba", "aberta"] as const) { const d = alvo[k] - agora[k]; if (Math.abs(d) > .0015) { agora[k] += d * (arrastando && k !== "aberta" ? .5 : pressa); mexe = true; } else agora[k] = alvo[k]; }
    for (const p of pecas) {
      if (p.entra) { p.entra = parado.matches || Math.abs(p.entra) < .3 ? 0 : p.entra * Math.exp(-dt * 6.5); mexe = true; }
      p.obj.position.z = p.z + p.ordem * ESPACO * agora.aberta + p.entra;
    }
    raiz.rotation.set(agora.tomba, agora.giro - .62 * agora.aberta, 0); pilha.rotation.z = -.2 * (1 - .6 * agora.aberta);
    arrumar();
    render.render(cena, camera);
    const p = new THREE.Vector3(), l = caixa.clientWidth, a = caixa.clientHeight;
    aoDesenhar(agora.aberta < .5 ? [] : pecas.filter(x => x.topo).map(x => { p.set(0, x.topo, 0); x.obj.localToWorld(p).project(camera); return {x: (p.x + 1) / 2 * l, y: (1 - p.y) / 2 * a}; }));
    if (mexe) pedir();
  }
  const pedir = () => { if (!vez && vivo) { if (performance.now() - ultimo > 200) ultimo = performance.now(); vez = requestAnimationFrame(quadro); } };
  const jogarFora = (o: THREE.Object3D) => o.traverse(x => { const m = x as THREE.Mesh; m.geometry?.dispose(); for (const y of [m.material].flat()) if (y) { (y as THREE.MeshStandardMaterial).map?.dispose(); y.dispose(); } });

  function montar(m: Madeira | null, camadas: Camada[]) {
    const antes = new Set(pecas.map(p => p.chave)); for (const p of pecas) { pilha.remove(p.obj); jogarFora(p.obj); }
    pecas = [];
    if (m) {
      const daMadeira = contornoDaMadeira(m), daBorracha = contornoDaBorracha(m), total = camadas.reduce((s, c) => s + c.mm, 0), alto = m.face.valor[0], primeiras = !antes.size;
      let z = camadas.filter(c => c.lado === "fh").reduce((s, c) => s + c.mm, 0) + (total - camadas.reduce((s, c) => s + (c.lado ? c.mm : 0), 0)) / 2; const meio = (camadas.length - 1) / 2;
      camadas.forEach((c, i) => {
        z -= c.mm;                                                       // z é o fundo desta camada; a frente (forehand) olha para +z
        const g = new THREE.Group(), borracha = c.lado, chave = `${borracha ?? "m"}|${borracha ? c.nome : m.id + i}|${c.cor}|${m.id}`;
        if (c.tipo === "folha") {
          const b = c.borracha!, liso = b.tipo === "lisa" || b.tipo === "anti", base = liso ? c.mm : .55, material = new THREE.MeshPhysicalMaterial({color: c.cor, roughness: b.tipo === "anti" ? .72 : b.familia === "pegajosa" || b.familia === "hibrida" ? .36 : .48, specularIntensity: .45, clearcoat: liso ? .1 : 0, clearcoatRoughness: .4});
          const placa = new THREE.Mesh(chapa(daBorracha, base, .15), material), frente = borracha === "fh" ? 1 : -1; placa.position.z = liso || borracha === "bh" ? (liso ? 0 : c.mm - base) : 0; g.add(placa);
          if (!liso) {                                                   // os pinos de verdade, um por um
            const raio = b.tipo === "pinos-longos" ? .62 : .85, passo = b.tipo === "pinos-longos" ? 2.3 : 2.5, pino = c.mm - base + (b.tipo === "pinos-longos" ? .6 : 0), pontos = daBorracha.getPoints(), lugares: THREE.Vector2[] = [], [H, W] = m.face.valor;
            for (let y = -H / 2 + 16, k = 0; y < H / 2 - 1; y += passo * .87, k++) for (let x = -W / 2 + (k % 2) * passo / 2; x < W / 2; x += passo) if (dentro(pontos, x, y, 1.3)) lugares.push(new THREE.Vector2(x, y));
            const pinos = new THREE.InstancedMesh(new THREE.CylinderGeometry(raio, raio * 1.12, pino, 7).rotateX(Math.PI / 2), material, lugares.length), q = new THREE.Matrix4();
            lugares.forEach((p, j) => pinos.setMatrixAt(j, q.makeTranslation(p.x, p.y, frente > 0 ? base + pino / 2 : c.mm - base - pino / 2))); g.add(pinos);
          }
          const nome = letreiro(b.nome.toUpperCase(), new THREE.Color(c.cor).getHSL({h: 0, s: 0, l: 0}).l < .6); nome.position.set(0, -alto / 2 + 23, frente > 0 ? c.mm + .25 + (liso ? 0 : .6) : -.25 - (liso ? 0 : .6)); if (frente < 0) nome.rotation.y = Math.PI; g.add(nome);
        } else if (c.tipo === "esponja") g.add(new THREE.Mesh(chapa(daBorracha, c.mm), new THREE.MeshStandardMaterial({color: c.cor, roughness: .95})));
        else {
          const lado = new THREE.MeshStandardMaterial({color: c.tipo === "fibra" ? "#1c2327" : new THREE.Color(c.cor).multiplyScalar(.82), roughness: .7});
          g.add(new THREE.Mesh(chapa(daMadeira, c.mm), [new THREE.MeshStandardMaterial({map: c.tipo === "fibra" ? trama() : veio(c.cor, 11 + i * 7), roughness: c.tipo === "fibra" ? .4 : .58}), lado]));
          if (i === camadas.findIndex(x => !x.lado) || i === camadas.findLastIndex(x => !x.lado)) {          // o cabo é colado nas lâminas de fora
            const tras = i !== camadas.findIndex(x => !x.lado), cabo = new THREE.Mesh(meioCabo(-alto / 2 + 5), new THREE.MeshPhysicalMaterial({map: punho(), roughness: .5, clearcoat: .25, side: THREE.DoubleSide}));
            cabo.position.z = tras ? 0 : c.mm; if (tras) cabo.rotation.y = Math.PI; g.add(cabo);
          }
        }
        pilha.add(g);
        const novo = !antes.has(chave) && !primeiras; pecas.push({obj: g, z, ordem: meio - i, entra: novo ? (borracha === "bh" ? -70 : borracha === "fh" ? 70 : 0) : 0, chave, topo: alto / 2 + 5});
      });
    }
    pedir();
  }

  // ---------- mexer com o dedo ou o mouse: de lado gira; para cima e para baixo a página rola no celular
  let x0 = 0, y0 = 0, t0 = 0;
  const tela = render.domElement; tela.style.touchAction = "pan-y"; tela.style.cursor = "grab";
  const aperta = (e: PointerEvent) => { arrastando = true; embalo = 0; x0 = e.clientX; y0 = e.clientY; t0 = e.timeStamp; tela.setPointerCapture(e.pointerId); tela.style.cursor = "grabbing"; };
  const move = (e: PointerEvent) => {
    if (!arrastando) return;
    const dx = e.clientX - x0, dy = e.clientY - y0, dt = Math.max(1, e.timeStamp - t0); x0 = e.clientX; y0 = e.clientY; t0 = e.timeStamp;
    alvo.giro += dx * .0095; if (e.pointerType === "mouse") alvo.tomba = Math.min(.9, Math.max(-.7, alvo.tomba + dy * .005)); embalo = dx * .0095 / dt * 1000 * .5; pedir();
  };
  const solta = () => { arrastando = false; if (parado.matches) embalo = 0; tela.style.cursor = "grab"; pedir(); };
  tela.addEventListener("pointerdown", aperta); tela.addEventListener("pointermove", move); tela.addEventListener("pointerup", solta); tela.addEventListener("pointercancel", solta);
  const tamanho = new ResizeObserver(pedir); tamanho.observe(caixa);
  document.fonts?.ready.then(() => pedir());

  return {
    montar,
    ver: v => { embalo = 0; const maisPerto = (a: number) => a + 2 * Math.PI * Math.round((alvo.giro - a) / (2 * Math.PI)); alvo.giro = maisPerto(v === "fh" ? -.42 : Math.PI - .42); alvo.tomba = .12; pedir(); },
    abrir: q => { alvo.aberta = q; pedir(); },
    girar: (dx, dy) => { embalo = 0; alvo.giro += dx; alvo.tomba = Math.min(.9, Math.max(-.7, alvo.tomba + dy)); pedir(); },
    destruir: () => { vivo = false; if (vez) cancelAnimationFrame(vez); tamanho.disconnect(); for (const p of pecas) jogarFora(p.obj); sala.dispose(); pmrem.dispose(); render.dispose(); render.forceContextLoss(); tela.remove(); },
  };
}
function dentro(p: THREE.Vector2[], x: number, y: number, folga: number): boolean {
  let d = false, perto = Infinity;
  for (let i = 0, j = p.length - 1; i < p.length; j = i++) {
    const a = p[i], b = p[j];
    if (a.y > y !== b.y > y && x < (b.x - a.x) * (y - a.y) / (b.y - a.y) + a.x) d = !d;
    const lx = b.x - a.x, ly = b.y - a.y, t = Math.min(1, Math.max(0, ((x - a.x) * lx + (y - a.y) * ly) / (lx * lx + ly * ly || 1))); perto = Math.min(perto, Math.hypot(a.x + t * lx - x, a.y + t * ly - y));
  }
  return d && perto > folga;
}
function punho(): THREE.CanvasTexture {                                  // cabo de duas madeiras com um filete dourado
  const c = document.createElement("canvas"), g = c.getContext("2d")!, r = sorteio(5); c.width = 256; c.height = 512;
  g.fillStyle = "#1a2647"; g.fillRect(0, 0, 256, 512); g.fillStyle = "#c08a4c"; g.fillRect(82, 0, 92, 512); g.fillStyle = "#ffb000"; g.fillRect(78, 0, 5, 512); g.fillRect(173, 0, 5, 512);
  for (let i = 0; i < 80; i++) { g.strokeStyle = `rgba(60,34,10,${r() * .22})`; g.lineWidth = .6 + r(); const x = 86 + r() * 84; g.beginPath(); g.moveTo(x, 0); g.lineTo(x + r() * 8 - 4, 512); g.stroke(); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t;
}
