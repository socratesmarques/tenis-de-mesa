"""Ponta a ponta no sistema novo. Abre uma cópia com dados temporários (não toca nos seus), cria duas contas,
envia um vídeo artificial em pedaços, faz o papel do navegador e confere o resultado. Uso: python teste_sistema.py"""
import hashlib, http.cookiejar, json, os, re, shutil, socket, struct, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request
from app import parar
from apoio_teste import FFMPEG, VERDADE, video, video_da_partida

AQUI, DADOS = os.path.dirname(os.path.abspath(__file__)), tempfile.mkdtemp(prefix="rali-teste-")
SENHA = "bola-na-linha-31"
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    PORTA = s.getsockname()[1]
BASE = f"http://127.0.0.1:{PORTA}"


class Pessoa:
    """Um navegador de mentira, com os próprios cookies."""
    def __init__(self):
        self.pote = http.cookiejar.CookieJar()
        self.abrir = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.pote)).open

    def pedir(self, rota, dados=None, tipo=None, **cabecalhos):
        """Devolve (código, corpo, endereço final)."""
        if isinstance(dados, dict):
            dados = urllib.parse.urlencode(dados).encode()
        r = urllib.request.Request(BASE + rota if rota.startswith("/") else rota, data=dados, headers=cabecalhos)
        r.add_header("X-CSRFToken", next((c.value for c in self.pote if c.name == "csrftoken"), ""))
        if tipo:
            r.add_header("Content-Type", tipo)
        try:
            with self.abrir(r, timeout=60) as resposta:
                return resposta.status, resposta.read(), resposta.url
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.url

    def json(self, *a, **k):
        return json.loads(self.pedir(*a, **k)[1])

    def criar_conta(self, nome, email):
        self.pedir("/conta/signup/")
        return self.pedir("/conta/signup/", {"nome": nome, "email": email, "password1": SENHA, "mao": "D", "maior": "on", "aceite": "on"})


def conferir(ok, texto, detalhe=""):
    print(("OK    " if ok else "FALHA ") + texto, flush=True)
    if not ok:
        raise SystemExit(str(detalhe)[:3000])


def esperar(pessoa, video, situacoes, limite=900):
    fim = time.time() + limite
    while time.time() < fim:
        e = pessoa.json(f"/videos/{video}/estado/")
        if e["situacao"] in situacoes or (e["pede_bola"] and "pede_bola" in situacoes):
            return e
        if e["situacao"] in ("erro", "cancelado"):
            conferir(False, "análise", e)
        time.sleep(1)
    raise SystemExit("Demorou demais.")


def testar_pontos(ana, beto, partida):
    """Uma partida simulada, em que se sabe quem sacou e quem perdeu cada ponto: dos pontos separados até o mapa."""
    caminho, c, manchas, verdade = video_da_partida(DADOS)
    with open(caminho, "rb") as f:
        dados = f.read()
    envio = ana.json(f"/partidas/{partida}/videos/", {"nome": "partida.mp4", "tamanho": len(dados)})
    v = envio["id"]
    ana.pedir(f"/videos/{v}/parte/?de=0", dados, "application/octet-stream", **{"X-Envio": envio["chave"]})
    esperar(ana, v, ("mesa",))
    codigo, corpo, _ = ana.pedir(f"/videos/{v}/mesa/", {"cantos": json.dumps([c[0], c[3], c[2], c[1]]), "ponta": 0, "do_set": 2, "ate_set": 2, "formato": "horizontal"})
    conferir(codigo == 200, "mesa da partida simulada", corpo)
    esperar(ana, v, ("pede_bola",))
    bola = {"posicoes": {n: max(l, key=lambda m: m[2])[:2] for n, l in manchas.items()}, "candidatas": manchas}
    codigo, corpo, _ = ana.pedir(f"/analise/bola?id={v}", json.dumps(bola).encode(), "text/plain", **{"X-Rali": "1"})
    conferir(codigo == 200, "a bola com todas as manchas chegou", corpo)
    esperar(ana, v, ("pronto",))
    conferir(f"{len(verdade)} pontos para conferir" in ana.pedir(f"/videos/{v}/")[1].decode(), f"separou os {len(verdade)} pontos")
    pagina = ana.pedir(f"/videos/{v}/conferir/")[1].decode()
    pontos = json.loads(re.search(r'<script id="pontos" type="application/json">(.*?)</script>', pagina, re.S)[1])
    conferir([(p["saquei"], p["palpite"]) for p in pontos] == [(r["saca"] == 0, r["perdeu"] == 1) for r in verdade], "quem sacou e quem ganhou cada ponto", (pontos, verdade))
    clipe, salvar = f"{pontos[0]['salvar']}clipe/", pontos[0]["salvar"]
    arquivo = os.path.join(DADOS, "clipe.mp4")
    with open(arquivo, "wb") as f:
        f.write(ana.pedir(clipe)[1])
    info = subprocess.run([FFMPEG, "-hide_banner", "-i", arquivo], capture_output=True, encoding="utf-8", errors="replace").stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info).groups()
    conferir("Audio:" in info and abs(int(m) * 60 + float(s) - (pontos[0]["fim"] - pontos[0]["comeco"] + 0.8)) < 0.3, "recorte do ponto, com som e do tamanho certo", info)
    conferir([beto.pedir(r)[0] for r in (clipe, f"/videos/{v}/conferir/", f"/mapa/?partida={partida}")] + [beto.pedir(salvar, {"ganhei": "1"})[0]] == [404] * 4, "outra pessoa não vê nem muda os pontos")
    ganhou = verdade[0]["perdeu"] == 1
    conferir(ana.json(salvar, {"ganhei": "1" if ganhou else "0", "como": "fora"})["pontos"][0]["conferido"], "um toque confirma")
    mapa = ana.json(f"/mapa/dados/?partida={partida}")
    conferir((mapa["ganhei"]["total"], mapa["perdi"]["total"]) == (sum(r["perdeu"] == 1 for r in verdade), sum(r["perdeu"] == 0 for r in verdade)), "o mapa conta os mesmos pontos", mapa)
    novo = ana.json(f"/videos/{v}/pontos/novo/", {"ini": 0, "fim": 1})
    conferir("ir" in novo and ana.pedir(novo["ir"])[0] == 200, "marcar um ponto que faltou", novo)


