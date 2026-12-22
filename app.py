"""Página no navegador: envie o vídeo e receba o vídeo pronto.

    python app.py            abre no próprio computador
    python app.py --rede     libera também para o celular no mesmo Wi-Fi"""
import argparse, json, os, queue, re, secrets, shutil, signal, socket, subprocess, sys, threading, time, uuid, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

AQUI = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(AQUI, "saida")
EXTENSOES = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm", ".3gp", ".wmv", ".mpg", ".mpeg", ".ts"}
LIMITE = 8 << 30                      # 8 GB (partida inteira)
CODIGO = ""                           # exigido quando --rede
trabalhos, fila = {}, queue.Queue()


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
    return args


def guardar(t):
    """O histórico sobrevive a fechar o programa."""
    dados = {k: t.get(k) for k in ("nome", "quando", "args", "video", "estado", "vencedores", "fora", "trechos", "mesa")}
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
        t = trabalhos.get(fila.get())
        if not t or t["estado"] != "fila":          # cancelado ou apagado enquanto esperava
            continue
        t.update(estado="rodando", etapa="Começando", progresso="", log=[])
        extra = [f"--mesa={t.pop('mesa')}"] if t.get("mesa") else []
        for campo in ("vencedores", "fora", "trechos"):
            if t.get(campo):
                extra.append(f"--{campo}={t[campo]}")
        cmd = [sys.executable, os.path.join(AQUI, "rastrear.py"), t["video"], f"--pasta={t['pasta']}", *t["args"], *extra]
        ambiente = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=ambiente,
                             encoding="utf-8", errors="replace", start_new_session=True)
        t["processo"] = p
        for linha in p.stdout:
            linha = linha.rstrip()
            if linha.startswith("=== "):
                t.update(etapa=linha[4:], progresso="")
            elif linha.startswith("progresso "):
                t["progresso"] = linha[10:]
            elif linha:
                t["log"] = (t["log"] + [linha])[-30:]
        codigo = p.wait()
        t.pop("processo", None)
        if t.pop("cancelar", False):
            t["estado"] = "cancelado"
        else:
            t["estado"] = "pronto" if codigo == 0 else "mesa" if codigo == 3 else "erro"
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
        if CODIGO:
            return secrets.compare_digest(q.get("c", ""), CODIGO)
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return host in ("localhost", "127.0.0.1")       # outro site não fala com o programa

    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if not self.permitido(q):
            return self.responder(403, {"erro": "Acesso negado. Abra pelo endereço mostrado no programa."})
        if url.path == "/":
            with open(os.path.join(AQUI, "pagina.html"), "rb") as f:
                return self.responder(200, f.read(), "text/html; charset=utf-8")
        if url.path == "/historico":
            feitos = sorted(trabalhos.items(), key=lambda x: x[1].get("quando") or 0, reverse=True)
            return self.responder(200, [{"id": i, "nome": t.get("nome"), "quando": t.get("quando"),
                                         "estado": t["estado"]} for i, t in feitos[:20]])
        t = trabalhos.get(q.get("id", ""))
        if not t:
            return self.responder(404, {"erro": "não encontrado"})
        if url.path == "/estado":
            dados = {k: t.get(k) for k in ("estado", "etapa", "progresso", "log")}
            if t["estado"] == "pronto":
                dados["resumo"] = resumo_de(t)
            return self.responder(200, dados)
        arquivo = {"/quadro": ("quadro.jpg", "image/jpeg"), "/video": ("vertical.mp4", "video/mp4"),
                   "/fonte": ("fonte.mp4", "video/mp4")}.get(url.path)
        if url.path == "/ponto" and re.fullmatch(r"\d{1,4}", q.get("n", "")):
            arquivo = (f"rali_{int(q['n'])}.jpg", "image/jpeg")
        caminho = arquivo and os.path.join(t["pasta"], arquivo[0])
        if not caminho or not os.path.isfile(caminho):
            return self.responder(404, {"erro": "não encontrado"})
        self.enviar_arquivo(caminho, arquivo[1], "baixar" in q)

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
            self.send_header("Content-Disposition", 'attachment; filename="rali.mp4"')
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
        tamanho = int(self.headers.get("Content-Length") or 0)
        if url.path == "/enviar":
            ext = os.path.splitext(q.get("nome", ""))[1].lower()
            if ext not in EXTENSOES:
                return self.responder(400, {"erro": "Envie um arquivo de vídeo."})
            if not 0 < tamanho <= LIMITE:
                return self.responder(413, {"erro": "Vídeo vazio ou maior que 8 GB."})
            ident = uuid.uuid4().hex[:12]
            pasta = os.path.join(SAIDA, ident)
            os.makedirs(pasta)
            video = os.path.join(pasta, "original" + ext)
            with open(video, "wb") as f:
                while tamanho > 0 and (bloco := self.rfile.read(min(tamanho, 1 << 20))):
                    f.write(bloco)
                    tamanho -= len(bloco)
            if tamanho:
                return self.responder(400, {"erro": "O envio foi interrompido."})
            trabalhos[ident] = {"pasta": pasta, "video": video, "args": opcoes(q), "estado": "fila", "log": [],
                                "nome": os.path.basename(q["nome"])[:80], "quando": int(time.time())}
            guardar(trabalhos[ident])
            fila.put(ident)
            return self.responder(200, {"id": ident})
        t = trabalhos.get(q.get("id", ""))
        if url.path == "/mesa" and t and t["estado"] in ("mesa", "pronto", "erro"):
            cantos = q.get("cantos", "")
            if not re.fullmatch(r"(\d{1,5},\d{1,5} ){3}\d{1,5},\d{1,5}", cantos):
                return self.responder(400, {"erro": "Marque os 4 cantos."})
            t.update(mesa=cantos, estado="fila")
            fila.put(q["id"])
            return self.responder(200, {"id": q["id"]})
        if url.path == "/cancelar" and t and t["estado"] in ("fila", "rodando"):
            if t.get("processo"):
                t["cancelar"] = True
                parar(t["processo"])
            else:
                t["estado"] = "cancelado"
                guardar(t)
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
    global CODIGO
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rede", action="store_true")
    ap.add_argument("--porta", type=int, default=8000)
    ap.add_argument("--sem-abrir", action="store_true")
    a = ap.parse_args()
    CODIGO = secrets.token_urlsafe(6) if a.rede else ""
    servidor = ThreadingHTTPServer(("0.0.0.0" if a.rede else "127.0.0.1", a.porta), Pagina)
    recuperar()
    threading.Thread(target=processar, daemon=True).start()
    local = f"http://127.0.0.1:{a.porta}/" + (f"?c={CODIGO}" if CODIGO else "")
    print(f"Abra no navegador: {local}")
    if a.rede:
        print(f"No celular (mesmo Wi-Fi): http://{meu_ip()}:{a.porta}/?c={CODIGO}")
        print("Quem tiver esse endereço consegue enviar vídeos; use só em rede de confiança.")
    print("Para encerrar: Ctrl+C")
    if not a.sem_abrir:
        webbrowser.open(local)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
