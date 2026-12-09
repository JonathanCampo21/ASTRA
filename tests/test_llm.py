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


def test_instalar_continua_quando_a_internet_cai(monkeypatch):
    from astra import cli

    class Falso:
        tentativas = 0

        def baixar_modelo(self, nome, progresso=print):
            Falso.tentativas += 1
            if Falso.tentativas < 3:
                raise Exception("max retries exceeded: An existing connection was forcibly closed (status code: -1)")
            progresso("baixando 2.50 de 2.50 GB (100%)")

    monkeypatch.setattr(cli.time, "sleep", lambda s: None)
    assert cli._baixar_com_paciencia(Falso(), "qwen3:4b") is True
    assert Falso.tentativas == 3


def test_instalar_desiste_depois_de_muitas_falhas(monkeypatch):
    from astra import cli

    class SemInternet:
        def baixar_modelo(self, nome, progresso=print):
            raise Exception("sem rede")

    monkeypatch.setattr(cli.time, "sleep", lambda s: None)
    assert cli._baixar_com_paciencia(SemInternet(), "qwen3:4b", tentativas=3) is False


def test_progresso_legivel():
    class Parte:
        def __init__(self, status, total=None, completed=None):
            self.status, self.total, self.completed = status, total, completed

    class Cliente:
        def pull(self, nome, stream=True):
            return [Parte("pulling manifest"), Parte("pulling 3e4cb1417446", 2_500_000_000, 1_250_000_000), Parte("success")]

    llm = LLM.__new__(LLM)
    llm.cliente = Cliente()
    vistos = []
    llm.baixar_modelo("qwen3:4b", progresso=vistos.append)
    assert vistos == ["pulling manifest", "baixando 1.25 de 2.50 GB (50%)", "success"]
