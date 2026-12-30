// O navegador do teste_telas.py, que prepara o site e chama este. Não instala nada: fala direto com o Edge ou o Chrome do computador.
import {spawn} from "node:child_process";
import {existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

const [site, email, senha, fotos] = process.argv.slice(2);
const NAVEGADORES = ["C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/usr/bin/google-chrome", "/usr/bin/chromium"];
const programa = process.env.NAVEGADOR ?? NAVEGADORES.find(existsSync);
if (!programa) { console.error("Não testei as telas: não achei Edge nem Chrome. Diga onde está na variável NAVEGADOR."); process.exit(1); }
if (fotos) mkdirSync(fotos, {recursive: true});
const perfil = mkdtempSync(join(tmpdir(), "telas-")), raiz = process.getuid?.() === 0 ? ["--no-sandbox"] : [];
const janela = spawn(programa, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${perfil}`, "--no-first-run", "--enable-unsafe-swiftshader", "--mute-audio", ...raiz, "about:blank"], {stdio: ["ignore", "ignore", "pipe"]});
const espera = ms => new Promise(r => setTimeout(r, ms));
let falhas = 0;
const conferir = (certo, texto, detalhe = "") => { console.log(`${certo ? "OK   " : "FALHA"} ${texto}${certo || !detalhe ? "" : ": " + detalhe}`); if (!certo) falhas++; };

try {
  const porta = await new Promise((ok, nao) => { let t = ""; janela.stderr.on("data", d => { t += d; const m = t.match(/ws:\/\/127\.0\.0\.1:(\d+)/); if (m) ok(m[1]); }); setTimeout(() => nao(new Error("o navegador não abriu")), 20000); });
  const alvo = (await (await fetch(`http://127.0.0.1:${porta}/json`)).json()).find(x => x.type === "page"), fio = new WebSocket(alvo.webSocketDebuggerUrl), pendentes = new Map(), erros = [];
  await new Promise(r => fio.addEventListener("open", r));
  let n = 0, aoCarregar = null;
  const mandar = (method, params = {}) => new Promise((ok, nao) => { pendentes.set(++n, {ok, nao}); fio.send(JSON.stringify({id: n, method, params})); });
  fio.addEventListener("message", e => {
    const r = JSON.parse(e.data);
    if (r.id) { const p = pendentes.get(r.id); pendentes.delete(r.id); return r.error ? p.nao(new Error(r.error.message)) : p.ok(r.result); }
    if (r.method === "Page.loadEventFired") aoCarregar?.();
    const texto = r.method === "Runtime.exceptionThrown" ? r.params.exceptionDetails.exception?.description ?? r.params.exceptionDetails.text
      : r.method === "Runtime.consoleAPICalled" && r.params.type === "error" ? r.params.args.map(a => a.value ?? a.description).join(" ") : r.method === "Log.entryAdded" && r.params.entry.level === "error" ? `${r.params.entry.text} ${r.params.entry.url ?? ""}` : "";
    if (texto && !texto.includes("ViewTransition") && !texto.includes("Transition was")) erros.push(texto);          // a passagem entre telas interrompida não é defeito
  });
  const rodar = async codigo => { const r = await mandar("Runtime.evaluate", {expression: `(async()=>{${codigo}})()`, awaitPromise: true, returnByValue: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text); return r.result.value; };
  const ir = async rota => { const pronto = new Promise(r => { aoCarregar = r; }); await mandar("Page.navigate", {url: site + rota}); await Promise.race([pronto, espera(15000)]); await espera(250); };
  const apertar = async (key, ms = 0) => { for (const type of ["keyDown", "keyUp"]) await mandar("Input.dispatchKeyEvent", {type, key, ...(type === "keyDown" && key.length === 1 ? {text: key} : {})}); await espera(ms); };
  const ate = async (codigo, limite = 5000) => { for (const fim = Date.now() + limite; Date.now() < fim; await espera(60)) if (await rodar(`return ${codigo}`)) return true; return false; };
  await Promise.all(["Page", "Runtime", "Log", "DOM", "Network"].map(d => mandar(`${d}.enable`)));

  // 0. antes de entrar: a página inicial toca o rali quando se pede, e nada sai pelo lado
  for (const [nome, width] of [["computador", 1440], ["celular pequeno", 320]]) {
    await mandar("Emulation.setDeviceMetricsOverride", {width, height: 800, deviceScaleFactor: 1, mobile: width < 600});
    const largas = [];
    erros.length = 0;
    for (const rota of ["/", "/conta/login/", "/conta/signup/", "/conta/password/reset/", "/privacidade/"]) {
      await ir(rota);
      if (await rodar(`return document.documentElement.scrollWidth>innerWidth+1`)) largas.push(rota);
      if (fotos) writeFileSync(join(fotos, `${nome}-fora${rota.replaceAll("/", "-")}.png`), Buffer.from((await mandar("Page.captureScreenshot", {format: "png", captureBeyondViewport: true})).data, "base64"));
    }
    conferir(!erros.length && !largas.length, `as telas de quem não entrou, ${nome}`, [...erros, ...largas].join(" | "));
  }
  await ir("/");
  await rodar(`document.querySelector(".pausa").click()`);
  conferir(await ate(`document.querySelector(".filme.ligado.tocando")&&+document.querySelector("[data-golpes]").textContent>0`, 8000), "o botão da página inicial toca o rali analisado");
  await rodar(`document.querySelector(".pausa").click()`);
  conferir(await rodar(`return !document.querySelector(".filme.tocando")&&document.querySelector(".pausa").ariaLabel==="Continuar o rali"`), "e pausa");
  await mandar("Emulation.setDeviceMetricsOverride", {width: 1280, height: 860, deviceScaleFactor: 1, mobile: false});

  await ir("/conta/login/");
  await rodar(`document.querySelector("[name=login]").value=${JSON.stringify(email)};document.querySelector("[name=password]").value=${JSON.stringify(senha)};document.querySelector("main form button").click()`);
  conferir(await ate(`location.pathname==="/partidas/" && document.readyState==="complete"`), "entrar na conta");

  // 1. todas as telas, no computador e no celular
  const partida = await rodar(`return document.querySelector("#jogos a").getAttribute("href")`);
  await ir(partida);
  const video = await rodar(`return document.querySelector(".fita a").getAttribute("href")`), conferencia = `${video}conferir/`;
  const telas = ["/partidas/", "/partidas/nova/", partida, video, conferencia, `${partida}relatorio/`, "/mapa/", "/saque/", "/momentos/", "/treino/", "/evolucao/", "/adversarios/", "/adversarios/1/", "/adversarios/3/#plano", "/partidas/3/relatorio/", "/perfil/", "/raquete/", "/convites/", "/privacidade/"];
  for (const [nome, width, height] of [["computador", 1280, 860], ["celular", 390, 844], ["celular pequeno", 320, 640]]) {
    await mandar("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor: 1, mobile: width < 600});
    const largas = [];
    erros.length = 0;
    for (const rota of telas) {
      const antes = erros.length;
      await ir(rota);
      if (await rodar(`return document.documentElement.scrollWidth>innerWidth+1`)) largas.push(rota);
      if (erros.length > antes) erros.push(`(em ${rota})`);
      if (fotos) writeFileSync(join(fotos, `${nome}${rota.replaceAll(/[/#]/g, "-")}.png`), Buffer.from((await mandar("Page.captureScreenshot", {format: "png", captureBeyondViewport: true})).data, "base64"));
    }
    conferir(!erros.length, `${telas.length} telas sem erro, ${nome}`, erros.join(" | "));
    conferir(!largas.length, `nada sai pelo lado, ${nome}`, largas.join(" "));
  }
  await mandar("Emulation.setDeviceMetricsOverride", {width: 1280, height: 860, deviceScaleFactor: 1, mobile: false});

  // o período recarrega a tela, e a busca de adversário não liga para acento nem maiúscula
  await ir("/partidas/");
  await rodar(`const s=document.querySelector("#periodo select");s.value="30";s.dispatchEvent(new Event("change",{bubbles:true}))`);
  conferir(await ate(`location.search==="?dias=30"&&document.readyState==="complete"&&document.querySelectorAll("#jogos .jogo").length===2`), "o período muda a lista de partidas");
  await ir("/adversarios/");
  conferir(await rodar(`const c=document.getElementById("procurar");c.value="RÚI";c.dispatchEvent(new Event("input"));const a=[...document.querySelectorAll(".rivais li:not([hidden])")];return a.length===1&&a[0].textContent.includes("Rui")&&document.getElementById("quantos").textContent==="1 adversário"`), "a busca de adversário acha pelo nome");

  // a mesa inteira continua respondendo ao toque depois de mudar de tamanho: o toque cai na zona que está debaixo do dedo
  for (const width of [390, 1280]) {
    await ir("/mapa/");
    await mandar("Emulation.setDeviceMetricsOverride", {width, height: 860, deviceScaleFactor: 1, mobile: width < 600});
    await espera(700);
    const onde = await rodar(`const b=document.querySelector(".minha button:not(:disabled)");b.scrollIntoView({block:"center",behavior:"instant"});const r=b.getBoundingClientRect();return {x:r.x+r.width*.6,y:r.y+r.height*.6,zona:b.dataset.zona}`);
    for (const type of ["mousePressed", "mouseReleased"]) await mandar("Input.dispatchMouseEvent", {type, x: onde.x, y: onde.y, button: "left", clickCount: 1});
    conferir(await ate(`document.querySelector(".minha button[aria-pressed=true]")?.dataset.zona===${JSON.stringify(onde.zona)}`), `tocar na mesa abre a zona certa em ${width} px`);
  }

  // 2. os mapas abrem os vídeos daqueles pontos
  await ir("/mapa/");
  conferir(await rodar(`const b=document.querySelector(".minha button:not(:disabled)"),n=+b.textContent;b.click();return n>0&&document.querySelectorAll("#tiras button").length===n&&!document.getElementById("rever").hidden`), "tocar numa zona do mapa abre os vídeos dela");
  await rodar(`const s=document.getElementById("contra");s.value=s.options[1].value;s.dispatchEvent(new Event("change",{bubbles:true}))`);
  conferir(await ate(`location.search.includes("contra=")&&dados.todos===19`), "filtrar o mapa por adversário");
  await ir("/momentos/");
  conferir(await rodar(`const b=document.querySelector("#colunas button:not(:disabled)"),[,g,p]=b.dataset.dica.match(/ganhei (\\d+), perdi (\\d+)/);b.click();return document.querySelectorAll("#tiras button").length===+g+ +p`), "tocar numa coluna dos momentos abre os vídeos dela");
  conferir(await rodar(`return [...document.querySelectorAll(".quando-ganho [data-grupo]:not(:disabled)")].every(b=>{b.click();return document.querySelectorAll("#tiras button").length===+b.querySelector("em").textContent.match(/de (\\d+)/)[1]})`), "cada linha dos momentos abre a quantidade que diz");

  await ir(`${partida}relatorio/`);
  conferir(await rodar(`const l=[...document.querySelectorAll("#listas button")];return l.length>1&&l.every(b=>{b.click();return document.querySelectorAll("#tiras button").length===parseInt(b.querySelector("em").textContent)})`), "cada lista do relatório abre a quantidade que diz");
  await ir("/partidas/3/relatorio/");
  conferir(await rodar(`const t=[...document.querySelectorAll(".historias p")].map(p=>p.textContent.trim());return t.length===4&&t[0].startsWith("Você virou")&&t[1].startsWith("Rui virou")`), "o relatório conta como foi cada set");
  await ir("/adversarios/3/#plano");
  conferir(await rodar(`const l=[...document.querySelectorAll("#plano .situacoes a")];return l.length>1&&l.every(a=>a.offsetParent)`), "o como jogar mostra o que se destaca");
  await ir("/mapa/?lado=ganhei&zona=longa-esquerda");
  conferir(await rodar(`return document.querySelector("[name=lado]:checked").value==="ganhei"&&!document.getElementById("rever").hidden`), "o mapa abre do lado que o relatório pediu");

  // 3. conferir pelo teclado
  await ir(conferencia);
  const aqui = () => rodar(`const p=pontos.find(q=>q.id===atual);return {id:p.id,conferido:p.conferido,ganhei:p.ganhei,como:p.como,vale:p.vale,palpite:p.palpite,faltam:pontos.filter(falta).length}`), ponto = id => rodar(`const p=pontos.find(q=>q.id===${id});return {ganhei:p.ganhei,como:p.como}`);
  const um = await aqui();
  await apertar("Enter");
  conferir(await ate(`atual!==${um.id}`), "Enter confirma o palpite e passa ao próximo");
  let p = await ponto(um.id);
  conferir(p.ganhei === um.palpite && p.como === "fora", "o palpite confirmado ficou guardado", JSON.stringify(p));
  const dois = await aqui();
  await apertar(dois.palpite ? "2" : "1"); await apertar("w");                 // o contrário do palpite, e a segunda tecla sem esperar a primeira guardar
  conferir(await ate(`pontos.find(q=>q.id===${dois.id}).como==="winner"`), "duas teclas seguidas valem as duas");
  p = await ponto(dois.id);
  conferir(p.ganhei === !dois.palpite && um.faltam - 2 === (await aqui()).faltam, "a resposta contrária ao palpite ficou guardada", JSON.stringify(p));
  await ate(`atual!==${dois.id}`);
  const tres = await aqui();
  await apertar("x");
  conferir(await ate(`!pontos.find(q=>q.id===${tres.id}).vale`), "X tira o que não foi ponto");
  await ate(`atual!==${tres.id}`);
  await rodar(`document.getElementById("lento").focus()`);
  const quatro = await aqui();
  await apertar("Enter", 300);
  conferir((await aqui()).conferido === quatro.conferido, "Enter num botão continua sendo do botão");

  // quem sacou, e uma correção que só mexe no próprio ponto
  await rodar(`mostrar(${um.id});document.querySelector("[data-sacou=ele]").click()`);
  conferir(await ate(`pontos.find(q=>q.id===${um.id}).saque_dito==="ele"`) && await rodar(`return document.querySelector("[data-sacou=ele]").ariaPressed==="true"&&document.getElementById("ajuda-saque").textContent==="Dito por você."`), "dizer quem sacou");
  await rodar(`document.querySelector("[data-sacou='']").click()`);
  conferir(await ate(`pontos.find(q=>q.id===${um.id}).saque_dito===""`), "voltar a usar a detecção");
  await rodar(`window.antes=JSON.stringify(pontos.filter(q=>q.id!==${um.id}));document.querySelector("[data-como=rede]").click()`);
  conferir(await ate(`pontos.find(q=>q.id===${um.id}).como==="rede"`) && await rodar(`return antes===JSON.stringify(pontos.filter(q=>q.id!==${um.id}))&&/rede/.test(document.querySelector('#fita [data-id="${um.id}"]').ariaLabel)&&atual===${um.id}`), "mudar como terminou só mexe naquele ponto");
  // trocar o vencedor tira a marca do outro lado da mesa, e destrocar a devolve
  await rodar(`await salvar({ganhei:1,u:.2,v:.1})`);
  await rodar(`await salvar({ganhei:0})`);
  conferir(await rodar(`const p=pontos.find(q=>q.id===atual);return p.lugar_do_outro&&!p.lugar_meu&&document.getElementById("ajuda-lugar").textContent.startsWith("A sua marca era do outro lado")`), "a marca não passa para a outra pessoa");
  await rodar(`await salvar({ganhei:1})`);
  conferir(await rodar(`const p=pontos.find(q=>q.id===atual);return p.lugar_meu&&p.caiu.u===.2`), "se o ponto volta a ser de quem era, a marca volta");

  // acertar os sets do vídeo sem analisar de novo
  await ir(video);
  await rodar(`const d=document.querySelector(".acertar-sets");d.open=true;d.querySelector("[name=ate_set]").value="2";d.scrollIntoView()`);
  conferir(await rodar(`return document.documentElement.scrollWidth<=innerWidth+1`), "o acerto dos sets cabe no celular pequeno");
  if (fotos) writeFileSync(join(fotos, "acertar-sets.png"), Buffer.from((await mandar("Page.captureScreenshot", {format: "png"})).data, "base64"));
  await rodar(`document.querySelector(".acertar-sets button").click()`);
  await espera(800);
  conferir(await ate(`document.readyState==="complete"&&document.querySelector(".cabeca .chamada")?.textContent.includes("Sets 1 a 2")`), "os sets do vídeo mudam na hora");

  // 4. o envio: outro arquivo com o mesmo nome e tamanho não continua o que estava parado; o mesmo continua
  const arquivo = join(perfil, "jogo.mp4"), A = Buffer.alloc(3000, "A"), B = Buffer.alloc(3000, "B");
  const escolher = async conteudo => {
    await ir(partida);
    writeFileSync(arquivo, conteudo);
    const {root} = await mandar("DOM.getDocument"), {nodeId} = await mandar("DOM.querySelector", {nodeId: root.nodeId, selector: "#arquivo"});
    await mandar("DOM.setFileInputFiles", {files: [arquivo], nodeId});
  };
  await ir(partida);
  const parado = await rodar(`const d=new FormData();d.set("nome","jogo.mp4");d.set("tamanho",3000);const v=await(await fetch(caixa.dataset.criar,{method:"POST",headers:cabecalhos,body:d})).json();
    await mandar("/videos/"+v.id+"/parte/?de=0",v.chave,new Blob(["A".repeat(1000)]),()=>{});return v.id`);
  const chegou = async () => await ate(`location.pathname.startsWith("/videos/")`) && await rodar(`return location.pathname.split("/")[2]`);
  await escolher(B);
  const outro = await chegou();
  conferir(outro && outro !== parado, "outro arquivo com o mesmo nome e tamanho começa outro envio", `${outro} ${parado}`);
  await escolher(A);
  conferir(await chegou() === parado, "o mesmo arquivo continua o envio parado");

  // com a sessão vencida
  await ir(partida);
  await mandar("Network.deleteCookies", {name: "sessionid", url: site});
  const {root} = await mandar("DOM.getDocument"), {nodeId} = await mandar("DOM.querySelector", {nodeId: root.nodeId, selector: "#arquivo"});
  await mandar("DOM.setFileInputFiles", {files: [arquivo], nodeId});
  conferir(await ate(`document.getElementById("detalhe").textContent.startsWith("Você saiu da sua conta")`) && await rodar(`return location.pathname`) === partida, "envio com a sessão vencida explica o que houve");
} catch (e) {
  conferir(false, "o teste parou no meio", e.stack);
} finally {
  janela.kill();
  await espera(300);
  try { rmSync(perfil, {recursive: true, force: true}); } catch { /* o Windows às vezes ainda segura a pasta */ }
}
process.exit(falhas ? 1 : 0);
