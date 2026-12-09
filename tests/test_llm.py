"""Testa o LLM com um cliente Ollama falso que se comporta como o real em streaming."""
from types import SimpleNamespace

import pytest

from astra.llm import LLM
from astra.persona import Persona


class ClienteFalso:
    """Como o cliente real: com stream=True o erro só aparece quando a leitura começa."""

    def __init__(self, recusa=()):
        self.recusa = set(recusa)
        self.pedidos = []

    def chat(self, **kw):
        self.pedidos.append(kw)

        def gerador():
            if "think" in self.recusa and kw.get("think"):
                raise Exception('"llama3.1:8b" does not support thinking')
            if "tools" in self.recusa and kw.get("tools"):
                raise Exception('registry.ollama.ai/library/gemma3:12b does not support tools')
            for pedaco in ("Olá", ", tudo bem?"):
                yield SimpleNamespace(message=SimpleNamespace(content=pedaco, thinking=None, tool_calls=None))
        return gerador()


def _llm(cliente):
    llm = LLM.__new__(LLM)
    llm.cliente, llm.modelo, llm.opcoes = cliente, "x", {}
    return llm


def test_modelo_sem_raciocinio():
    c = ClienteFalso(recusa={"think"})
    escrito = []
    r = _llm(c).conversar([{"role": "user", "content": "oi"}], pensar=True, ao_escrever=escrito.append)
    assert r.texto == "Olá, tudo bem?" and "".join(escrito) == r.texto
    assert "think" not in c.pedidos[-1]


def test_modelo_sem_ferramentas():
    c = ClienteFalso(recusa={"tools"})
    r = _llm(c).conversar([{"role": "user", "content": "oi"}], ferramentas=[{"type": "function"}])
    assert r.texto == "Olá, tudo bem?" and "tools" not in c.pedidos[-1]


def test_outros_erros_aparecem():
    class Quebrado:
        def chat(self, **kw):
            def g():
                raise Exception("model 'qwen3:8b' not found")
                yield
            return g()
    with pytest.raises(Exception, match="not found"):
        _llm(Quebrado()).conversar([{"role": "user", "content": "oi"}])


def test_nao_duplica_fatos(tmp_path):
    p = Persona(tmp_path / "p.json", "ASTRA", "Você é ASTRA.", "português")
    p.lembrar("Gosta de astronomia")
    p.lembrar("Gosta de astronomia")
    p.lembrar("gosta de astronomia ")
    assert len(p.dados["usuario"]["fatos"]) == 1
