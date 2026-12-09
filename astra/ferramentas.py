"""Ferramentas que a ASTRA pode usar sozinha (function calling do Ollama).

Para criar uma ferramenta nova, coloque um arquivo .py na pasta `plugins/` com:

    from astra.ferramentas import ferramenta

    @ferramenta("Descrição do que a ferramenta faz", cidade="Nome da cidade")
    def clima(ctx, cidade: str) -> str:
        return "..."

O primeiro argumento (`ctx`) dá acesso a memória, persona, coletor e config.
"""
from __future__ import annotations

import ast
import importlib.util
import inspect
import math
import operator
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

TIPOS = {str: "string", int: "integer", float: "number", bool: "boolean"}


@dataclass
class Ferramenta:
    nome: str
    descricao: str
    funcao: Callable
    params: dict[str, str]
    perigosa: bool = False

    def esquema(self) -> dict:
        sig = inspect.signature(self.funcao)
        props, obrig = {}, []
        for nome, p in list(sig.parameters.items())[1:]:  # pula ctx
            tipo = TIPOS.get(p.annotation if not isinstance(p.annotation, str) else
                             {"str": str, "int": int, "float": float, "bool": bool}.get(p.annotation, str), "string")
            props[nome] = {"type": tipo, "description": self.params.get(nome, nome)}
            if p.default is inspect.Parameter.empty:
                obrig.append(nome)
        return {"type": "function", "function": {
            "name": self.nome, "description": self.descricao,
            "parameters": {"type": "object", "properties": props, "required": obrig}}}


REGISTRO: dict[str, Ferramenta] = {}


def ferramenta(descricao: str, nome: str | None = None, perigosa: bool = False, **params: str):
    def deco(fn: Callable) -> Callable:
        n = nome or fn.__name__
        REGISTRO[n] = Ferramenta(n, descricao, fn, params, perigosa)
        return fn
    return deco


def carregar_plugins(pasta: Path) -> list[str]:
    carregados = []
    if not pasta.exists():
        return carregados
    for arq in sorted(pasta.glob("*.py")):
        if arq.name.startswith("_"):
            continue
        spec = importlib.util.spec_from_file_location(f"astra_plugin_{arq.stem}", arq)
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            carregados.append(arq.stem)
    return carregados


def executar(ctx: Any, nome: str, argumentos: dict) -> str:
    f = REGISTRO.get(nome)
    if not f:
        return f"Ferramenta '{nome}' não existe."
    try:
        r = f.funcao(ctx, **argumentos)
    except TypeError as e:
        return f"Argumentos inválidos para {nome}: {e}"
    except Exception as e:
        return f"Erro ao executar {nome}: {e}"
    texto = r if isinstance(r, str) else str(r)
    return texto[:6000]


# ===================== ferramentas embutidas =====================

@ferramenta("Pesquisa na internet e retorna títulos, links e resumos. Use para fatos recentes ou que você não sabe.",
            consulta="O que pesquisar")
def buscar_web(ctx, consulta: str) -> str:
    from ddgs import DDGS
    with DDGS() as d:
        res = d.text(consulta, region=ctx.cfg["coleta"].get("regiao", "br-pt"), max_results=6) or []
    if not res:
        return "Nenhum resultado."
    return "\n\n".join(f"- {r.get('title')}\n  {r.get('href')}\n  {r.get('body')}" for r in res)


@ferramenta("Abre uma página da web e retorna o texto principal dela.", url="Endereço completo (https://...)")
def ler_pagina(ctx, url: str) -> str:
    doc = ctx.coletor.baixar(url, tema="consulta")
    if not doc:
        return "Não consegui extrair texto dessa página."
    return f"{doc.titulo}\n\n{doc.texto[:5000]}"


@ferramenta("Pesquisa um assunto na internet e GUARDA na memória de longo prazo para usar depois.",
            tema="Assunto para estudar")
def aprender_sobre(ctx, tema: str) -> str:
    docs = ctx.coletor.coletar_tema(tema, maximo=5)
    n = sum(ctx.indexar(d) for d in docs)
    return f"Estudei {len(docs)} páginas sobre '{tema}' ({n} trechos guardados)."


@ferramenta("Procura na memória de longo prazo (o que você já aprendeu da internet e documentos).",
            pergunta="O que procurar")
def consultar_memoria(ctx, pergunta: str) -> str:
    from astra.memoria import formatar_contexto
    trechos = ctx.memoria.buscar(pergunta, k=5)
    return formatar_contexto(trechos) or "Nada relevante na memória."


@ferramenta("Procura nos documentos do ACERVO do usuário (PDFs, planilhas, textos, anotações que ele guardou). "
            "Use para perguntas sobre os arquivos, projetos, clientes ou anotações dele.",
            pergunta="O que procurar")
def buscar_acervo(ctx, pergunta: str) -> str:
    from astra.memoria import formatar_contexto
    trechos = ctx.acervo.buscar(pergunta, k=6)
    return formatar_contexto(trechos) or "Nada relevante no acervo."


