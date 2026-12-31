import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

MAOS = [("D", "Destro"), ("C", "Canhoto")]
ESTILOS = [("ataque", "Ataque"), ("defesa", "Defesa"), ("all-round", "All-round")]
VERSAO_PRIVACIDADE = "2026-12-23.3"    # muda quando o texto da página de privacidade mudar


class ContaManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **outros):
        conta = self.model(email=self.normalize_email(email), **outros)
        conta.set_password(password)
        conta.save(using=self._db)
        return conta


class Conta(AbstractUser):
    """Quem entra no sistema. A primeira conta criada é a dona (is_staff) e é quem faz convites."""
    username = first_name = last_name = None
    email = models.EmailField("e-mail", unique=True)
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = ContaManager()

    class Meta:
        constraints = [models.UniqueConstraint(Lower("email"), name="email_unico")]

    def __str__(self):
        return self.email


class Perfil(models.Model):
    conta = models.OneToOneField(Conta, models.CASCADE, related_name="perfil")
    nome = models.CharField("nome", max_length=40)
    mao = models.CharField("mão", max_length=1, choices=MAOS)
    estilo = models.CharField("estilo", max_length=10, choices=ESTILOS, blank=True)
    empunhadura = models.CharField("empunhadura", max_length=10, blank=True,
                                   choices=[("classica", "Clássica"), ("caneta", "Caneta")])
    nivel = models.CharField("nível", max_length=15, blank=True, choices=[
        ("iniciante", "Iniciante"), ("intermediario", "Intermediário"), ("avancado", "Avançado"), ("federado", "Federado")])
    clube = models.CharField("clube", max_length=60, blank=True)
    material = models.CharField("material", max_length=120, blank=True, help_text="Madeira e borrachas que você usa.")
    foto = models.CharField(max_length=40, blank=True, editable=False)      # nome do arquivo em dados/fotos
    raquete = models.JSONField(null=True, blank=True, editable=False)       # a montagem guardada no montador (raquete.py). Só a própria pessoa vê

    def __str__(self):
        return self.nome


class Consentimento(models.Model):
    """O que a pessoa aceitou, e quando."""
    conta = models.ForeignKey(Conta, models.CASCADE, related_name="consentimentos")
    texto = models.CharField(max_length=40)
    versao = models.CharField(max_length=20)
    quando = models.DateTimeField(auto_now_add=True)


def novo_codigo():
    return secrets.token_urlsafe(18)


def daqui_a_14_dias():
    return timezone.now() + timedelta(days=14)


class Convite(models.Model):
    codigo = models.CharField(max_length=40, unique=True, default=novo_codigo, editable=False)
    para = models.CharField("para quem", max_length=60)
    criado_por = models.ForeignKey(Conta, models.CASCADE, related_name="convites")
    criado = models.DateTimeField(auto_now_add=True)
    expira = models.DateTimeField(default=daqui_a_14_dias)
    usado_por = models.OneToOneField(Conta, models.SET_NULL, null=True, blank=True, related_name="convite")
    usado = models.DateTimeField(null=True, blank=True)

    @property
    def vale(self):
        return self.usado is None and self.expira > timezone.now()


class Adversario(models.Model):
    dono = models.ForeignKey(Conta, models.CASCADE, related_name="adversarios")
    nome = models.CharField("nome", max_length=40)
    mao = models.CharField("mão", max_length=1, choices=MAOS, blank=True)
    estilo = models.CharField("estilo", max_length=10, choices=ESTILOS, blank=True)

    class Meta:
        ordering = ["nome"]
        constraints = [models.UniqueConstraint("dono", Lower("nome"), name="adversario_unico")]

    def __str__(self):
        return self.nome_atual

    @property
    def perfil(self):
        """O perfil dele, só depois que ele aceitou o vínculo."""
        v = getattr(self, "vinculo", None)
        return v.para.perfil if v and v.situacao == "aceito" and v.para else None

    @property
    def nome_atual(self):
        return self.perfil.nome if self.perfil else self.nome

    @classmethod
    def chamado(cls, dono, nome):
        """O adversário desta pessoa com este nome: o que ela escreveu ou o do perfil dele, que é o que o site mostra. Compara aqui porque o
        banco não sabe que "JOÃO" e "João" são iguais."""
        meus, igual = list(cls.objects.filter(dono=dono).select_related("vinculo__para__perfil")), nome.casefold()
        return next((a for a in meus if a.nome.casefold() == igual), None) or next((a for a in meus if a.nome_atual.casefold() == igual), None)

    @property
    def mao_atual(self):
        return self.perfil.get_mao_display() if self.perfil else self.get_mao_display()

    @property
    def estilo_atual(self):
        return self.perfil.get_estilo_display() if self.perfil else self.get_estilo_display()


