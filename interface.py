"""Janela simples para o rastreador:  python interface.py"""
import json, os, queue, shutil, signal, subprocess, sys, threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

AQUI = os.path.dirname(os.path.abspath(__file__))


class App:
    def __init__(self, raiz):
        self.raiz, self.proc, self.fila, self.resultado = raiz, None, queue.Queue(), None
        raiz.title("Rastreador de tênis de mesa")
        raiz.protocol("WM_DELETE_WINDOW", self.fechar)
        q = ttk.Frame(raiz, padding=16)
        q.grid(sticky="nsew")
        raiz.columnconfigure(0, weight=1)
        raiz.rowconfigure(0, weight=1)
        q.columnconfigure(1, weight=1)
        q.columnconfigure(2, weight=1)

        self.video = tk.StringVar()
        self.camera = tk.StringVar(value="fundo")
        self.tv = tk.BooleanVar(value=False)
        self.refazer = tk.BooleanVar(value=False)

        ttk.Label(q, text="Vídeo").grid(row=0, column=0, sticky="w")
        ttk.Entry(q, textvariable=self.video, width=50).grid(row=0, column=1, columnspan=2, sticky="ew", padx=4)
        ttk.Button(q, text="Escolher...", command=self.escolher).grid(row=0, column=3)

        ttk.Label(q, text="Câmera").grid(row=1, column=0, sticky="w", pady=6)
        for col, (txt, v) in enumerate((("Atrás de um jogador", "fundo"), ("De lado", "lado")), 1):
            ttk.Radiobutton(q, text=txt, value=v, variable=self.camera, command=self.rotulos).grid(row=1, column=col, sticky="w")
        ttk.Checkbutton(q, text="Vídeo de TV ou gravação de tela", variable=self.tv).grid(row=2, column=1, columnspan=2, sticky="w")

        self.titulos = [ttk.Label(q, font=("", 10, "bold")) for _ in range(2)]
        for i, t in enumerate(self.titulos):
            t.grid(row=3, column=i + 1, sticky="w", pady=(12, 2))
        self.campos = {}
        for lin, (chave, txt, ini) in enumerate((("nome", "Nome", ""), ("sets", "Sets", "0"), ("pontos", "Pontos antes do rali", "0")), 4):
            ttk.Label(q, text=txt).grid(row=lin, column=0, sticky="w")
            self.campos[chave] = [tk.StringVar(value=ini) for _ in range(2)]
            for i, var in enumerate(self.campos[chave]):
                ttk.Entry(q, textvariable=var).grid(row=lin, column=i + 1, sticky="ew", padx=4, pady=2)

        ttk.Label(q, text="Quem saca").grid(row=7, column=0, sticky="w", pady=(12, 0))
        ttk.Label(q, text="Quem ganhou o ponto").grid(row=8, column=0, sticky="w")
        self.saca = ttk.Combobox(q, state="readonly")
        self.vencedor = ttk.Combobox(q, state="readonly")
        self.saca.grid(row=7, column=1, sticky="ew", padx=4, pady=(12, 0))
        self.vencedor.grid(row=8, column=1, sticky="ew", padx=4, pady=2)
        for var in self.campos["nome"]:
            var.trace_add("write", lambda *_: self.rotulos())

        ttk.Checkbutton(q, text="Começar do zero (marcar a mesa de novo)", variable=self.refazer).grid(row=9, column=1, columnspan=2, sticky="w", pady=6)
        barra = ttk.Frame(q)
        barra.grid(row=10, column=0, columnspan=4, sticky="w", pady=4)
        self.b_rodar = ttk.Button(barra, text="Processar", command=self.processar)
        self.b_parar = ttk.Button(barra, text="Cancelar", command=self.parar, state="disabled")
        self.b_abrir = ttk.Button(barra, text="Abrir o vídeo pronto", command=self.abrir, state="disabled")
        for b in (self.b_rodar, self.b_parar, self.b_abrir):
            b.pack(side="left", padx=(0, 8))
        self.andamento = ttk.Progressbar(q, mode="indeterminate")
        self.andamento.grid(row=11, column=0, columnspan=4, sticky="ew")
        self.log = scrolledtext.ScrolledText(q, height=12, state="disabled", wrap="word")
        self.log.grid(row=12, column=0, columnspan=4, sticky="nsew", pady=(6, 0))
        q.rowconfigure(12, weight=1)
        self.rotulos()
        self.escrever("Na primeira vez de cada vídeo abre uma janela para clicar 6 pontos da mesa.\n"
                      "Nela: z desfaz, Enter confirma, q cancela.\n")
        raiz.after(100, self.ler)

    def lados(self):
        return ("PERTO", "LONGE") if self.camera.get() == "fundo" else ("ESQUERDA", "DIREITA")

    def nomes(self):
        return [v.get().strip() or l.title() for v, l in zip(self.campos["nome"], self.lados())]

    def rotulos(self):
        textos = ("Jogador perto da câmera", "Jogador do fundo") if self.camera.get() == "fundo" else ("Jogador da esquerda", "Jogador da direita")
        for t, x in zip(self.titulos, textos):
            t.config(text=x)
        for caixa, extra in ((self.saca, []), (self.vencedor, ["Não informar"])):
            escolhido = max(caixa.current(), 0) if caixa.cget("values") else len(extra) * 2
            caixa.config(values=self.nomes() + extra)
            caixa.current(escolhido)

    def escolher(self):
        nome = filedialog.askopenfilename(filetypes=[("Vídeos", "*.mp4 *.mov *.avi *.mkv"), ("Todos", "*.*")])
        if nome:
            self.video.set(nome)

    def preparar(self):
        """Confere os campos, grava partida.json e devolve o comando."""
        video = self.video.get().strip()
        if not os.path.isfile(video):
            raise ValueError("Escolha um vídeo.")
        try:
            sets = [int(v.get()) for v in self.campos["sets"]]
            pontos = [int(v.get()) for v in self.campos["pontos"]]
        except ValueError:
            raise ValueError("Sets e pontos precisam ser números.")
        if min(sets + pontos) < 0:
            raise ValueError("Sets e pontos não podem ser negativos.")
        lados, nomes = self.lados(), self.nomes()
        pasta = os.path.join(AQUI, "saida", os.path.splitext(os.path.basename(video))[0])
        mesa = os.path.join(pasta, "mesa.json")
        if os.path.isfile(mesa):
            with open(mesa) as f:
                if (json.load(f).get("vista") == "fundo") != (self.camera.get() == "fundo"):
                    self.refazer.set(True)       # trocou o tipo de câmera
        if self.refazer.get():
            shutil.rmtree(pasta, ignore_errors=True)
        os.makedirs(pasta, exist_ok=True)
        partida = {"nomes": dict(zip(lados, nomes)), "sets": dict(zip(lados, sets)),
                   "pontos": dict(zip(lados, pontos)), "saca": lados[self.saca.current()]}
        with open(os.path.join(pasta, "partida.json"), "w", encoding="utf-8") as f:
            json.dump(partida, f, ensure_ascii=False)
        cmd = [sys.executable, os.path.join(AQUI, "rastrear.py"), video]
        if self.camera.get() == "fundo":
            cmd.append("--fundo")
        if self.tv.get():
            cmd.append("--tv")
        if self.vencedor.current() < 2:
            cmd += ["--vencedor", lados[self.vencedor.current()].lower()]
        self.resultado = os.path.join(pasta, "vertical.mp4")
        return cmd

    def processar(self):
        try:
            cmd = self.preparar()
        except (ValueError, OSError) as e:
            messagebox.showerror("Falta alguma coisa", str(e))
            return
        self.refazer.set(False)
        self.b_rodar.config(state="disabled")
        self.b_abrir.config(state="disabled")
        self.b_parar.config(state="normal")
        self.andamento.start(12)
        ambiente = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=ambiente,
                                     encoding="utf-8", errors="replace", start_new_session=os.name != "nt")
        threading.Thread(target=self.acompanhar, args=(self.proc,), daemon=True).start()

    def acompanhar(self, proc):
        for linha in proc.stdout:
            self.fila.put(linha)
        self.fila.put(proc.wait())

    def ler(self):
        while not self.fila.empty():
            item = self.fila.get()
            if isinstance(item, str):
                self.escrever(item)
                continue
            self.proc = None
            self.andamento.stop()
            self.b_rodar.config(state="normal")
            self.b_parar.config(state="disabled")
            if item == 0:
                self.b_abrir.config(state="normal")
                self.escrever("\nTerminou.\n")
            else:
                self.escrever("\nNão terminou. Veja a mensagem acima.\n")
        self.raiz.after(100, self.ler)

    def escrever(self, texto):
        self.log.config(state="normal")
        self.log.insert("end", texto)
        self.log.see("end")
        self.log.config(state="disabled")

    def parar(self):
        if self.proc:            # encerra também a etapa que estiver rodando
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proc.pid)], capture_output=True)
            else:
                os.killpg(self.proc.pid, signal.SIGTERM)

    def abrir(self):
        if os.name == "nt":
            os.startfile(self.resultado)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", self.resultado])

    def fechar(self):
        self.parar()
        self.raiz.destroy()


if __name__ == "__main__":
    raiz = tk.Tk()
    App(raiz)
    raiz.mainloop()
