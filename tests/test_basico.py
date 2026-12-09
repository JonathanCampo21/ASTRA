import hashlib
from pathlib import Path

import pytest

from astra import ferramentas as F
from astra.coletor import Coletor, Documento, Registro
from astra.config import Config
from astra.humor import heuristica
from astra.memoria import Memoria
from astra.models import PERFIS, perfil_por_vram, resolver_perfil
from astra.persona import Persona
from astra.textos import dividir_em_trechos


def fake_embed(textos):
    # vetor determinístico por bag-of-words (sem precisar do Ollama)
    out = []
    for t in textos:
        v = [0.0] * 64
        for w in t.lower().split():
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 64] += 1
        out.append(v)
    return out


def test_trechos():
    texto = ("Frase número um. " * 200).strip()
    tr = dividir_em_trechos(texto, 300, 50)
    assert len(tr) > 5
    assert all(len(t) <= 300 for t in tr)
    assert dividir_em_trechos("", 300, 50) == []


@pytest.mark.parametrize("vram,esperado", [(None, "cpu"), (2, "cpu"), (4, "4gb"), (7.8, "8gb"),
                                            (11.9, "12gb"), (24, "24gb"), (80, "24gb")])
def test_perfil_por_vram(vram, esperado):
    assert perfil_por_vram(vram).nome == esperado


def test_resolver_perfil_invalido():
    with pytest.raises(ValueError):
        resolver_perfil("999gb")


def test_config_e_modelo_forcado(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text("perfil: 8gb\nmodelo_chat: llama3.1:8b\ncoleta:\n  timeout: 5\n", encoding="utf-8")
    c = Config.carregar(p)
    assert c.modelo_chat == "llama3.1:8b"
    assert c["coleta"]["timeout"] == 5
    assert c["coleta"]["resultados_por_tema"] == 8  # padrão mesclado
    c2 = Config({"perfil": "8gb"}, p)
    assert c2.modelo_chat == PERFIS["8gb"].modelo_chat


def test_calcular():
    assert F.calcular_expr("2^10 + sqrt(81) * 3") == 1051
    assert F.calcular_expr("1,5 * 2") == 3
    with pytest.raises(ValueError):
        F.calcular_expr("__import__('os').system('ls')")


def test_humor_heuristica():
    assert heuristica("isso não funciona de novo?!! que raiva").humor == "irritado"
    assert heuristica("kkkk que engraçado").humor == "brincalhao"
    assert heuristica("qual a cotação do dólar hoje?").precisa_informacao_atual
    assert heuristica("explique passo a passo como funciona um transformer").complexidade == "complexa"


def test_memoria(tmp_path):
    m = Memoria(tmp_path / "mem", fake_embed, 300, 50)
    doc = Documento("https://ex.com/a", "Saturno", "Saturno tem anéis feitos de gelo e rocha. " * 20,
                    "astronomia", "2026-01-01T00:00:00")
    doc2 = Documento("https://ex.com/b", "Python", "Python é uma linguagem de programação. " * 20,
                     "programacao", "2026-01-01T00:00:00")
    assert m.adicionar(doc) > 0 and m.adicionar(doc2) > 0
    r = m.buscar("anéis de Saturno gelo", k=2)
    assert r and r[0].url == "https://ex.com/a"
    total = m.total()
    m.adicionar(doc)  # upsert não duplica
    assert m.total() == total


def test_registro_e_bloqueio(tmp_path):
    reg = Registro(tmp_path / "r.db")
    c = Coletor({"dominios_bloqueados": ["facebook.com"], "respeitar_robots_txt": False}, reg, tmp_path / "b",
                log=lambda s: None)
    assert c.dominio_bloqueado("https://m.facebook.com/x")
    assert not c.dominio_bloqueado("https://notfacebook.com/x")
    d = Documento("https://ex.com", "t", "texto", "tema", "2026-01-01")
    reg.salvar(d, 3)
    assert reg.ja_tem_url("https://ex.com")
    assert reg.estatisticas()["trechos"] == 3


def test_persona(tmp_path):
    p = Persona(tmp_path / "p.json", "ASTRA", "Você é ASTRA.", "português")
    p.lembrar("O usuário se chama Jonathan")
    p2 = Persona(tmp_path / "p.json", "ASTRA", "Você é ASTRA.", "português")
    assert "Jonathan" in p2.prompt_sistema()
    assert p2.esquecer("jonathan") == 1


def test_esquemas_ferramentas():
    cfg = {"ferramentas": {"permitir_codigo": False, "desligadas": ["ler_pagina"]}}
    nomes = {e["function"]["name"] for e in F.esquemas_ativos(cfg)}
    assert "calcular" in nomes and "ler_pagina" not in nomes and "executar_python" not in nomes
    calc = next(e for e in F.esquemas_ativos(cfg) if e["function"]["name"] == "calcular")
    assert calc["function"]["parameters"]["required"] == ["expressao"]


def test_plugin_carrega():
    raiz = Path(__file__).resolve().parent.parent
    assert "exemplo_cotacao" in F.carregar_plugins(raiz / "plugins")
    assert "cotacao" in F.REGISTRO


def test_arquivo_fora_da_pasta(tmp_path):
    class Ctx:
        pasta_trabalho = tmp_path
    F.escrever_arquivo(Ctx, "nota.txt", "oi")
    assert F.ler_arquivo(Ctx, "nota.txt") == "oi"
    with pytest.raises(PermissionError):
        F.ler_arquivo(Ctx, "../../etc/passwd")


def test_extracao_html(tmp_path, monkeypatch):
    import trafilatura
    par = "<p>" + "Saturno é o sexto planeta e tem anéis de gelo e rocha, observados desde Galileu. " * 8 + "</p>"
    html = f"<html><head><title>Saturno</title></head><body><nav>menu</nav><article>{par}</article></body></html>"
    monkeypatch.setattr(trafilatura, "fetch_url", lambda url, config=None: html)
    c = Coletor({"respeitar_robots_txt": False, "pausa_entre_requisicoes": 0, "tamanho_minimo_texto": 200,
                 "dominios_bloqueados": []}, Registro(tmp_path / "r.db"), tmp_path / "b", log=lambda s: None)
    docs = c.coletar_urls([{"url": "https://ex.com/saturno"}], "astro")
    assert len(docs) == 1 and docs[0].titulo == "Saturno" and "menu" not in docs[0].texto
    assert list((tmp_path / "b").glob("*.jsonl"))