def testar():
    ana, beto = Pessoa(), Pessoa()
    codigo, corpo, url = ana.criar_conta("Ana", "ana@teste.com")
    conferir(url.endswith("/partidas/"), "primeira conta", url)
    conferir(b"com convite" in beto.criar_conta("Beto", "beto@teste.com")[1], "sem convite não entra")
    link = re.search(rf"{BASE}/convite/[\w-]+/", ana.pedir("/convites/", {"para": "Beto"})[1].decode())[0]
    beto.pedir(link)
    conferir(beto.criar_conta("Beto", "beto@teste.com")[2].endswith("/partidas/"), "com convite entra")

    url = ana.pedir("/partidas/nova/", {"adversario_nome": "Pedro", "data": "2026-02-01", "melhor_de": 3, "meus_1": 11, "dele_1": 6, "meus_2": 11, "dele_2": 9})[2]
    partida = re.search(r"/partidas/(\d+)/$", url)[1]
    caminho = video(DADOS)
    with open(caminho, "rb") as f:
        dados = f.read()
    novo = lambda **mais: ana.json(f"/partidas/{partida}/videos/", {"nome": "jogo ção.mp4", "tamanho": len(dados), **mais})
    envio = novo()
    v, meio, resumo = envio["id"], len(dados) // 2, lambda b: hashlib.sha256(b).hexdigest()
    ana.pedir(f"/videos/{v}/parte/?de=0", dados[:meio], "application/octet-stream", **{"X-Envio": envio["chave"]})
    perguntou = novo()
    conferir(perguntou.get("incompletos") == [{"id": v, "recebido": meio}] and "id" not in perguntou, "para continuar um envio é preciso provar que o arquivo é o mesmo", perguntou)
    de_novo = novo(provas=json.dumps([{"id": v, "ate": meio, "prova": resumo(resumo(dados[:meio]).encode())}]))          # cabe num bloco só
    conferir((de_novo.get("id"), de_novo.get("recebido")) == (v, meio), "envio retoma de onde parou", de_novo)
    ana.pedir(f"/videos/{v}/parte/?de={meio}", dados[meio:], "application/octet-stream", **{"X-Envio": de_novo["chave"]})
    esperar(ana, v, ("mesa",))
    conferir(ana.pedir(f"/videos/{v}/arquivo/mesa/")[1][:2] == b"\xff\xd8", "olhada rápida")
    codigo, corpo, _ = ana.pedir(f"/videos/{v}/mesa/", {"cantos": "[[300,520],[340,440],[940,440],[980,520]]", "ponta": 1, "do_set": 1, "ate_set": 1})
    conferir(codigo == 200, "mesa conferida", corpo)

    esperar(ana, v, ("pede_bola",))
    conferir([beto.pedir(r)[0] for r in (f"/videos/{v}/", f"/videos/{v}/estado/", f"/analise/bola_video?id={v}", f"/partidas/{partida}/")] == [404] * 4,
             "outra pessoa não vê nada disso")
    parte = lambda de, ate: json.dumps({"de": de, "feito": ate, "posicoes": {k: p for k, p in VERDADE.items() if de <= k < ate}}).encode()
    conferir(ana.pedir(f"/analise/bola_parcial?id={v}", parte(0, 60), "text/plain", **{"X-Rali": "1"})[0] == 200
             and ana.json(f"/analise/bola_parcial?id={v}")["feito"] == 60, "a bola fica guardada pela metade")
    codigo, corpo, _ = ana.pedir(f"/analise/bola?id={v}", json.dumps(VERDADE).encode(), "text/plain", **{"X-Rali": "1"})
    conferir(codigo == 200, "a bola chegou inteira", corpo)
    esperar(ana, v, ("pronto",))
    pagina = ana.pedir(f"/videos/{v}/")[1].decode()
    conferir("Bolas longas" in pagina and "Ana" in pagina, "resultado na tela", pagina)
    pasta = os.path.join(DADOS, "videos", v)
    conferir("Escolha o formato do vídeo" in pagina and not os.path.exists(os.path.join(pasta, "vertical.mp4")), "a análise acaba sem montar o vídeo e pergunta o formato", os.listdir(pasta))
    ana.pedir(f"/videos/{v}/acao/", {"qual": "formato", "formato": "horizontal"})
    esperar(ana, v, ("pronto",))
    conferir("Baixar o vídeo" in ana.pedir(f"/videos/{v}/")[1].decode(), "escolhido o formato, o vídeo aparece")
    final = os.path.join(DADOS, "final.mp4")
    with open(final, "wb") as f:
        f.write(ana.pedir(f"/videos/{v}/arquivo/pronto/")[1])
    info = subprocess.run([FFMPEG, "-hide_banner", "-i", final], capture_output=True, encoding="utf-8", errors="replace").stderr
    conferir("1920x1080" in info and "Audio:" in info, "vídeo pronto, com som", info)
    imagem = ana.pedir(f"/videos/{v}/arquivo/resumo/")[1]
    conferir(imagem[:4] == b"\x89PNG" and struct.unpack(">II", imagem[16:24]) == (1920, 1080), "imagem do resumo para mandar")
    conferir(beto.pedir(f"/videos/{v}/arquivo/resumo/")[0] == 404, "outra pessoa não vê a imagem")
    conferir(os.path.isfile(os.path.join(pasta, "original.mp4")) and not os.path.exists(os.path.join(pasta, "fundo.raw")), "guardou o original e limpou as sobras", os.listdir(pasta))
    ana.pedir(f"/videos/{v}/acao/", {"qual": "formato", "formato": "quadrado"})
    esperar(ana, v, ("pronto",))
    conferir(os.path.isfile(os.path.join(pasta, "vertical.mp4")), "trocou o formato depois de pronto")
    testar_pontos(ana, beto, partida)

    ana.pedir("/perfil/apagar/")
    ana.pedir("/conta/reauthenticate/?next=/perfil/apagar/", {"password": SENHA, "next": "/perfil/apagar/"})
    conferir("Conta apagada" in ana.pedir("/perfil/apagar/", {})[1].decode() and not os.path.exists(pasta), "apagar a conta leva os arquivos")
    conferir(beto.pedir("/partidas/")[2].endswith("/partidas/"), "a outra conta continua")


log = open(os.path.join(DADOS, "sistema.log"), "w", encoding="utf-8")
sistema = subprocess.Popen([sys.executable, os.path.join(AQUI, "manage.py"), "abrir", "--sem-abrir", f"--porta={PORTA}"], stdout=log, stderr=subprocess.STDOUT,
                           env=dict(os.environ, RALI_DADOS=DADOS, PYTHONUTF8="1", PYTHONUNBUFFERED="1"), start_new_session=os.name != "nt")
try:
    for _ in range(120):
        try:
            Pessoa().pedir("/")
            break
        except OSError:
            time.sleep(0.5)
    testar()
except BaseException:
    log.flush()
    with open(log.name, encoding="utf-8") as f:
        print(f.read()[-4000:])
    raise
finally:
    parar(sistema)
    sistema.wait()
    log.close()
    time.sleep(1)
    shutil.rmtree(DADOS, ignore_errors=True)
