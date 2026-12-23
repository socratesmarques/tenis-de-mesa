"""A consulta ao Windows que derruba o programa com o processador lotado (veja sem_wmi.py) não pode voltar."""
import ast
import platform

from django.conf import settings
from django.test import SimpleTestCase


class SemWmi(SimpleTestCase):
    def test_e_o_primeiro_import_de_cada_programa(self):
        for nome in ("manage.py", "app.py", "jogadores.py", "olhar.py", "tracknet.py"):
            primeiro = next(n for n in ast.parse((settings.AQUI / nome).read_text(encoding="utf-8")).body if isinstance(n, (ast.Import, ast.ImportFrom)))
            self.assertEqual(primeiro.names[0].name, "sem_wmi", nome)

    def test_a_consulta_esta_desligada(self):
        if hasattr(platform, "_wmi_query"):
            with self.assertRaises(OSError):
                platform._wmi_query("CPU", "Architecture")
        self.assertTrue(platform.system() and platform.machine())