class Vinculo(models.Model):
    """Pedido para ligar um adversário à conta dele. Guardamos só o e-mail digitado: quem pede
    não fica sabendo se existe conta com ele."""
    adversario = models.OneToOneField(Adversario, models.CASCADE, related_name="vinculo")
    email = models.EmailField("e-mail dele")
    para = models.ForeignKey(Conta, models.CASCADE, null=True, blank=True, related_name="vinculos")
    situacao = models.CharField(max_length=10, default="pendente",
                                choices=[("pendente", "Aguardando"), ("aceito", "Aceito"), ("recusado", "Não aceito")])
    criado = models.DateTimeField(auto_now_add=True)


class Partida(models.Model):
    dono = models.ForeignKey(Conta, models.CASCADE, related_name="partidas")
    adversario = models.ForeignKey(Adversario, models.RESTRICT, related_name="partidas", verbose_name="adversário")
    data = models.DateField("data", default=timezone.localdate)
    local = models.CharField("local ou torneio", max_length=80, blank=True)
    melhor_de = models.PositiveSmallIntegerField("melhor de", default=5, choices=[(1, "1 set"), (3, "3 sets"), (5, "5 sets"), (7, "7 sets")])
    criada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-data", "-criada"]

    @property
    def da_capa(self):
        """O vídeo que representa a partida na lista: um pronto, se houver."""
        videos = sorted(self.videos.all(), key=lambda v: (v.situacao != "pronto", v.pk))
        return videos[0] if videos else None

    @property
    def placar(self):
        """(meus sets, sets dele), pelos sets informados."""
        sets = list(self.sets.all())
        return sum(s.meus > s.dele for s in sets), sum(s.dele > s.meus for s in sets)

    @property
    def resultado(self):
        meus, dele = self.placar
        falta = self.melhor_de // 2 + 1
        return "vitoria" if meus >= falta else "derrota" if dele >= falta else ""


class SetJogado(models.Model):
    partida = models.ForeignKey(Partida, models.CASCADE, related_name="sets")
    numero = models.PositiveSmallIntegerField()
    meus = models.PositiveSmallIntegerField()
    dele = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["numero"]
        constraints = [models.UniqueConstraint(fields=["partida", "numero"], name="set_unico")]


