"""Acesso de qualquer lugar pelo Tailscale (rede privada entre os SEUS aparelhos, grátis).

`tailscale serve` publica a ASTRA só dentro da sua rede Tailscale, com HTTPS de verdade
(https://nome-do-pc.algo.ts.net). Nada fica aberto para a internet e não precisa mexer no roteador.
O HTTPS ainda libera o microfone e as notificações no celular.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

INSTALAR = "https://tailscale.com/download"


def executavel() -> str | None:
    achado = shutil.which("tailscale")
    if achado:
        return achado
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", "")):
        p = Path(base) / "Tailscale" / "tailscale.exe"
        if base and p.is_file():
            return str(p)
    return None


def _rodar(exe: str, *args: str, timeout: int = 60) -> subprocess.CompletedProcess:
    try:
        return subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:  # o Tailscale fica esperando: quase sempre é o HTTPS desligado no painel
        saida = (e.stdout or b"") + (e.stderr or b"")
        texto = saida.decode(errors="replace") if isinstance(saida, bytes) else str(saida)
        return subprocess.CompletedProcess([exe, *args], 1, "", texto or "O Tailscale não respondeu.")


def estado(exe: str) -> dict:
    r = _rodar(exe, "status", "--json")
    if r.returncode != 0:
        return {"conectado": False, "erro": (r.stderr or r.stdout).strip()}
    dados = json.loads(r.stdout or "{}")
    eu = dados.get("Self") or {}
    dns = (eu.get("DNSName") or "").rstrip(".")
    return {"conectado": dados.get("BackendState") == "Running", "dns": dns,
            "endereco": f"https://{dns}" if dns else "", "ips": eu.get("TailscaleIPs") or []}


def ligar(exe: str, porta: int) -> subprocess.CompletedProcess:
    return _rodar(exe, "serve", "--bg", str(porta), timeout=25)


def desligar(exe: str) -> subprocess.CompletedProcess:
    return _rodar(exe, "serve", "reset")
