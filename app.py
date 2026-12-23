"""Página no navegador: envie o vídeo e receba o vídeo pronto.

    python app.py            abre no próprio computador
    python app.py --rede     libera também para o celular no mesmo Wi-Fi
    python app.py --servidor  para publicar num site: cada pessoa vê só os próprios vídeos

A bola, a única etapa que pede placa de vídeo, é seguida pelo navegador de quem está usando (bola.js).
Se ele não conseguir, o processador daqui faz."""
import sem_wmi  # noqa: F401  (primeiro de todos)
import argparse, json, os, queue, re, secrets, shutil, signal, socket, subprocess, sys, threading, time, uuid, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
import navegador

AQUI = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(AQUI, "saida")
EXTENSOES = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm", ".3gp", ".wmv", ".mpg", ".mpeg", ".ts"}
LIMITE = 8 << 30                      # 8 GB (partida inteira)
CODIGO = ""                           # exigido quando --rede
SERVIDOR = False                      # --servidor: site aberto, sem lista geral de vídeos
HORAS = 24                            # com --servidor, os vídeos são apagados depois disso
FILA_MAXIMA = 30
navegador_ok, navegador_pronto = False, threading.Event()
FORMATOS = ("vertical", "horizontal", "transmissao", "quadrado")
FIXOS = {**{"/" + a: (a, "text/javascript; charset=utf-8") for a in ("bola.js", "placa.js")},
         "/fontes/BarlowCondensed-SemiBold.ttf": ("fontes/BarlowCondensed-SemiBold.ttf", "font/ttf"),
         "/fontes/BarlowCondensed-Medium.ttf": ("fontes/BarlowCondensed-Medium.ttf", "font/ttf"),
         **{f"/ort/{a}": (f"ort/{a}.gz", "application/wasm" if a.endswith("wasm") else "text/javascript")
            for a in navegador.ORT_ARQUIVOS}}
trabalhos, fila = {}, queue.Queue()
trava, trava_clipe = threading.Lock(), threading.Lock()


def opcoes(q):
    """Campos da página -> argumentos do rastrear.py (só o que passa na conferência)."""
    args = []
    for campo in ("nome1", "nome2"):
        if q.get(campo, "").strip():
            args.append(f"--{campo}={q[campo].strip()[:40]}")
    for campo in ("pontos", "sets"):
        if re.fullmatch(r"\d{1,2}-\d{1,2}", q.get(campo, "")):
            args.append(f"--{campo}={q[campo]}")
    for campo in ("saca", "vencedor"):
        if q.get(campo) in ("1", "2"):
            args.append(f"--{campo}={q[campo]}")
    if q.get("formato") in FORMATOS:
        args.append(f"--formato={q['formato']}")
    return args


def campos_de(args):
    """O caminho de volta: argumentos -> campos, para a página mostrar o que foi informado."""
    return dict(a[2:].split("=", 1) for a in args if "=" in a)


