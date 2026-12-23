"""Confere, num navegador de verdade e com placa de vídeo, que o motor próprio (placa.js) segue a bola igual à biblioteca
(onnxruntime-web), e que qualquer defeito dele cai na biblioteca sem mudar o resultado.

    python teste_placa.py [video.mp4]        sem vídeo, usa um artificial

Precisa do Edge ou do Chrome e de uma placa que o navegador aceite. Sem isso, avisa e não testa."""
import json, os, shutil, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import navegador
from apoio_teste import video as video_artificial

AQUI = Path(__file__).resolve().parent
NAVEGADORES = [os.path.join(os.environ.get(p, ""), c) for p in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData")
               for c in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe")]
# cada modo é uma pasta de mentira no endereço, com o mesmo programa e um defeito diferente
MODOS = {"biblioteca": "sem os pesos do motor próprio", "placa": "o motor próprio", "cai": "a placa para no meio do vídeo",
         "errada": "a placa erra a conta"}
PAGINA = """<!DOCTYPE html><meta charset=utf-8><script type=module>
const fim = {};
for (const modo of %s) fim[modo] = await new Promise(r => {
  const obra = new Worker(`/${modo}/bola.js`, {type: "module"});
  obra.onmessage = e => { if (["pronto", "erro"].includes(e.data.tipo)) { obra.terminate(); r(e.data); } };
  obra.onerror = e => r({tipo: "erro", texto: e.message});
  obra.postMessage("teste");
});
fetch("/fim", {method: "POST", body: JSON.stringify(fim)});
</script>""" % json.dumps(list(MODOS))


class Site(BaseHTTPRequestHandler):
    pedidos, bolas, parciais, fim, acabou = [], {}, {}, {}, threading.Event()

    def log_message(self, *a):
        pass

    def mandar(self, corpo, tipo="application/octet-stream", codigo=200, gz=False):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        if gz:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        _, modo, *resto = urlparse(self.path).path.split("/")
        nome = "/".join(resto)
        self.pedidos.append((modo, nome))
        if modo == "":
            return self.mandar(PAGINA.encode(), "text/html")
        if nome in ("bola.js", "placa.js"):
            texto = (AQUI / nome).read_text(encoding="utf-8")
            if (modo, nome) == ("cai", "placa.js"):
                certo = "    async calcular() {\n"
                assert certo in texto
                texto = texto.replace(certo, certo + "      if ((self.contas = (self.contas || 0) + 1) === 40) placa.destroy();\n")
            return self.mandar(texto.encode(), "text/javascript")
        if nome.startswith("ort/"):
            return self.mandar((AQUI / (nome + ".gz")).read_bytes(), "application/wasm" if nome.endswith("wasm") else "text/javascript", gz=True)
        if nome == "bola_parcial":
            return self.mandar(json.dumps(self.parciais.get(modo, {"feito": 0, "posicoes": {}, "candidatas": {}})).encode())
        if nome == "pesos" and modo == "errada":                 # um filtro do meio trocado: a conta sai, mas sai errada
            pesos = bytearray(Path(navegador.PESOS).read_bytes())
            pesos[200000:200400] = bytes(400)
            return self.mandar(bytes(pesos))
        arquivo = {"modelo": navegador.MODELO, "prova": navegador.PROVA, "pesos": navegador.PESOS if modo != "biblioteca" else "",
                   "bola_info": "bola_info.json", "bola_fundo": "fundo.raw", "bola_video": "bola.h264"}.get(nome, "")
        if not os.path.isfile(arquivo):
            return self.mandar(b"", codigo=404)
        self.mandar(Path(arquivo).read_bytes())

    def do_POST(self):
        corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _, modo, *resto = urlparse(self.path).path.split("/")
        if modo == "fim":
            self.fim.update(corpo)
            self.acabou.set()
        elif resto == ["bola"]:
            self.bolas[modo] = corpo
        else:
            guardado = self.parciais.setdefault(modo, {"feito": 0, "posicoes": {}, "candidatas": {}})
            assert corpo["de"] == guardado["feito"]
            guardado["feito"] = corpo["feito"]
            for k in ("posicoes", "candidatas"):
                guardado[k].update(corpo[k])
        self.mandar(b"{}", "application/json")


def main():
    programa = next(filter(os.path.isfile, NAVEGADORES), None)
    if not programa:
        return print("Sem Edge nem Chrome: não testei.")
    if not navegador.preparar():
        return print("Sem o modelo da bola: não testei.")
    video = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else None
    pasta = tempfile.mkdtemp(prefix="placa-")
    os.chdir(pasta)
    try:
        subprocess.run([sys.executable, str(AQUI / "navegador.py"), video or video_artificial(".")], check=True)
        site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=site.serve_forever, daemon=True).start()
        with subprocess.Popen([programa, "--headless=new", "--no-first-run", "--enable-unsafe-webgpu", "--user-data-dir=" + os.path.join(pasta, "perfil"),
                               f"http://127.0.0.1:{site.server_port}/"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as janela:
            ok = Site.acabou.wait(600)
            janela.terminate()
        assert ok, "o navegador não terminou"
        if "sem placa" in Site.fim["biblioteca"].get("texto", ""):
            return print("O navegador não achou placa de vídeo: não testei.")
        for modo, o_que in MODOS.items():
            assert Site.fim[modo]["tipo"] == "pronto", (modo, Site.fim[modo])
            usou = (modo, "modelo") in Site.pedidos
            assert usou == (modo != "placa"), f"{modo}: {'usou' if usou else 'não usou'} a biblioteca"
        certo = Site.bolas["biblioteca"]
        assert len(certo["candidatas"]) > 20, "o vídeo não serve: quase nada para comparar"
        for modo in MODOS:
            comparar(certo, Site.bolas[modo], modo)
        t = {m: Site.fim[m]["segundos"] for m in ("biblioteca", "placa")}
        print(f"Os {len(MODOS)} modos deram o mesmo resultado em {json.load(open('bola_info.json'))['quadros']} quadros "
              f"({len(certo['posicoes'])} com bola). Biblioteca: {t['biblioteca']:.1f} s; motor próprio: {t['placa']:.1f} s.")
    finally:
        os.chdir(AQUI)
        for _ in range(20):                                        # o navegador demora um pouco para largar os arquivos
            shutil.rmtree(pasta, ignore_errors=True)
            if not os.path.exists(pasta):
                break
            time.sleep(0.5)


def comparar(certo, outro, modo):
    """Mesmos quadros, mesmas manchas, no mesmo lugar. A tolerância é a do arredondamento (2 casas no lugar, 3 no pico)."""
    assert certo["posicoes"].keys() == outro["posicoes"].keys(), modo
    assert certo["candidatas"].keys() == outro["candidatas"].keys(), modo
    for q, p in certo["posicoes"].items():
        assert max(abs(a - b) for a, b in zip(p, outro["posicoes"][q])) < 0.021, (modo, q)
    for q, todas in certo["candidatas"].items():
        assert len(todas) == len(outro["candidatas"][q]), (modo, q)
        for a, b in zip(todas, outro["candidatas"][q]):
            assert abs(a[0] - b[0]) < 0.021 and abs(a[1] - b[1]) < 0.021 and abs(a[2] - b[2]) < 0.0021 and a[3] == b[3], (modo, q, a, b)


if __name__ == "__main__":
    main()
