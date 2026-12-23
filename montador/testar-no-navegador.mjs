/* Abre o montador pronto (dist/index.html, direto do disco) num Edge ou Chrome de verdade, sem janela, e confere a lista "pronto quando":
   montar muda o 3D e as notas; os dois modos acham combinações; a tela não trava na busca; cabe em 400 px; nenhum erro no console.
   Não instala nada: usa o navegador do computador.   node testar-no-navegador.mjs [pasta para as capturas] */
import {spawn} from "node:child_process";
import {createHash} from "node:crypto";
import {existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join, resolve} from "node:path";
import {pathToFileURL} from "node:url";

const NAVEGADORES = ["C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Google/Chrome/Application/chrome.exe", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/usr/bin/google-chrome", "/usr/bin/chromium"];
const programa = process.env.NAVEGADOR ?? NAVEGADORES.find(existsSync), pagina = pathToFileURL(resolve(import.meta.dirname, "dist/index.html")).href, capturas = process.argv[2];
if (!programa) { console.error("Não achei Edge nem Chrome. Diga onde está na variável NAVEGADOR."); process.exit(1); }
if (capturas) mkdirSync(capturas, {recursive: true});
const perfil = mkdtempSync(join(tmpdir(), "montador-")), janela = spawn(programa, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${perfil}`, "--no-first-run", "--enable-unsafe-swiftshader", "about:blank"], {stdio: ["ignore", "ignore", "pipe"]});
const espera = ms => new Promise(r => setTimeout(r, ms));
let falhas = 0;
const conferir = (certo, texto) => { console.log(`${certo ? "OK   " : "FALHA"} ${texto}`); if (!certo) falhas++; };

try {
  const porta = await new Promise((ok, nao) => { let t = ""; janela.stderr.on("data", d => { t += d; const m = t.match(/ws:\/\/127\.0\.0\.1:(\d+)/); if (m) ok(m[1]); }); setTimeout(() => nao(new Error("o navegador não abriu")), 20000); });
  const alvo = (await (await fetch(`http://127.0.0.1:${porta}/json`)).json()).find(x => x.type === "page"), fio = new WebSocket(alvo.webSocketDebuggerUrl), pendentes = new Map(), erros = [];
  await new Promise(r => fio.addEventListener("open", r));
  let n = 0;
  const mandar = (method, params = {}) => new Promise((ok, nao) => { pendentes.set(++n, {ok, nao}); fio.send(JSON.stringify({id: n, method, params})); });
  fio.addEventListener("message", e => {
    const r = JSON.parse(e.data);
    if (r.id) { const p = pendentes.get(r.id); pendentes.delete(r.id); return r.error ? p.nao(new Error(r.error.message)) : p.ok(r.result); }
    if (r.method === "Runtime.exceptionThrown") erros.push(r.params.exceptionDetails.exception?.description ?? r.params.exceptionDetails.text);
    if (r.method === "Runtime.consoleAPICalled" && r.params.type === "error") erros.push(r.params.args.map(a => a.value ?? a.description).join(" "));
    if (r.method === "Log.entryAdded" && r.params.entry.level === "error") erros.push(r.params.entry.text);
  });
  const rodar = async codigo => { const r = await mandar("Runtime.evaluate", {expression: `(async()=>{${codigo}})()`, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text); return r.result.value; };
  const tamanho = (width, height) => mandar("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor: 1, mobile: width < 600});
  const foto = async (nome, clip) => { const {data} = await mandar("Page.captureScreenshot", {format: "png", ...(clip ? {clip: {...clip, scale: 1}} : {})}); if (capturas && nome) writeFileSync(join(capturas, nome + ".png"), Buffer.from(data, "base64")); return createHash("md5").update(data).digest("hex"); };
  const ir = async tela => { await rodar(`location.hash="#/${tela}"`); await espera(500); };
  await Promise.all(["Page", "Runtime", "Log"].map(d => mandar(`${d}.enable`)));

  // 1. montar muda o 3D e os nove atributos
  await tamanho(1280, 860); await mandar("Page.navigate", {url: pagina}); await espera(2500);
  const caixa = await rodar(`const r=document.querySelector(".tres").getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height}`), notas = `[...document.querySelectorAll(".notas td b")].map(b=>+b.textContent)`;
  const antes = await rodar(`return ${notas}`), desenho = await foto(null, caixa); await foto("computador-refinar");
  conferir(antes.length === 18 && antes.every(v => v >= 1 && v <= 99), `18 notas na tela, nove de cada lado: ${antes.join(" ")}`);
  conferir(await rodar(`return !!document.querySelector(".tres canvas")`), "a raquete 3D abriu");
  const escolher = (vaga, texto) => rodar(`const e=ms=>new Promise(r=>setTimeout(r,ms));document.querySelector("${vaga} .peca").click();await e(250);const c=document.querySelector(".escolher input");Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(c,"${texto}");c.dispatchEvent(new Event("input",{bubbles:true}));await e(150);document.querySelector(".escolher .itens button").click();await e(1800);return document.querySelector("${vaga} b").textContent`);
  conferir(await escolher(".vaga.fh", "mark v") === "Mark V", "a borracha escolhida foi para o forehand");
  const depois = await rodar(`return ${notas}`), mudaram = depois.filter((v, i) => i % 2 === 0 && v !== antes[i]).length;
  conferir(mudaram === 9, `trocar a borracha mudou ${mudaram} das 9 notas do forehand`); conferir(depois.every((v, i) => i % 2 === 0 || v === antes[i]), "as notas do backhand ficaram iguais"); conferir(await foto(null, caixa) !== desenho, "o desenho 3D mudou");
  conferir(await rodar(`return document.querySelectorAll(".coluna-notas .serie.antes").length`) === 2, "o radar mostra a escolha anterior"); await escolher(".vaga.madeira", "cybershape"); await foto("computador-cybershape");
  conferir(await rodar(`const r=document.querySelector(".abrir input");Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(r,"1");r.dispatchEvent(new Event("input",{bubbles:true}));await new Promise(r=>setTimeout(r,1500));return document.querySelectorAll(".camadas li").length`) >= 9, "as camadas abrem e aparecem na lista"); await foto("computador-camadas");

  // 2 e 3. os dois modos, sem travar a tela
  const procurar = nivel => rodar(`const e=ms=>new Promise(r=>setTimeout(r,ms)),b=t=>[...document.querySelectorAll(".restricoes button")].find(x=>x.textContent===t);b("${nivel}").click();await e(150);
    let ultimo=performance.now(),maior=0,mede=true;(function f(t){maior=Math.max(maior,t-ultimo);ultimo=t;if(mede)requestAnimationFrame(f)})(ultimo);const t0=performance.now();document.querySelector(".resultado .principal").click();await e(60);
    let passos=0;while(!document.querySelector(".relatorio li")&&performance.now()-t0<60000){if(document.querySelector(".andando progress"))passos++;await e(25)}mede=false;return {achados:document.querySelectorAll(".relatorio li").length,ms:Math.round(performance.now()-t0),maior:Math.round(maior),passos,preco:document.querySelector(".porque .conta")?.textContent}`);
  await rodar(`[...document.querySelectorAll(".fichas button")].find(b=>b.textContent==="Mais controle").click()`);
  let r = await procurar("Profundo"); conferir(r.achados >= 5, `Refinar achou ${r.achados} trocas em ${r.ms} ms`); conferir(r.passos > 5 && r.maior < 200, `durante a busca profunda, a maior pausa da tela foi de ${r.maior} ms`); await foto("computador-relatorio");
  await ir("explorar"); await rodar(`const e=ms=>new Promise(r=>setTimeout(r,ms)),b=t=>[...document.querySelectorAll(".restricoes button")].find(x=>x.textContent===t);b("Preço máximo").click();await e(100);const i=document.querySelector(".teto input");Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(i,"900");i.dispatchEvent(new Event("input",{bubbles:true}));b("Yasaka").click();b("Nittaku").click();await e(100)`);
  r = await procurar("Equilibrado"); const reais = +(r.preco?.match(/R\$\s*([\d.]+)/)?.[1].replace(".", "") ?? 9999); conferir(r.achados >= 3 && reais <= 900, `Explorar com limite de R$ 900 e duas marcas achou ${r.achados}, a primeira por R$ ${reais}`);
  await rodar(`document.querySelector(".porque .principal").click();await new Promise(r=>setTimeout(r,900))`); conferir(await rodar(`return location.hash==="#/refinar"&&document.querySelectorAll(".notas td b").length===18`), "Montar esta leva a sugestão para a bancada");

  // 4. cabe em 400 px (e em 320)
  for (const largura of [400, 320]) {
    await tamanho(largura, 820); const sobra = [];
    for (const tela of ["refinar", "explorar", "borrachas", "madeiras", "calculos"]) { await ir(tela); const l = await rodar(`return document.documentElement.scrollWidth`); if (l > largura) sobra.push(`${tela} ${l}`); if (largura === 400) await foto(`celular-${tela}`); }
    conferir(!sobra.length, `as 5 telas cabem em ${largura} px${sobra.length ? `, menos ${sobra.join(", ")}` : ""}`);
  }
  // 5. console limpo
  conferir(!erros.length, erros.length ? `erros no console: ${erros.join(" | ")}` : "nenhum erro no console");
  await Promise.race([mandar("Browser.close").catch(() => {}), espera(1500)]);          // às vezes ele fecha antes de responder
} catch (e) { conferir(false, String(e?.stack ?? e)); } finally { janela.kill(); await espera(600); try { rmSync(perfil, {recursive: true, force: true}); } catch { /* o navegador ainda soltando os arquivos */ } }
console.log(falhas ? `${falhas} falha(s)` : "Tudo certo"); process.exit(falhas ? 1 : 0);
