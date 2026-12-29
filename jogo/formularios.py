from allauth.core.exceptions import ImmediateHttpResponse
from django import forms
from django.db import transaction
from django.shortcuts import render
from django.utils import timezone

from .adaptador import convite_da_visita
from .contagem import recontar_partida
from .models import MAOS, VERSAO_PRIVACIDADE, Adversario, Consentimento, Conta, Convite, Partida, Perfil, SetJogado, Vinculo


def sem_tracos(form):
    """Nas listas opcionais, "Não informar" no lugar dos tracinhos do Django."""
    for campo in form.fields.values():
        if isinstance(campo, forms.TypedChoiceField) and not campo.required:
            campo.choices = [("", "Não informar")] + [c for c in campo.choices if c[0]]


class Cadastro(forms.Form):
    """Campos a mais ao criar a conta. Só nome e mão são pedidos; o resto do perfil fica para depois."""
    nome = forms.CharField(label="Nome", max_length=40)
    mao = forms.ChoiceField(label="Com que mão você joga?", choices=MAOS, widget=forms.RadioSelect)
    maior = forms.BooleanField(label="Tenho 18 anos ou mais", error_messages={
        "required": "Por enquanto só aceitamos maiores de 18 anos."})
    aceite = forms.BooleanField(label="Li e aceito como meus dados são usados", error_messages={
        "required": "Para criar a conta é preciso aceitar."})

    field_order = ["nome", "email", "password1", "mao", "maior", "aceite"]

    def signup(self, request, conta):
        dados = self.cleaned_data
        with transaction.atomic():
            Perfil.objects.create(conta=conta, nome=dados["nome"].strip(), mao=dados["mao"])
            for texto in ("privacidade", "maior de 18"):
                Consentimento.objects.create(conta=conta, texto=texto, versao=VERSAO_PRIVACIDADE)
            convite = convite_da_visita(request)
            if convite:
                # só vale uma vez, mesmo com dois envios ao mesmo tempo
                if not Convite.objects.filter(pk=convite.pk, usado=None).update(usado=timezone.now(), usado_por=conta):
                    conta.delete()
                    raise ImmediateHttpResponse(render(request, "jogo/convite_vencido.html", status=409))
                request.session.pop("convite", None)
            elif Conta.objects.count() == 1:
                conta.is_staff = True
                conta.save(update_fields=["is_staff"])


class FormPerfil(forms.ModelForm):
    arquivo_foto = forms.ImageField(label="Foto", required=False, widget=forms.FileInput(attrs={"accept": "image/*"}))

    class Meta:
        model = Perfil
        fields = ["nome", "mao", "estilo", "empunhadura", "nivel", "clube", "material"]
        widgets = {"mao": forms.RadioSelect}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields["mao"].choices = MAOS
        sem_tracos(self)

    def clean_arquivo_foto(self):
        foto = self.cleaned_data["arquivo_foto"]
        if foto and foto.size > 12 << 20:
            raise forms.ValidationError("A foto precisa ter até 12 MB.")
        return foto


class FormConvite(forms.ModelForm):
    class Meta:
        model = Convite
        fields = ["para"]


class FormAdversario(forms.ModelForm):
    class Meta:
        model = Adversario
        fields = ["nome", "mao", "estilo"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        sem_tracos(self)

    def clean_nome(self):
        nome = " ".join(self.cleaned_data["nome"].split())
        if any(a.casefold() == nome.casefold() for a in Adversario.objects.filter(dono=self.instance.dono).exclude(pk=self.instance.pk).values_list("nome", flat=True)):
            raise forms.ValidationError("Você já tem um adversário com esse nome.")
        return nome


class FormVinculo(forms.ModelForm):
    class Meta:
        model = Vinculo
        fields = ["email"]


class FormPartida(forms.ModelForm):
    """Adversário escolhido da lista ou digitado, e o placar set a set (o que ainda não foi jogado fica vazio)."""
    adversario_nome = forms.CharField(label="Contra quem?", max_length=40, widget=forms.TextInput(attrs={
        "list": "conhecidos", "autocomplete": "off", "placeholder": "Pedro"}))

    class Meta:
        model = Partida
        fields = ["data", "local", "melhor_de"]
        widgets = {"data": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *a, dono, **k):
        super().__init__(*a, **k)
        self.dono = dono
        if self.instance.pk:
            self.fields["adversario_nome"].initial = self.instance.adversario.nome_atual
        feitos = {s.numero: s for s in self.instance.sets.all()} if self.instance.pk else {}
        for n in range(1, 8):
            for quem in ("meus", "dele"):
                self.fields[f"{quem}_{n}"] = forms.IntegerField(
                    required=False, min_value=0, max_value=99, initial=getattr(feitos.get(n), quem, None),
                    widget=forms.NumberInput(attrs={"inputmode": "numeric", "aria-label": f"Set {n}, {'você' if quem == 'meus' else 'adversário'}"}))

    def linhas_de_sets(self):
        return [(n, self[f"meus_{n}"], self[f"dele_{n}"]) for n in range(1, 8)]

    def clean_data(self):
        data = self.cleaned_data["data"]
        if data > timezone.localdate():
            raise forms.ValidationError("A data não pode ser no futuro.")
        return data

    def clean(self):
        d = super().clean()
        melhor_de, sets, acabou = d.get("melhor_de"), [], False
        if not melhor_de:
            return d
        for n in range(1, 8):
            meus, dele = d.get(f"meus_{n}"), d.get(f"dele_{n}")
            if meus is None and dele is None:
                acabou = True
                continue
            if meus is None or dele is None:
                raise forms.ValidationError(f"Falta um dos lados do placar no set {n}.")
            if meus == dele:
                raise forms.ValidationError(f"O set {n} está empatado: alguém precisa ter ganhado.")
            if acabou:
                raise forms.ValidationError(f"Preencha os sets em ordem: falta algum antes do {n}.")
            if n > melhor_de or max(sum(a > b for a, b in sets), sum(b > a for a, b in sets)) > melhor_de // 2:
                raise forms.ValidationError(f"A partida já tinha acabado antes do set {n}. Confira o placar ou o número de sets.")
            sets.append((meus, dele))
        d["sets"] = sets
        return d

    @transaction.atomic
    def save(self, commit=True):
        nome = " ".join(self.cleaned_data["adversario_nome"].split())
        partida = super().save(commit=False)
        antes = partida.adversario if partida.pk else None
        partida.dono = self.dono
        if not (antes and antes.nome_atual.casefold() == nome.casefold()):
            partida.adversario = Adversario.chamado(self.dono, nome) or Adversario.objects.create(dono=self.dono, nome=nome)
        partida.save()
        partida.sets.all().delete()
        SetJogado.objects.bulk_create(SetJogado(partida=partida, numero=n, meus=a, dele=b)
                                      for n, (a, b) in enumerate(self.cleaned_data["sets"], 1))
        recontar_partida(partida)
        return partida