@ferramenta("Lista os arquivos guardados no acervo do usuário.")
def listar_acervo(ctx) -> str:
    itens = ctx.acervo.listar()
    if not itens:
        return "O acervo está vazio."
    return "\n".join(f"- {i['caminho']} ({i['tamanho'] // 1024 or 1} KB, {i['trechos']} trechos)" for i in itens[:200])


@ferramenta("Guarda uma anotação no acervo do usuário (vira um arquivo .md em notas/ e pode ser buscada depois). "
            "Use quando o usuário pedir para guardar, registrar ou anotar uma informação.",
            titulo="Título curto da anotação", conteudo="Texto da anotação (Markdown)")
def guardar_no_acervo(ctx, titulo: str, conteudo: str) -> str:
    texto = f"# {titulo}\n\n_Anotado em {datetime.now():%d/%m/%Y %H:%M}_\n\n{conteudo}\n"
    p = ctx.acervo.guardar(f"{titulo[:80]}.md", texto.encode("utf-8"), subpasta="notas")
    return f"Guardado no acervo: notas/{p.name}"


@ferramenta("Guarda um fato importante e duradouro sobre o usuário (nome, gostos, projetos, preferências).",
            fato="O fato, em uma frase")
def lembrar(ctx, fato: str) -> str:
    return ctx.persona.lembrar(fato)


@ferramenta("Retorna a data e hora atuais do computador.")
def data_hora(ctx) -> str:
    dias = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
    agora = datetime.now()
    return f"{dias[agora.weekday()]}, {agora:%d/%m/%Y %H:%M}"


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv,
        ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCS = {k: getattr(math, k) for k in ("sqrt", "sin", "cos", "tan", "log", "log10", "exp", "floor", "ceil",
                                         "factorial", "radians", "degrees")}
_FUNCS.update({"abs": abs, "round": round, "min": min, "max": max})
_CONST = {"pi": math.pi, "e": math.e}


def calcular_expr(expr: str) -> float:
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            if isinstance(n.op, ast.Pow) and abs(ev(n.right)) > 1000:
                raise ValueError("expoente grande demais")
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Name) and n.id in _CONST:
            return _CONST[n.id]
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS:
            return _FUNCS[n.func.id](*[ev(a) for a in n.args])
        raise ValueError("expressão não permitida")
    return ev(ast.parse(expr.replace("^", "**").replace(",", "."), mode="eval"))


@ferramenta("Calcula uma expressão matemática com precisão (ex.: '2^10 + sqrt(81) * 3').",
            expressao="A expressão")
def calcular(ctx, expressao: str) -> str:
    return str(calcular_expr(expressao))


def _dentro_da_pasta(ctx, caminho: str) -> Path:
    base = ctx.pasta_trabalho.resolve()
    p = (base / caminho).resolve()
    if base != p and base not in p.parents:
        raise PermissionError("Só posso acessar arquivos dentro da pasta de trabalho.")
    return p


@ferramenta("Lista ou lê arquivos de texto da pasta de trabalho do usuário.",
            caminho="Caminho relativo do arquivo ou pasta ('.' para listar tudo)")
def ler_arquivo(ctx, caminho: str = ".") -> str:
    p = _dentro_da_pasta(ctx, caminho)
    if p.is_dir():
        return "\n".join(sorted(str(x.relative_to(p)) for x in p.rglob("*") if x.is_file())[:200]) or "(vazia)"
    return p.read_text(encoding="utf-8", errors="ignore")[:6000]


@ferramenta("Salva um texto num arquivo da pasta de trabalho (cria ou substitui).",
            caminho="Caminho relativo do arquivo", conteudo="Texto a salvar")
def escrever_arquivo(ctx, caminho: str, conteudo: str) -> str:
    p = _dentro_da_pasta(ctx, caminho)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(conteudo, encoding="utf-8")
    return f"Arquivo salvo: {p.name}"


@ferramenta("Executa código Python e retorna a saída (para cálculos complexos, análise de dados, gráficos). "
            "Use print() para mostrar resultados.", perigosa=True, codigo="Código Python")
def executar_python(ctx, codigo: str) -> str:
    if not ctx.cfg["ferramentas"].get("permitir_codigo"):
        return "Execução de código está desligada (ferramentas.permitir_codigo no config.yaml)."
    r = subprocess.run([sys.executable, "-I", "-c", codigo], capture_output=True, text=True,
                       timeout=30, cwd=str(ctx.pasta_trabalho))
    return (r.stdout + ("\n[erro]\n" + r.stderr if r.returncode else ""))[-4000:] or "(sem saída)"


def esquemas_ativos(cfg: dict) -> list[dict]:
    desligadas = set(cfg["ferramentas"].get("desligadas", []))
    permitir_codigo = cfg["ferramentas"].get("permitir_codigo", False)
    return [f.esquema() for f in REGISTRO.values()
            if f.nome not in desligadas and (not f.perigosa or permitir_codigo)]
