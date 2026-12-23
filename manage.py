"""Comandos do sistema. Os mais usados: abrir, trabalhador, copia, test."""
import sem_wmi  # noqa: F401  (primeiro de todos)
import os
import sys

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "raiox.settings")
    from django.core.management import execute_from_command_line
    execute_from_command_line(sys.argv)
