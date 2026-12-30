import django.db.models.deletion
from django.db import migrations, models


def quem_decidiu(apps, _):
    """Até aqui só a pessoa podia dizer que um trecho não foi ponto: tudo o que está fora da conta é decisão dela."""
    apps.get_model("jogo", "Ponto").objects.filter(vale=False).update(vale_dito=True)


class Migration(migrations.Migration):
    dependencies = [("jogo", "0007_trocas_de_lado")]
    operations = [
        migrations.AddField("ponto", "descarte", models.CharField(blank=True, max_length=12, choices=[
            ("devolvida", "Bola devolvida a quem ia sacar"), ("quicada", "Bola quicada na mão, antes do saque"), ("repetido", "O mesmo rali de novo, por edição do vídeo"),
            ("unido", "Virou parte de um ponto maior"), ("dividido", "Foi separado em dois pontos")])),
        migrations.AddField("ponto", "vale_dito", models.BooleanField(default=False)),
        migrations.CreateModel(name="Correcao", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("quando", models.DateTimeField(auto_now_add=True)),
            ("antes", models.JSONField(default=dict)),
            ("criados", models.JSONField(default=list)),
            ("video", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="correcoes", to="jogo.video")),
        ], options={"ordering": ["-pk"]}),
        migrations.RunPython(quem_decidiu, migrations.RunPython.noop),
    ]
