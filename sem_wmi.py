"""Importe isto antes de qualquer outra coisa nos programas que usam waitress, ultralytics ou torch.

Eles perguntam ao Python em que sistema estão. No Windows, o Python 3.12 faz essa pergunta por WMI e, com o processador
lotado (outra análise rodando, por exemplo), ela estoura o tempo e deixa uma linha perdida estragando a memória: depois
disso o OpenCV passa a dar "Unknown C++ exception" ou o programa inteiro fecha com o código 0xC000070A. Medido em
22/12/2026 com o Python 3.12.10. Sem o WMI, o Python usa o outro caminho dele, com a mesma resposta."""
import platform


def _sem_wmi(*_):
    raise OSError("not supported")


if hasattr(platform, "_wmi_query"):
    platform._wmi_query = _sem_wmi