class Video(models.Model):
    """Um vídeo da partida e o andamento da análise. Os arquivos ficam em dados/videos/<id>/."""
    SITUACOES = [
        ("enviando", "Envio incompleto"), ("olhar", "Procurando a mesa"), ("mesa", "Falta conferir a mesa"),
        ("fila", "Na fila"), ("rodando", "Analisando"), ("bola", "Seguindo a bola"),
        ("pronto", "Pronto"), ("erro", "Não deu certo"), ("cancelado", "Cancelado")]
    ESPERAM_A_PESSOA = ("enviando", "mesa", "erro")         # não andam sozinhos: o aviso só sai se a pessoa fechar
    FORMATOS = [("vertical", "Vertical 9:16"), ("horizontal", "Horizontal 16:9"),
                ("transmissao", "Tela cheia 16:9"), ("quadrado", "Quadrado 1:1")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    partida = models.ForeignKey(Partida, models.CASCADE, related_name="videos")
    nome = models.CharField(max_length=120)
    extensao = models.CharField(max_length=6)
    tamanho = models.BigIntegerField()
    recebido = models.BigIntegerField(default=0)
    criado = models.DateTimeField(auto_now_add=True)
    situacao = models.CharField(max_length=10, choices=SITUACOES, default="enviando")
    na_fila_desde = models.DateTimeField(null=True, blank=True)
    etapa = models.CharField(max_length=80, blank=True)
    feito = models.IntegerField(default=0)
    total = models.IntegerField(default=0)
    aviso = models.TextField(blank=True)
    aviso_fechado = models.BooleanField(default=False)      # a pessoa fechou o aviso deste vídeo em Minhas partidas
    parar = models.BooleanField(default=False)              # a pessoa cancelou enquanto rodava
    bola_aqui = models.BooleanField(default=False)          # o navegador não consegue: o servidor segue a bola
    pronto_em = models.DateTimeField(null=True, blank=True)
    # o que a pessoa confirmou sobre a imagem
    cantos = models.JSONField(null=True, blank=True)        # 4 cantos; os 2 primeiros são uma ponta da mesa
    mesa_nova = models.BooleanField(default=False)          # os cantos mudaram e ainda não foram usados
    meu_lado = models.PositiveSmallIntegerField(null=True, blank=True)      # 1 ou 2, quando o vídeo começa (veja lados.py)
    do_set = models.PositiveSmallIntegerField(default=1)
    ate_set = models.PositiveSmallIntegerField(default=1)
    comeca_meus = models.PositiveSmallIntegerField(default=0)
    comeca_dele = models.PositiveSmallIntegerField(default=0)
    formato = models.CharField(max_length=12, choices=FORMATOS, blank=True)      # vazio: a análise vem primeiro, e o vídeo é montado quando a pessoa escolher
    resumo = models.JSONField(null=True, blank=True)        # os números que a análise devolveu
    medidas = models.JSONField(default=dict, blank=True)    # segundos por etapa e disco, para acompanhar o desempenho
    original_apagado = models.DateTimeField(null=True, blank=True)          # passou o prazo: ficaram os recortes e os números
    chave_envio = models.CharField(max_length=32, blank=True)               # de quem é a vez de enviar: muda quando outra janela assume (videos.py)

    class Meta:
        ordering = ["do_set", "criado"]

    @property
    def pasta(self):
        return settings.VIDEOS / str(self.id)

    @property
    def original(self):
        return self.pasta / f"original{self.extensao}"

    @property
    def tem_imagem(self):
        return self.tem("olhar_jogo.jpg")

    def tem(self, arquivo):
        return (self.pasta / arquivo).is_file()

    @property
    def falta_formato(self):
        """Já foi analisado, e o vídeo do jogo espera a pessoa escolher o formato."""
        return self.situacao == "pronto" and not self.formato

    @property
    def sumiu(self):
        """A pasta inteira não está mais no computador, sem ninguém ter apagado o vídeo aqui. Sobram os pontos e o que a pessoa disse."""
        return self.situacao in ("pronto", "erro", "cancelado") and not self.pasta.is_dir()

    def sets_pelas_trocas(self):
        """Até que set o vídeo parece ir, pelas trocas de lado que a imagem mostrou. None se ela não mostrou."""
        from .contagem import trocas_vistas
        lados = trocas_vistas(list(self.pontos.filter(vale=True)))
        return lados and min(self.partida.melhor_de, self.do_set + sum(a != b for a, b in zip(lados, lados[1:])))       # a última troca do set decisivo não abre outro

    @property
    def sobra_de_sets(self):
        """O aviso para quando o vídeo diz mostrar um set que a partida não tem. Nada é apagado: a pessoa corrige um dos dois."""
        if self.ate_set <= self.partida.melhor_de:
            return ""
        quais = f"o set {self.do_set}" if self.do_set == self.ate_set else f"os sets {self.do_set} a {self.ate_set}"
        return f"Este vídeo diz mostrar {quais}, mas a partida é melhor de {self.partida.melhor_de}. Corrija os sets do vídeo ou o número de sets da partida."


class Ponto(models.Model):
    """Um ponto do jogo. A primeira parte é o que a imagem mostrou, por lado da mesa: 0 é perto da câmera ou esquerda, 1 é
    fundo ou direita. A segunda é o que a pessoa disse. As duas ficam separadas para dar para medir o acerto dos palpites."""
    COMO = [("rede", "Rede"), ("fora", "Fora"), ("nao_alcancou", "Não alcançou"), ("winner", "Winner")]
    SACOU = [("eu", "Eu"), ("ele", "Adversário"), ("nao_sei", "Não sei")]
    DESCARTES = [("devolvida", "Bola devolvida a quem ia sacar"), ("quicada", "Bola quicada na mão, antes do saque"), ("repetido", "O mesmo rali de novo, por edição do vídeo"),
                 ("unido", "Virou parte de um ponto maior"), ("dividido", "Foi separado em dois pontos")]
    TROCADOS = ("unido", "dividido")                        # a pessoa pôs outro ponto no lugar: fica guardado só para dar para desfazer
    CERTEZA_MINIMA = 0.4                                    # abaixo disso o palpite erra mais do que acerta: melhor não dar
    video = models.ForeignKey(Video, models.CASCADE, related_name="pontos")
    ini = models.FloatField()                               # segundos, no vídeo já estabilizado
    fim = models.FloatField()
    saca = models.PositiveSmallIntegerField(null=True)
    golpes = models.JSONField(default=list)                 # [[segundo, lado]]
    quiques = models.JSONField(default=list)                # [{t, lado, u, v, visto}]; u: esquerda (0) à direita (1) de quem está ali; v: da rede (0) ao fundo (1)
    perdeu = models.PositiveSmallIntegerField(null=True)
    trocado = models.BooleanField(null=True)                # pela roupa: os dois já trocaram de lado desde o começo do vídeo? None: não deu para ver (trocas.py)
    como_visto = models.CharField(max_length=12, blank=True)
    certeza = models.FloatField(default=0)
    descarte = models.CharField(max_length=12, choices=DESCARTES, blank=True)   # por que ficou fora da conta sem a pessoa pedir (pontos.py)
    # o que a pessoa disse
    ganhei = models.BooleanField(null=True)
    como = models.CharField(max_length=12, choices=COMO, blank=True)
    lugar = models.JSONField(null=True, blank=True)         # {u, v, de}: onde caiu a última bola, no lado de quem perdeu. de: "eu" ou "ele", quem tinha perdido quando a pessoa marcou
    saque_dito = models.CharField(max_length=8, choices=SACOU, blank=True)      # quem sacou, pela pessoa e não pelo lado da mesa: assim a troca de lado não muda a resposta
    vale = models.BooleanField(default=True)                # False: não foi ponto
    vale_dito = models.BooleanField(default=False)          # quem decidiu se vale foi a pessoa: a análise não muda mais
    a_mao = models.BooleanField(default=False)              # a pessoa marcou o começo e o fim
    abre_set = models.BooleanField(default=False)           # a pessoa disse que um set começa aqui
    # calculado com todos os pontos do vídeo (contagem.py)
    do_set = models.PositiveSmallIntegerField(default=1)
    meu_lado = models.PositiveSmallIntegerField(null=True)

    class Meta:
        ordering = ["video", "ini"]

    @property
    def mexido(self):
        """A pessoa já disse alguma coisa deste ponto? Então nenhuma análise nova o apaga nem o tira da conta."""
        return bool(self.a_mao or self.conferido or self.como or self.lugar or self.abre_set or self.saque_dito or self.vale_dito)

    @property
    def conferido(self):
        return self.ganhei is not None

    @property
    def palpite(self):
        """True: acho que ganhei; False: acho que perdi; None: a imagem não deixa dizer."""
        if self.perdeu is None or self.meu_lado is None or self.certeza < self.CERTEZA_MINIMA:
            return None
        return self.perdeu != self.meu_lado

    @property
    def ganhou(self):
        """O que vale: o que a pessoa disse ou, na falta, o palpite."""
        return self.ganhei if self.conferido else self.palpite

    @property
    def terminou(self):
        """Como acabou: o que a pessoa disse ou, se ela concorda com quem ganhou, o que a imagem mostrou."""
        return self.como or (self.como_visto if self.ganhou is not None and self.ganhou == self.palpite else "")

    @property
    def saquei(self):
        """O que vale: o que a pessoa disse ou, na falta, o que a imagem mostrou."""
        if self.saque_dito:
            return {"eu": True, "ele": False}.get(self.saque_dito)
        return None if self.saca is None or self.meu_lado is None else self.saca == self.meu_lado

    @property
    def sacou(self):
        """O lado da mesa de quem sacou, ou None se não se sabe."""
        if self.saque_dito:
            return None if self.saquei is None or self.meu_lado is None else self.meu_lado if self.saquei else 1 - self.meu_lado
        return self.saca

    @property
    def viu_o_saque(self):
        """A bola foi seguida desde o saque? Dizer quem sacou não prova isso: só a imagem. Se ela apontou outra pessoa, o que ela viu não era o saque."""
        return self.saca is not None and self.sacou == self.saca

    @property
    def erro_de_saque(self):
        """Quem sacou perdeu sem a bola quicar do outro lado. Só com o saque visto: sem ele, a bola do lado de cá pode ser um erro no meio do rali."""
        return bool(self.quiques and self.viu_o_saque and self.saquei is not None and self.ganhou is not None and self.ganhou != self.saquei
                    and all(q["lado"] == self.saca for q in self.quiques))

    @property
    def quem_perdeu(self):
        return {True: "ele", False: "eu"}.get(self.ganhou, "")

    @property
    def lugar_do_outro(self):
        """A pessoa marcou o lugar quando o ponto era do outro. A marca não vale mais, mas fica guardada: se o ponto voltar a ser dele, ela volta."""
        return bool(self.lugar and self.lugar.get("de", self.quem_perdeu) != self.quem_perdeu)

    @property
    def caiu(self):
        """Onde quicou a última bola, no lado de quem perdeu: {u, v}, ou None se não deu para ver."""
        if self.lugar and not self.lugar_do_outro:
            return {"u": self.lugar["u"], "v": self.lugar["v"]}
        if self.ganhou is None or self.meu_lado is None or not self.quiques or self.erro_de_saque:
            return None
        perdeu, q = 1 - self.meu_lado if self.ganhou else self.meu_lado, self.quiques[-1]
        return {"u": q["u"], "v": q["v"]} if q["lado"] == perdeu and q["u"] is not None else None

    @property
    def clipe(self):
        return self.video.pasta / f"ponto_{self.pk}.mp4"

    @property
    def capa(self):
        return self.clipe.with_suffix(".jpg")


class Correcao(models.Model):
    """Como os pontos estavam antes de cada toque da pessoa, para ela poder desfazer."""
    GUARDADAS = 50
    video = models.ForeignKey(Video, models.CASCADE, related_name="correcoes")
    quando = models.DateTimeField(auto_now_add=True)
    antes = models.JSONField(default=dict)                  # {id do ponto: {campo: valor}}
    criados = models.JSONField(default=list)                # ids dos pontos que nasceram nesse toque

    class Meta:
        ordering = ["-pk"]


class Treino(models.Model):
    """O treino de uma semana: o lugar da mesa escolhido e os dias em que a pessoa disse que treinou (treino.py)."""
    dono = models.ForeignKey(Conta, models.CASCADE, related_name="treinos")
    foco = models.CharField(max_length=20)                  # a zona, como "longa-esquerda", ou "saque"
    comecou = models.DateField(default=timezone.localdate)
    terminou = models.DateField(null=True, blank=True)      # começou outro ou parou este
    feitos = models.JSONField(default=list)                 # ["2026-12-23"]

    class Meta:
        ordering = ["-comecou", "-pk"]
