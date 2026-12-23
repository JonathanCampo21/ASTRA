"""Servidor web: conversa em streaming, acervo pela API e senha. Usa um LLM falso (sem Ollama)."""
import json

import pytest
from fastapi.testclient import TestClient

from astra.agente import Astra
from astra.config import Config
from astra.llm import Resposta
from astra.servidor import criar_app, rodar
from tests.test_basico import fake_embed


class LLMFalso:
    modelo = "falso"

    def __init__(self):
        self.chamadas = 0
        self.falhar = False

    def embeddings(self, textos):
        return fake_embed(textos)

    def json(self, instrucao, texto, esquema=None, temperatura=0.1):
        return {"humor": "alegre", "intensidade": 0.8, "intencao": "pergunta_factual",
                "complexidade": "simples", "precisa_informacao_atual": False}

    def conversar(self, msgs, ferramentas=None, pensar=False, ao_escrever=None, ao_pensar=None, ao_corrigir=None):
        if self.falhar:
            raise RuntimeError("model 'qwen3:8b' not found")
        self.ultimas_mensagens = list(msgs)
        self.chamadas += 1
        if self.chamadas == 1:
            return Resposta(chamadas=[{"nome": "listar_acervo", "argumentos": {}}])
        self.chamadas = 0
        for pedaco in ("Você tem ", "um contrato [1]."):
            ao_escrever and ao_escrever(pedaco)
        return Resposta(texto="Você tem um contrato [1].")


def montar(tmp_path, extra=""):
    (tmp_path / "config.yaml").write_text(f"perfil: cpu\n{extra}", encoding="utf-8")
    a = Astra(Config.carregar(tmp_path / "config.yaml"), log=lambda s: None)
    a.llm = LLMFalso()
    a.memoria.embedder = a.acervo.memoria.embedder = a.llm.embeddings
    return a, TestClient(criar_app(a))


def eventos(resp):
    return [json.loads(l) for l in resp.text.splitlines() if l.strip()]


def test_pagina_e_estado(tmp_path):
    a, c = montar(tmp_path)
    r = c.get("/")
    assert r.status_code == 200 and 'id="raiz"' in r.text
    # a interface em React já vem montada (build do frontend/ em astra/web/assets)
    import re
    scripts = re.findall(r'src="(/web/assets/[^"]+\.js)"', r.text)
    assert scripts and all(c.get(s).status_code == 200 for s in scripts)
    e = c.get("/api/estado").json()
    assert e["modelo"] == "falso" and e["acervo_arquivos"] == 0


def test_conversa_em_streaming_usa_acervo(tmp_path):
    a, c = montar(tmp_path, "conversa:\n  resposta_rapida: false\n")  # com a leitura de humor pelo modelo
    up = c.post("/api/acervo", files=[("arquivos", ("contrato galpão.md", "Contrato do galpão: aluguel de 5 mil por mês. " * 5))])
    assert up.json() == {"salvos": ["contrato galpão.md"], "erros": []}

    ev = eventos(c.post("/api/conversa", json={"mensagem": "Contrato do galpão: aluguel por mês"}))
    assert ev[0]["tipo"] == "conversa"
    ident = ev[0]["conversa"]
    ev = [{k: v for k, v in e.items() if k != "conversa"} for e in ev[1:]]
    tipos = [e["tipo"] for e in ev]
    assert tipos[0] == "leitura" and ev[0]["humor"] == "alegre"
    assert {"tipo": "ferramenta", "nome": "listar_acervo", "argumentos": {}} in ev
    assert "".join(e["texto"] for e in ev if e["tipo"] == "texto") == "Você tem um contrato [1]."
    fim = ev[-1]
    assert fim["tipo"] == "fim" and fim["ferramentas"] == ["listar_acervo"]
    assert fim["fontes"][0]["acervo"] and fim["fontes"][0]["caminho"] == "contrato galpão.md"
    salva = c.get(f"/api/conversas/{ident}").json()
    assert [m["role"] for m in salva["mensagens"]] == ["user", "assistant"]
    assert salva["titulo"] == "Contrato do galpão: aluguel por mês"


