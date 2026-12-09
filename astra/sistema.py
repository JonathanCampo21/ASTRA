"""Integração com o Windows: iniciar a ASTRA junto com o PC e criar atalho na área de trabalho.

    python -m astra windows instalar     # liga
    python -m astra windows remover      # desliga
    python -m astra windows status

A ASTRA passa a rodar escondida (sem janela preta) assim que você entra no Windows.
O atalho da área de trabalho só abre o navegador na ASTRA, que já está rodando.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from astra.config import RAIZ

NOME_INICIAR = "ASTRA (servidor).vbs"
NOME_ATALHO = "ASTRA.url"


def pasta_inicializar() -> Path:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        raise RuntimeError("Isso só funciona no Windows (variável APPDATA não encontrada).")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def area_de_trabalho() -> Path:
    perfil = Path(os.environ.get("USERPROFILE") or Path.home())
    for nome in ("Desktop", "Área de Trabalho", "OneDrive/Desktop", "OneDrive/Área de Trabalho"):
        p = perfil / nome
        if p.is_dir():
            return p
    return perfil / "Desktop"


def _pythonw(raiz: Path) -> Path:
    """O pythonw.exe do .venv roda sem abrir janela de terminal."""
    for p in (raiz / ".venv" / "Scripts" / "pythonw.exe", Path(sys.executable).with_name("pythonw.exe")):
        if p.exists():
            return p
    return Path(sys.executable)


def script_iniciar(raiz: Path, python: Path, rede: bool = False) -> str:
    # VBScript: único jeito nativo do Windows de abrir um programa sem nenhuma janela.
    return (
        "' Criado pela ASTRA: inicia o servidor escondido quando o Windows liga.\r\n"
        "' Para desligar: python -m astra windows remover (ou apague este arquivo).\r\n"
        'Set sh = CreateObject("WScript.Shell")\r\n'
        f'sh.CurrentDirectory = "{raiz}"\r\n'
        f'sh.Run """{python}"" -m astra servidor --sem-navegador{" --rede" if rede else ""}", 0, False\r\n'
    )


def atalho_url(porta: int) -> str:
    return f"[InternetShortcut]\r\nURL=http://localhost:{porta}/\r\n"


def instalar(porta: int, raiz: Path = RAIZ, rede: bool = False) -> list[Path]:
    criados = []
    destino = pasta_inicializar() / NOME_INICIAR
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(script_iniciar(raiz, _pythonw(raiz), rede), encoding="utf-16", newline="")  # VBScript entende UTF-16 (acentos no caminho)
    criados.append(destino)
    atalho = area_de_trabalho() / NOME_ATALHO
    atalho.parent.mkdir(parents=True, exist_ok=True)
    atalho.write_text(atalho_url(porta), encoding="utf-8", newline="")
    criados.append(atalho)
    return criados


def remover() -> list[Path]:
    removidos = []
    for p in (pasta_inicializar() / NOME_INICIAR, area_de_trabalho() / NOME_ATALHO):
        if p.exists():
            p.unlink()
            removidos.append(p)
    return removidos


def instalado() -> bool:
    return (pasta_inicializar() / NOME_INICIAR).exists()
