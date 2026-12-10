"""Utilidades de texto: divisão em trechos e hashes."""
from __future__ import annotations

import hashlib
import re


def decodificar(dados: bytes) -> str:
    """UTF-8 primeiro (com ou sem BOM); arquivos antigos do Windows costumam estar em cp1252."""
    for codif in ("utf-8-sig", "cp1252"):
        try:
            return dados.decode(codif)
        except UnicodeDecodeError:
            continue
    return dados.decode("latin-1", errors="ignore")


def hash_texto(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8", "ignore")).hexdigest()[:24]


def normalizar(texto: str) -> str:
    texto = texto.replace("\r", "")
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


def dividir_em_trechos(texto: str, tamanho: int = 1200, sobreposicao: int = 200) -> list[str]:
    """Divide o texto em trechos de ~`tamanho` caracteres, preferindo quebrar em parágrafos/frases."""
    texto = normalizar(texto)
    if not texto:
        return []
    if sobreposicao >= tamanho:
        sobreposicao = tamanho // 4
    trechos: list[str] = []
    inicio = 0
    n = len(texto)
    while inicio < n:
        fim = min(inicio + tamanho, n)
        if fim < n:
            janela = texto[inicio:fim]
            # tenta cortar num parágrafo, depois numa frase, depois num espaço
            for sep in ("\n\n", ". ", "\n", " "):
                pos = janela.rfind(sep)
                if pos > tamanho * 0.5:
                    fim = inicio + pos + len(sep)
                    break
        trecho = texto[inicio:fim].strip()
        if trecho:
            trechos.append(trecho)
        if fim >= n:
            break
        inicio = max(fim - sobreposicao, inicio + 1)
    return trechos
