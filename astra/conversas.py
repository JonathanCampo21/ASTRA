"""Conversas guardadas: cada aparelho tem a sua, e nenhuma se perde ao começar outra.

Cada conversa é um arquivo em data/conversas/salvas/<id>.json com título, datas, aparelho e mensagens.
"""
from __future__ import annotations

import json
import secrets
import threading
from datetime import datetime
from pathlib import Path

TAMANHO_TITULO = 60


def _agora() -> str:
    return datetime.now().isoformat(timespec="microseconds")


def _titulo(pergunta: str) -> str:
    t = " ".join(pergunta.split())
    return t if len(t) <= TAMANHO_TITULO else t[:TAMANHO_TITULO - 1].rstrip() + "…"


class Conversas:
    def __init__(self, pasta: Path):
        self.pasta = Path(pasta)
        self.pasta.mkdir(parents=True, exist_ok=True)
        self._trava = threading.Lock()

    def _arquivo(self, ident: str) -> Path | None:
        if not ident or not ident.isalnum():  # só letras e números: nada de ../
            return None
        return self.pasta / f"{ident}.json"

    def _salvar(self, c: dict) -> None:
        arq = self._arquivo(c["id"])
        tmp = arq.with_suffix(".tmp")
        tmp.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(arq)

    def criar(self, aparelho: str = "") -> dict:
        c = {"id": secrets.token_hex(6), "titulo": "Conversa nova", "criada": _agora(), "atualizada": _agora(),
             "aparelho": aparelho, "mensagens": []}
        with self._trava:
            self._salvar(c)
        return c

    def obter(self, ident: str) -> dict | None:
        arq = self._arquivo(ident)
        if not arq or not arq.is_file():
            return None
        try:
            return json.loads(arq.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def listar(self) -> list[dict]:
        """Resumo de todas (sem as mensagens), da mais recente para a mais antiga. Conversas vazias ficam de fora."""
        lista = []
        for arq in self.pasta.glob("*.json"):
            c = self.obter(arq.stem)
            if c and c["mensagens"]:
                lista.append({k: c[k] for k in ("id", "titulo", "criada", "atualizada", "aparelho")}
                             | {"mensagens": len(c["mensagens"])})
        return sorted(lista, key=lambda c: c["atualizada"], reverse=True)

    def acrescentar(self, ident: str, pergunta: str, resposta: str, imagens: list[str] | None = None,
                    contexto: str = "", autor: str = "") -> dict | None:
        """`imagens`: miniaturas (data URL) para mostrar na conversa; `contexto`: o que a ASTRA leu nelas;
        `autor`: quem respondeu, quando não foi a ASTRA ("claude")."""
        with self._trava:
            c = self.obter(ident)
            if not c:
                return None
            if not c["mensagens"]:
                c["titulo"] = _titulo(pergunta or "Imagem")
            usuario = {"role": "user", "content": pergunta}
            if imagens:
                usuario["imagens"] = imagens
            if contexto:
                usuario["contexto"] = contexto
            c["mensagens"] += [usuario, {"role": "assistant", "content": resposta, **({"autor": autor} if autor else {})}]
            c["atualizada"] = _agora()
            self._salvar(c)
            return c

    def renomear(self, ident: str, titulo: str) -> dict | None:
        with self._trava:
            c = self.obter(ident)
            if not c or not titulo.strip():
                return None
            c["titulo"] = _titulo(titulo)
            self._salvar(c)
            return c

    def apagar(self, ident: str) -> bool:
        arq = self._arquivo(ident)
        if not arq or not arq.is_file():
            return False
        with self._trava:
            arq.unlink()
        return True
