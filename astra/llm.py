"""Conexão com o Ollama (chat, embeddings, JSON estruturado)."""
from __future__ import annotations

import itertools
import json
from dataclasses import dataclass, field
from typing import Any, Callable


def tem_modelo(instalados: list[str], nome: str) -> bool:
    """'qwen3:8b' está em ['qwen3:8b', ...]? Sem etiqueta, vale a ':latest'."""
    return any(i == nome or i == f"{nome}:latest" for i in instalados)


class OllamaIndisponivel(RuntimeError):
    pass


@dataclass
class Resposta:
    texto: str = ""
    pensamento: str = ""
    chamadas: list[dict] = field(default_factory=list)  # [{"nome":..., "argumentos":{...}}]


class FiltroPensamento:
    """Separa o "rascunho" do modelo (<think>...</think>) da resposta, durante o streaming.

    Alguns modelos (ex.: as versões "thinking" do Qwen3) pensam sempre, mesmo quando pedimos
    para não pensar, e às vezes o <think> de abertura nem aparece: só o </think> no fim do
    rascunho. Este filtro só libera texto quando tem certeza de que é resposta.
    """

    ABRE, FECHA = "<think>", "</think>"

    def __init__(self):
        self.bruto = ""
        self.texto_emitido = ""
        self.pensamento_emitido = ""
        self.vazou = False      # mostrou rascunho como se fosse resposta (sem <think> de abertura)
        self.tinha_rascunho = False

    def _partes(self) -> tuple[str, str]:
        b = self.bruto
        if self.FECHA in b:
            antes, _, depois = b.rpartition(self.FECHA)
            return antes.replace(self.ABRE, "").strip(), depois.lstrip()
        inicio = b.lstrip()
        if inicio.startswith(self.ABRE):
            return inicio[len(self.ABRE):].lstrip(), ""
        if not inicio or self.ABRE.startswith(inicio):  # pode ser o começo de um "<think>"
            return "", ""
        return "", b

    def adicionar(self, pedaco: str) -> tuple[str, str]:
        """Recebe um pedaço do modelo; devolve (novo_pensamento, novo_texto) para mostrar."""
        self.bruto += pedaco
        pensamento, texto = self._partes()
        if pensamento:
            self.tinha_rascunho = True
        if self.texto_emitido and not texto.startswith(self.texto_emitido):
            self.vazou = True  # o que já foi mostrado era rascunho; quem chamou precisa corrigir a tela
        novo_p = pensamento[len(self.pensamento_emitido):] if pensamento.startswith(self.pensamento_emitido) else ""
        novo_t = texto[len(self.texto_emitido):] if texto.startswith(self.texto_emitido) else ""
        self.pensamento_emitido, self.texto_emitido = pensamento, texto
        return novo_p, novo_t

    def final(self) -> tuple[str, str]:
        pensamento, texto = self._partes()
        if not pensamento and not texto and self.bruto.strip():
            texto = self.bruto.strip()  # só abriu <think> e nunca fechou: melhor mostrar do que sumir
        return pensamento, texto.strip()


class LLM:
    manter: str | int = "30m"

    def __init__(self, host: str, modelo: str, modelo_embeddings: str,
                 temperatura: float = 0.4, contexto: int = 8192, manter: str | int = "30m"):
        import ollama

        self.cliente = ollama.Client(host=host)
        self.modelo = modelo
        self.modelo_embeddings = modelo_embeddings
        self.manter = manter  # tempo que o modelo fica na memória depois de responder (abrir de novo demora)
        self.opcoes = {"temperature": temperatura, "num_ctx": contexto}
        # vira True quando o modelo pensa mesmo sem pedir: aí pedimos "think" sempre,
        # para o Ollama separar o raciocínio da resposta direito
        self.sempre_pensa = False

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

    def aquecer(self) -> None:
        """Deixa o modelo carregado antes da primeira pergunta (mensagens vazias só carregam)."""
        self.cliente.chat(model=self.modelo, messages=[], options=self.opcoes, keep_alive=self.manter)
        self.embeddings(["oi"])

    # ---------- embeddings ----------
    def embeddings(self, textos: list[str]) -> list[list[float]]:
        if not textos:
            return []
        saida: list[list[float]] = []
        for i in range(0, len(textos), 32):
            r = self.cliente.embed(model=self.modelo_embeddings, input=textos[i:i + 32],
                                   keep_alive=self.manter)
            saida.extend(r.embeddings)
        return saida

    # ---------- chat ----------
    def conversar(self, mensagens: list[dict], ferramentas: list | None = None,
                  pensar: bool = False, ao_escrever: Callable[[str], None] | None = None,
                  ao_pensar: Callable[[str], None] | None = None,
                  ao_corrigir: Callable[[str, str], None] | None = None) -> Resposta:
        """Envia mensagens ao modelo em streaming. Retorna texto, raciocínio e chamadas de ferramenta."""
        resp = Resposta()
        kwargs: dict[str, Any] = dict(model=self.modelo, messages=mensagens,
                                      options=self.opcoes, stream=True, keep_alive=self.manter)
        if ferramentas:
            kwargs["tools"] = ferramentas
        if pensar is not None:
            kwargs["think"] = True if self.sempre_pensa else pensar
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
        filtro = FiltroPensamento()
        avisou = False
        for parte in itertools.chain([primeira], fluxo):
            m = parte.message
            if getattr(m, "thinking", None):
                resp.pensamento += m.thinking
                if ao_pensar:
                    ao_pensar(m.thinking)
            if m.content:
                novo_p, novo_t = filtro.adicionar(m.content)
                if filtro.vazou and not avisou:
                    avisou = True
                    if ao_corrigir:  # a tela mostrou rascunho como resposta: troca pelo certo
                        ao_corrigir(filtro.pensamento_emitido, filtro.texto_emitido)
                else:
                    if novo_p and ao_pensar:
                        ao_pensar(novo_p)
                    if novo_t and ao_escrever:
                        ao_escrever(novo_t)
            for tc in (m.tool_calls or []):
                resp.chamadas.append({"nome": tc.function.name,
                                      "argumentos": dict(tc.function.arguments or {})})
        pensamento, resp.texto = filtro.final()
        if pensamento:
            resp.pensamento = (resp.pensamento + "\n" + pensamento).strip()
        if filtro.tinha_rascunho and not kwargs.get("think"):
            self.sempre_pensa = True  # pensou sem pedirmos: daqui em diante o Ollama separa sozinho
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
            keep_alive=self.manter,
        )
        try:
            r = self.cliente.chat(**kwargs)
        except Exception as e:
            if "think" not in str(e).lower():
                raise
            kwargs.pop("think")
            r = self.cliente.chat(**kwargs)
        return json.loads(r.message.content)