def test_cada_aparelho_tem_sua_conversa(tmp_path):
    a, c = montar(tmp_path)
    pc = eventos(c.post("/api/conversa", json={"mensagem": "Pergunta do PC"}))[0]["conversa"]
    cel = eventos(c.post("/api/conversa", json={"mensagem": "Pergunta do celular"}))[0]["conversa"]
    assert pc != cel
    eventos(c.post("/api/conversa", json={"mensagem": "Continuação no PC", "conversa": pc}))
    lista = c.get("/api/conversas").json()
    assert [x["titulo"] for x in lista] == ["Pergunta do PC", "Pergunta do celular"]  # a mais recente primeiro
    assert lista[0]["mensagens"] == 4 and lista[1]["mensagens"] == 2
    # o histórico que vai para o modelo é só o da conversa dele
    conteudos = [m.get("content") for m in a.llm.ultimas_mensagens]
    assert "Pergunta do PC" in conteudos and "Pergunta do celular" not in conteudos
    assert c.patch(f"/api/conversas/{cel}", json={"titulo": "Celular"}).json()["titulo"] == "Celular"
    assert c.delete(f"/api/conversas/{cel}").status_code == 200
    assert [x["id"] for x in c.get("/api/conversas").json()] == [pc]
    assert c.get("/api/conversas/../../config").status_code == 404


def test_erro_vira_evento(tmp_path):
    a, c = montar(tmp_path)
    a.llm.falhar = True
    ev = eventos(c.post("/api/conversa", json={"mensagem": "oi"}))
    assert ev[-1]["tipo"] == "erro" and "python -m astra instalar" in ev[-1]["erro"]
    assert c.post("/api/conversa", json={"mensagem": "  "}).status_code == 400


def test_acervo_pela_api(tmp_path):
    a, c = montar(tmp_path)
    r = c.post("/api/acervo", files=[("arquivos", ("notas.txt", b"Senha do wifi da loja: astra2026")),
                                       ("arquivos", ("virus.exe", b"MZ"))])
    assert r.json()["salvos"] == ["notas.txt"] and "virus.exe" in r.json()["erros"][0]
    assert c.get("/api/acervo").json()[0]["indexado"]
    assert "astra2026" in c.get("/api/acervo/buscar", params={"q": "wifi loja"}).json()[0]["texto"]
    assert c.get("/api/acervo/arquivo", params={"caminho": "notas.txt"}).content.startswith(b"Senha do wifi")
    assert c.get("/api/acervo/arquivo", params={"caminho": "../config.yaml"}).status_code == 403
    assert c.delete("/api/acervo", params={"caminho": "../config.yaml"}).status_code == 403
    assert c.delete("/api/acervo", params={"caminho": "notas.txt"}).json() == {"ok": True}
    assert c.get("/api/acervo").json() == []


def test_sincronizar_pela_api(tmp_path):
    a, c = montar(tmp_path)
    (a.acervo.pasta / "manual.md").write_text("Manual da máquina de corte CNC. " * 5, encoding="utf-8")
    assert c.get("/api/estado").json()["acervo_pendentes"] == 1
    assert c.post("/api/acervo/sincronizar").json()["iniciado"]
    import time
    for _ in range(50):
        e = c.get("/api/estado").json()
        if not e["sincronizando"]:
            break
        time.sleep(0.05)
    assert e["acervo_pendentes"] == 0 and e["acervo_trechos"] > 0


def test_senha(tmp_path):
    a, c = montar(tmp_path, "servidor:\n  senha: segredo\n")
    assert c.get("/").status_code == 200
    assert c.get("/api/info").json()["precisa_senha"]
    assert c.get("/api/estado").status_code == 401
    assert c.get("/api/estado", headers={"x-astra-senha": "errada"}).status_code == 401
    assert c.get("/api/estado", headers={"x-astra-senha": "segredo"}).status_code == 200
    assert c.get("/api/acervo", params={"senha": "segredo"}).status_code == 200


def test_senha_com_acento(tmp_path):
    a, c = montar(tmp_path, 'servidor:\n  senha: "coração"\n')
    assert c.get("/api/estado", params={"senha": "coracao"}).status_code == 401
    assert c.get("/api/estado", params={"senha": "coração"}).status_code == 200
    assert c.get("/api/estado", headers={"x-astra-senha": "cora%C3%A7%C3%A3o"}).status_code == 200


def test_rede_sem_senha_recusa(tmp_path):
    a, _ = montar(tmp_path)
    with pytest.raises(SystemExit, match="senha"):
        rodar(a, host="0.0.0.0", abrir=False)


def test_arquivos_da_tela_nao_ficam_presos_no_cache(tmp_path):
    a, c = montar(tmp_path)
    r = c.get("/web/icones/icone-192.png")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"


def test_so_aparecem_as_fontes_citadas():
    from types import SimpleNamespace as T
    from astra.servidor import fontes_citadas
    trechos = [T(titulo=f"f{i}", url=f"https://site/{i}", distancia=.3) for i in range(1, 4)]
    assert fontes_citadas("Tudo bem por aqui!", trechos) == []
    assert [f["titulo"] for f in fontes_citadas("Isso é assim [3] e também [1].", trechos)] == ["f1", "f3"]
    assert fontes_citadas("Veja [link](https://x.com) [2](https://y)", trechos) == []
