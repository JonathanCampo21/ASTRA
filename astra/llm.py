"""Conexão com o Ollama (chat, embeddings, JSON estruturado)."""
from __future__ import annotations

import itertools
import json
from dataclasses import dataclass, field
from typing import Any, Callable


class OllamaIndisponivel(RuntimeError):
    pass


@dataclass
class Resposta:
    texto: str = ""
    pensamento: str = ""
    chamadas: list[dict] = field(default_factory=list)  # [{"nome":..., "argumentos":{...}}]


class LLM:
    def __init__(self, host: str, modelo: str, modelo_embeddings: str,
                 temperatura: float = 0.4, contexto: int = 8192):
        import ollama

        self.cliente = ollama.Client(host=host)
        self.modelo = modelo
        self.modelo_embeddings = modelo_embeddings
        self.opcoes = {"temperature": temperatura, "num_ctx": contexto}

    # ---------- saúde ----------
    def modelos_instalados(self) -> list[str]:
        try:
            r = self.cliente.list()
        except Exception as e:
            raise OllamaIndisponivel(
                "Não consegui falar com o Ollama. Ele está instalado e aberto? "
                "(Windows: abra o app Ollama; Linux: `ollama serve`)") from e
        return [m.model for m in r.models]

    def baixar_modelo(self, nome: str, progresso: Callable[[str], None] = print) -> None:
        ultimo = ""
        for p in self.cliente.pull(nome, stream=True):
            status = p.status or ""
            if status.startswith("pulling ") and p.total:
                status = "baixando"  # o nome técnico do pedaço ("pulling 3e4cb...") não ajuda ninguém
            if p.total and p.completed:
                status += f" {p.completed / 1e9:.2f} de {p.total / 1e9:.2f} GB ({p.completed * 100 // p.total}%)"
            if status != ultimo:
                progresso(status)
                ultimo = status

    # ---------- embeddings ----------
    def embeddings(self, textos: list[str]) -> list[list[float]]:
        if not textos:
            return []
        saida: list[list[float]] = []
        for i in range(0, len(textos), 32):
            r = self.cliente.embed(model=self.modelo_embeddings, input=textos[i:i + 32])
            saida.extend(r.embeddings)
        return saida

    # ---------- chat ----------
    def conversar(self, mensagens: list[dict], ferramentas: list | None = None,
                  pensar: bool = False, ao_escrever: Callable[[str], None] | None = None,
                  ao_pensar: Callable[[str], None] | None = None) -> Resposta:
        """Envia mensagens ao modelo em streaming. Retorna texto, raciocínio e chamadas de ferramenta."""
        resp = Resposta()
        kwargs: dict[str, Any] = dict(model=self.modelo, messages=mensagens,
                                      options=self.opcoes, stream=True)
        if ferramentas:
            kwargs["tools"] = ferramentas
        if pensar is not None:
            kwargs["think"] = pensar
        # Em streaming, o Ollama só responde (ou recusa) quando a leitura começa.
        # Modelos sem suporte a "think" ou a ferramentas recusam o pedido logo de
        # cara: nesse caso tiramos o recurso e tentamos de novo.
        while True:
            try:
                fluxo = iter(self.cliente.chat(**kwargs))
                primeira = next(fluxo, None)
                break
            except Exception as e:
                erro = str(e).lower()
                if "think" in erro and "think" in kwargs:
                    kwargs.pop("think")
                elif "tool" in erro and "tools" in kwargs:
                    kwargs.pop("tools")
                else:
                    raise
        if primeira is None:
            return resp
        for parte in itertools.chain([primeira], fluxo):
            m = parte.message
            if getattr(m, "thinking", None):
                resp.pensamento += m.thinking
                if ao_pensar:
                    ao_pensar(m.thinking)
            if m.content:
                resp.texto += m.content
                if ao_escrever:
                    ao_escrever(m.content)
            for tc in (m.tool_calls or []):
                resp.chamadas.append({"nome": tc.function.name,
                                      "argumentos": dict(tc.function.arguments or {})})
        return resp

    def json(self, instrucao: str, texto: str, esquema: dict | None = None,
             temperatura: float = 0.1) -> Any:
        """Pede ao modelo uma resposta em JSON (para classificar, extrair etc.)."""
        kwargs: dict[str, Any] = dict(
            model=self.modelo,
            messages=[{"role": "system", "content": instrucao},
                      {"role": "user", "content": texto}],
            format=esquema or "json",
            options={**self.opcoes, "temperature": temperatura},
            think=False,
        )
        try:
            r = self.cliente.chat(**kwargs)
        except Exception as e:
            if "think" not in str(e).lower():
                raise
            kwargs.pop("think")
            r = self.cliente.chat(**kwargs)
        return json.loads(r.message.content)