def guardar(t):
    """O histórico sobrevive a fechar o programa."""
    dados = {k: t.get(k) for k in ("nome", "quando", "args", "video", "estado", "vencedores", "fora", "trechos", "mesa", "bola_aqui")}
    dados["video"] = os.path.basename(t["video"])
    with open(os.path.join(t["pasta"], "job.json"), "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False)


def recuperar():
    if not os.path.isdir(SAIDA):
        return
    for ident in os.listdir(SAIDA):
        pasta = os.path.join(SAIDA, ident)
        try:
            with open(os.path.join(pasta, "job.json"), encoding="utf-8") as f:
                t = json.load(f)
        except (OSError, ValueError):
            continue
        t.update(pasta=pasta, video=os.path.join(pasta, t["video"]), log=[])
        trabalhos[ident] = t
        if t["estado"] in ("fila", "rodando"):     # foi interrompido: continua de onde parou
            t["estado"] = "fila"
            fila.put(ident)


def resumo_de(t):
    try:
        with open(os.path.join(t["pasta"], "resumo.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def clipe(t, n):
    """Corta um ponto do vídeo pronto. Refaz se o vídeo mudou desde o último corte."""
    r = resumo_de(t)
    ralis = r["ralis"] if r else []
    if not 1 <= n <= len(ralis) or not ralis[n - 1].get("no_video"):
        return None
    inicio = ralis[n - 1]["inicio"]
    origem, final = (os.path.join(t["pasta"], nome) for nome in ("vertical.mp4", f"ponto_{n}.mp4"))
    with trava_clipe:
        if os.path.isfile(final) and os.path.getmtime(final) >= os.path.getmtime(origem):
            return final
        from rastrear import ffmpeg
        exe, parte = ffmpeg(), final + ".parte.mp4"
        if not exe:
            return None
        ok = subprocess.run([exe, "-v", "error", "-y", "-ss", str(inicio), "-i", origem, "-t", str(ralis[n - 1]["no_video"]),
                             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac",
                             "-movflags", "+faststart", parte]).returncode == 0
        if ok:
            os.replace(parte, final)
        elif os.path.exists(parte):
            os.remove(parte)
        return final if ok else None


def tem(t, nome):
    return os.path.isfile(os.path.join(t["pasta"], nome))


def pede_bola(t):
    """O navegador já pode (e deve) seguir a bola deste vídeo?"""
    return navegador_ok and not t.get("bola_aqui") and tem(t, "bola.h264") and not tem(t, "bola.json")


def conferir_bola(info, dados, de=0, ate=None):
    """Confere o que o navegador achou nos quadros de..ate: {quadro: [x, y]} e, em volta, {quadro: [[x, y, pico, tamanho]]}.
    Devolve (posicoes, candidatas) só com números; ValueError ou TypeError se alguma coisa não fizer sentido."""
    ate, posicoes, candidatas = info["quadros"] if ate is None else ate, {}, {}

    def ponto(x, y):
        x, y = float(x), float(y)
        if not (0 <= x <= info["largura"] and 0 <= y <= info["altura"]):
            raise ValueError("fora da imagem")
        return x, y

    def quadro(n):
        if not (n.isascii() and n.isdigit() and len(n) < 8 and de <= int(n) < ate):
            raise ValueError("quadro inválido")
        return int(n)

    for n, (x, y) in dados.get("posicoes", {}).items():
        posicoes[quadro(n)] = list(ponto(x, y))
    for n, lista in dados.get("candidatas", {}).items():
        if len(lista) > 8:
            raise ValueError("candidatas demais")
        limpas = []
        for x, y, pico, tamanho in lista:
            pico, tamanho = float(pico), int(tamanho)
            if not (0 <= pico <= 1.01 and 0 < tamanho <= 512 * 288):
                raise ValueError("candidata inválida")
            limpas.append([*ponto(x, y), pico, tamanho])
        candidatas[quadro(n)] = limpas
    return posicoes, candidatas


def receber_bola(t, corpo):
    """Confere as posições mandadas pelo navegador e grava o bola.json. Devolve False se não prestarem."""
    try:
        with open(os.path.join(t["pasta"], "bola_info.json")) as f:
            info = json.load(f)
        dados = json.loads(corpo)
        posicoes, candidatas = conferir_bola(info, dados if "posicoes" in dados else {"posicoes": dados})
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        return False
    parte = os.path.join(t["pasta"], f"bola.{uuid.uuid4().hex}.part")
    with open(parte, "w") as f:
        json.dump({"fps": info["fps"], "posicoes": posicoes, "candidatas": candidatas, "quiques": []}, f)
    os.replace(parte, os.path.join(t["pasta"], "bola.json"))
    return True


def retomar(ident, t):
    """A bola chegou (ou ficou com o servidor): se o vídeo estava só esperando por ela, volta para a fila."""
    with trava:
        if t["estado"] == "bola":
            t["estado"] = "fila"
            fila.put(ident)
        guardar(t)


def limpar():
    """No site aberto, apaga os vídeos velhos de hora em hora."""
    while True:
        for ident, t in list(trabalhos.items()):
            with trava:
                velho = time.time() - (t.get("quando") or 0) > HORAS * 3600 and t["estado"] not in ("fila", "rodando")
                if velho:
                    trabalhos.pop(ident, None)
            if velho:
                shutil.rmtree(t["pasta"], ignore_errors=True)
        time.sleep(3600)


def preparar_navegador():
    global navegador_ok
    navegador_ok = navegador.preparar()
    navegador_pronto.set()


def parar(p):
    """Encerra o processamento e os programas que ele abriu."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    else:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def processar():
    """Um vídeo de cada vez."""
    while True:
        ident = fila.get()
        t = trabalhos.get(ident)
        navegador_pronto.wait()                     # só demora na primeira vez, enquanto baixa o modelo
        with trava:
            if not t or t["estado"] != "fila":      # cancelado ou apagado enquanto esperava
                continue
            t.update(estado="rodando", etapa="Começando", progresso="", log=[])
        extra = [f"--mesa={t.pop('mesa')}"] if t.get("mesa") else []
        for campo in ("vencedores", "fora", "trechos"):
            if t.get(campo):
                extra.append(f"--{campo}={t[campo]}")
        if navegador_ok and not t.get("bola_aqui"):
            extra.append("--bola-fora")
        cmd = [sys.executable, os.path.join(AQUI, "rastrear.py"), t["video"], f"--pasta={t['pasta']}", *t["args"], *extra]
        ambiente = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=ambiente,
                             encoding="utf-8", errors="replace", start_new_session=True)
        with trava:
            t["processo"] = p
            if t.get("cancelar"):                   # cancelado enquanto o programa abria
                parar(p)
        for linha in p.stdout:
            linha = linha.rstrip()
            if linha.startswith("=== "):
                t.update(etapa=linha[4:], progresso="")
            elif linha.startswith("progresso "):
                t["progresso"] = linha[10:]
            elif linha:
                t["log"] = (t["log"] + [linha])[-30:]
        codigo = p.wait()
        with trava:
            t.pop("processo", None)
            if t.pop("cancelar", False):
                t["estado"] = "cancelado"
            else:
                t["estado"] = {0: "pronto", 3: "mesa", 4: "bola"}.get(codigo, "erro")
                if codigo == 4 and (t.get("bola_aqui") or tem(t, "bola.json")):     # chegou bem na hora de sair
                    t["estado"] = "fila"
                    fila.put(ident)
        guardar(t)


class Pagina(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def responder(self, status, corpo=b"", tipo="application/json", extra=()):
        if not isinstance(corpo, bytes):
            corpo = json.dumps(corpo).encode()
        self.send_response(status)
        for chave, valor in (("Content-Type", tipo), ("Content-Length", str(len(corpo))),
                             ("X-Content-Type-Options", "nosniff"), *extra):
            self.send_header(chave, valor)
        self.end_headers()
        self.wfile.write(corpo)

    def permitido(self, q):
        if SERVIDOR:
            return True
        if CODIGO:
            return secrets.compare_digest(q.get("c", ""), CODIGO)
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return host in ("localhost", "127.0.0.1")       # outro site não fala com o programa

    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path in FIXOS:                              # programa e letras: iguais para todos, sem segredo
            nome, tipo = FIXOS[url.path]
            if not os.path.isfile(os.path.join(AQUI, nome)):
                return self.responder(404, {"erro": "não encontrado"})
            with open(os.path.join(AQUI, nome), "rb") as f:
                guarda = "no-cache" if nome.endswith(".js") else "public, max-age=2592000"
                return self.responder(200, f.read(), tipo, [("Cache-Control", guarda)]
                                      + ([("Content-Encoding", "gzip")] if nome.endswith(".gz") else []))
        if not self.permitido(q):
            return self.responder(403, {"erro": "Acesso negado. Abra pelo endereço mostrado no programa."})
        if url.path == "/":
            with open(os.path.join(AQUI, "pagina.html"), "rb") as f:
                return self.responder(200, f.read(), "text/html; charset=utf-8")
        if navegador_ok and url.path in ("/modelo", "/pesos", "/prova"):
            with open({"/modelo": navegador.MODELO, "/pesos": navegador.PESOS, "/prova": navegador.PROVA}[url.path], "rb") as f:
                return self.responder(200, f.read(), "application/octet-stream", [("Cache-Control", "private, max-age=2592000")])
        if url.path == "/historico":
            meus = set(q.get("ids", "").split(","))      # no site aberto, só o que esta pessoa enviou
            feitos = sorted(((i, t) for i, t in list(trabalhos.items()) if not SERVIDOR or i in meus), key=lambda x: x[1].get("quando") or 0, reverse=True)
            return self.responder(200, [{"id": i, "nome": t.get("nome"), "quando": t.get("quando"),
                                         "estado": t["estado"]} for i, t in feitos[:20]],
                                  extra=[("X-Rali-Horas", str(HORAS if SERVIDOR else 0))])
        t = trabalhos.get(q.get("id", ""))
        if not t:
            return self.responder(404, {"erro": "não encontrado"})
        if url.path == "/estado":
            dados = {k: t.get(k) for k in ("estado", "etapa", "progresso", "log")}
            dados["pede_bola"] = pede_bola(t)
            if t["estado"] == "fila":
                dados["na_frente"] = sum(o["estado"] == "rodando" or (o["estado"] == "fila" and (o.get("quando") or 0) < (t.get("quando") or 0))
                                         for o in list(trabalhos.values()) if o is not t)
            if t["estado"] == "pronto":
                dados["resumo"] = resumo_de(t)
                dados["campos"] = campos_de(t["args"])
            return self.responder(200, dados)
        arquivo = {"/quadro": ("quadro.jpg", "image/jpeg"), "/video": ("vertical.mp4", "video/mp4"),
                   "/fonte": ("fonte.mp4", "video/mp4"),
                   "/bola_info": ("bola_info.json", "application/json"),
                   "/bola_fundo": ("fundo.raw", "application/octet-stream"),
                   "/bola_video": ("bola.h264", "application/octet-stream"),
                   "/planilha": ("estatisticas.csv", "text/csv; charset=utf-8")}.get(url.path)
        if url.path == "/ponto" and re.fullmatch(r"\d{1,4}", q.get("n", "")):
            arquivo = (f"rali_{int(q['n'])}.jpg", "image/jpeg")
        if url.path == "/clipe" and t["estado"] == "pronto" and re.fullmatch(r"\d{1,4}", q.get("n", "")):
            feito = clipe(t, int(q["n"]))
            arquivo = feito and (os.path.basename(feito), "video/mp4")
        caminho = arquivo and os.path.join(t["pasta"], arquivo[0])
        if not caminho or not os.path.isfile(caminho):
            return self.responder(404, {"erro": "não encontrado"})
        nome = {"/clipe": f"ponto-{q.get('n')}.mp4", "/planilha": "estatisticas.csv"}.get(url.path, "rali.mp4")
        self.enviar_arquivo(caminho, arquivo[1], nome if "baixar" in q else None)

    def enviar_arquivo(self, caminho, tipo, baixar):
        """Com suporte a pedaços (Range), que o iPhone exige para tocar vídeo."""
        total = os.path.getsize(caminho)
        ini, fim, status = 0, total - 1, 200
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        if m and (m[1] or m[2]):
            if m[1]:
                ini, fim = int(m[1]), min(int(m[2] or total - 1), total - 1)
            else:
                ini = max(total - int(m[2]), 0)
            if ini > fim:
                return self.responder(416, extra=[("Content-Range", f"bytes */{total}")])
            status = 206
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(fim - ini + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        if status == 206:
            self.send_header("Content-Range", f"bytes {ini}-{fim}/{total}")
        if baixar:
            self.send_header("Content-Disposition", f'attachment; filename="{baixar}"')
        self.end_headers()
        with open(caminho, "rb") as f:
            f.seek(ini)
            resta = fim - ini + 1
            while resta > 0 and (bloco := f.read(min(resta, 1 << 20))):
                try:
                    self.wfile.write(bloco)
                except (BrokenPipeError, ConnectionResetError):
                    return
                resta -= len(bloco)

    def do_POST(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query, keep_blank_values=True).items()}
        # o cabeçalho próprio impede que outra página envie pedidos por conta própria
        if not self.permitido(q) or self.headers.get("X-Rali") != "1":
            return self.responder(403, {"erro": "Acesso negado."})
        try:
            tamanho = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self.responder(400, {"erro": "Pedido inválido."})
        if url.path == "/enviar":
            ext = os.path.splitext(q.get("nome", ""))[1].lower()
            if ext not in EXTENSOES:
                return self.responder(400, {"erro": "Envie um arquivo de vídeo."})
            if not 0 < tamanho <= LIMITE:
                return self.responder(413, {"erro": f"Vídeo vazio ou maior que {LIMITE >> 20} MB."})
            if SERVIDOR and sum(t["estado"] in ("fila", "rodando") for t in list(trabalhos.values())) >= FILA_MAXIMA:
                return self.responder(503, {"erro": "Há muita gente na fila agora. Tente de novo em alguns minutos."})
            ident = uuid.uuid4().hex                       # é a chave de acesso ao vídeo: não dá para adivinhar
            pasta = os.path.join(SAIDA, ident)
            os.makedirs(pasta)
            video = os.path.join(pasta, "original" + ext)
            try:
                with open(video, "wb") as f:
                    while tamanho > 0 and (bloco := self.rfile.read(min(tamanho, 1 << 20))):
                        f.write(bloco)
                        tamanho -= len(bloco)
            except OSError:                             # conexão caiu ou disco cheio
                pass
            if tamanho:
                shutil.rmtree(pasta, ignore_errors=True)     # não deixa vídeo pela metade ocupando disco
                self.close_connection = True
                try:
                    return self.responder(400, {"erro": "O envio foi interrompido ou o disco está cheio."})
                except OSError:
                    return
            trabalhos[ident] = {"pasta": pasta, "video": video, "args": opcoes(q), "estado": "fila", "log": [],
                                "nome": os.path.basename(q["nome"])[:80], "quando": int(time.time())}
            guardar(trabalhos[ident])
            fila.put(ident)
            return self.responder(200, {"id": ident})
        t = trabalhos.get(q.get("id", ""))
        if url.path == "/bola" and t and pede_bola(t):
            if not 0 < tamanho <= 64 << 20 or not receber_bola(t, self.rfile.read(tamanho)):
                return self.responder(400, {"erro": "Posições inválidas."})
            retomar(q["id"], t)
            return self.responder(200, {"id": q["id"]})
        if url.path == "/bola_aqui" and t and not tem(t, "bola.json"):     # o navegador não conseguiu
            t["bola_aqui"] = True
            retomar(q["id"], t)
            return self.responder(200, {"id": q["id"]})
        if url.path == "/mesa" and t and t["estado"] in ("mesa", "pronto", "erro"):
            cantos = q.get("cantos", "")
            if not re.fullmatch(r"(\d{1,5},\d{1,5} ){3}\d{1,5},\d{1,5}", cantos):
                return self.responder(400, {"erro": "Marque os 4 cantos."})
            t.update(mesa=cantos, estado="fila")
            guardar(t)
            fila.put(q["id"])
            return self.responder(200, {"id": q["id"]})
        if url.path == "/cancelar" and t and t["estado"] in ("fila", "rodando", "bola"):
            with trava:
                if t["estado"] in ("fila", "bola"):
                    t["estado"] = "cancelado"
                    guardar(t)
                elif t["estado"] == "rodando":
                    t["cancelar"] = True
                    if t.get("processo"):
                        parar(t["processo"])
            return self.responder(200, {"id": q["id"]})
        if url.path == "/apagar" and t and t["estado"] not in ("fila", "rodando"):
            shutil.rmtree(t["pasta"], ignore_errors=True)      # a pasta deste vídeo, em saida/
            trabalhos.pop(q["id"], None)
            return self.responder(200, {})
        if url.path == "/refazer" and t and t["estado"] in ("pronto", "erro", "cancelado"):
            vencedores, fora = q.get("vencedores", ""), q.get("fora", "")
            if not all(re.fullmatch(r"(\d{1,4}(,\d{1,4})*)?", v) for v in (vencedores, fora)):
                return self.responder(400, {"erro": "Escolhas inválidas."})
            trechos = q.get("trechos")
            if trechos is not None:
                if not re.fullmatch(r"(\d{1,6}(\.\d{1,3})?-\d{1,6}(\.\d{1,3})?(,|$)){0,500}", trechos):
                    return self.responder(400, {"erro": "Pontos inválidos."})
                t["trechos"] = trechos
            if "vencedores" in q or "fora" in q or trechos is not None:
                t.update(vencedores=vencedores, fora=fora)
            if "nome1" in q:                            # nomes e placar corrigidos depois de pronto
                t["args"] = opcoes({**q, "vencedor": campos_de(t["args"]).get("vencedor", "")})
            t["estado"] = "fila"
            guardar(t)
            fila.put(q["id"])
            return self.responder(200, {"id": q["id"]})
        self.responder(404, {"erro": "não encontrado"})


def meu_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))      # não envia nada; só descobre a placa usada
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main():
    global CODIGO, SERVIDOR, LIMITE, HORAS
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rede", action="store_true")
    ap.add_argument("--porta", type=int, default=8000)
    ap.add_argument("--sem-abrir", action="store_true")
    ap.add_argument("--servidor", action="store_true", help="site aberto: use atrás de um endereço https")
    ap.add_argument("--limite-mb", type=int, help="maior vídeo aceito (padrão: 8192; com --servidor, 500)")
    ap.add_argument("--horas", type=int, default=24, help="com --servidor, apaga os vídeos depois disso")
    a = ap.parse_args()
    SERVIDOR, HORAS = a.servidor, a.horas
    LIMITE = (a.limite_mb or (500 if SERVIDOR else 8192)) << 20
    CODIGO = secrets.token_urlsafe(6) if a.rede and not SERVIDOR else ""
    if os.name == "nt":                     # no Windows, sem isto dois programas abertos dividem a mesma porta
        ThreadingHTTPServer.allow_reuse_address = False
    try:
        servidor = ThreadingHTTPServer(("0.0.0.0" if a.rede or SERVIDOR else "127.0.0.1", a.porta), Pagina)
    except OSError:
        sys.exit(f"A porta {a.porta} já está em uso. O programa já está aberto? Senão, tente --porta {a.porta + 1}.")
    recuperar()
    for tarefa in (preparar_navegador, processar) + ((limpar,) if SERVIDOR else ()):
        threading.Thread(target=tarefa, daemon=True).start()
    local = f"http://127.0.0.1:{a.porta}/" + (f"?c={CODIGO}" if CODIGO else "")
    print(f"Abra no navegador: {local}")
    if CODIGO:
        print(f"No celular (mesmo Wi-Fi): http://{meu_ip()}:{a.porta}/?c={CODIGO}")
        print("Quem tiver esse endereço consegue enviar vídeos; use só em rede de confiança.")
    print("Para encerrar: Ctrl+C")
    if not a.sem_abrir and not SERVIDOR:
        webbrowser.open(local)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
