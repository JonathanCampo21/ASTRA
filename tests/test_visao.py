"""Imagens: conversão, leitura pelo modelo de visão (falso), PDF escaneado, imagem colada no chat
e a trava que impede a ASTRA de dizer que fez algo sem ter feito."""
import base64
import io
import json
from types import SimpleNamespace

import pytest
from PIL import Image

from astra import visao
from astra.acervo import Acervo
from astra.agente import afirma_acao, pede_acao
from astra.ferramentas import converter_imagem
from astra.llm import Resposta
from astra.visao import ModeloVisaoIndisponivel, Visao, para_png
from tests.test_basico import fake_embed
from tests.test_servidor import eventos, montar


def _imagem(fmt="PNG", modo="RGB", tamanho=(40, 30)) -> bytes:
    img = Image.new(modo, tamanho, (10, 120, 200) if modo == "RGB" else (10, 120, 200, 0))
    b = io.BytesIO()
    img.save(b, fmt)
    return b.getvalue()


class VisaoFalsa:
    def __init__(self, pronto=True):
        self.pronto = pronto
        self.lidas = []

    def ler_imagem(self, arq):
        if not self.pronto:
            raise ModeloVisaoIndisponivel("baixando o modelo de visão")
        self.lidas.append(arq.name)
        return "Texto na imagem: Nota fiscal 4521, total R$ 870,00\nDescrição: foto de uma nota fiscal."

    def ler_png(self, png, contexto=""):
        assert png.startswith(b"\x89PNG")
        if not self.pronto:
            raise ModeloVisaoIndisponivel("Estou baixando o modelo de visão.")
        return "Texto na imagem: Boleto da internet, vence 15/12\nDescrição: print de um boleto."

    def ler_paginas_pdf(self, arq, indices):
        return {i: "Texto na imagem: Contrato de locação assinado" for i in indices}


# ------------------------------------------------------------ conversão
@pytest.mark.parametrize("fmt, modo", [("PNG", "RGBA"), ("JPEG", "RGB"), ("WEBP", "RGB"), ("GIF", "P"),
                                       ("BMP", "RGB"), ("TIFF", "RGB")])
def test_converte_qualquer_imagem_para_png(fmt, modo):
    dados = _imagem(fmt, "RGBA" if modo == "RGBA" else "RGB")
    if modo == "P":
        img = Image.new("P", (20, 20)); b = io.BytesIO(); img.save(b, "GIF"); dados = b.getvalue()
    png = para_png(dados)
    img = Image.open(io.BytesIO(png))
    assert img.format == "PNG" and img.mode == "RGB"


def test_foto_grande_e_reduzida():
    png = para_png(_imagem("JPEG", tamanho=(4000, 3000)))
    assert max(Image.open(io.BytesIO(png)).size) == visao.LADO_MAX


def test_heic_do_iphone():
    pillow_heif = pytest.importorskip("pillow_heif")
    img = Image.new("RGB", (32, 32), (200, 50, 50))
    b = io.BytesIO()
    pillow_heif.from_pillow(img).save(b, quality=80)
    assert Image.open(io.BytesIO(para_png(b.getvalue()))).format == "PNG"


def test_pdf_escaneado_vira_imagens(tmp_path):
    arq = tmp_path / "scan.pdf"
    Image.new("RGB", (300, 400), "white").save(arq, "PDF")
    paginas = list(visao.paginas_pdf(arq, [0]))
    assert len(paginas) == 1 and paginas[0][0] == 0 and paginas[0][1].startswith(b"\x89PNG")


# ------------------------------------------------------------ modelo de visão
class ClienteFalso:
    def __init__(self):
        self.pedidos = []

    def chat(self, model, messages, options):
        self.pedidos.append((model, messages))
        return SimpleNamespace(message=SimpleNamespace(content="Texto na imagem: OLÁ\nDescrição: um cartaz."))


def test_visao_manda_a_imagem_para_o_modelo():
    llm = SimpleNamespace(cliente=ClienteFalso(), modelos_instalados=lambda: ["qwen2.5vl:7b"])
    v = Visao(llm, "qwen2.5vl:7b")
    assert "OLÁ" in v.ler_png(para_png(_imagem()))
    modelo, msgs = llm.cliente.pedidos[0]
    assert modelo == "qwen2.5vl:7b" and msgs[0]["images"][0].startswith(b"\x89PNG")


def test_sem_modelo_de_visao_baixa_sozinho():
    baixados = []
    llm = SimpleNamespace(cliente=ClienteFalso(), modelos_instalados=lambda: ["qwen3:8b"],
                          baixar_modelo=lambda nome, progresso=None: baixados.append(nome))
    v = Visao(llm, "qwen2.5vl:7b", log=lambda s: None)
    prontos = []
    v.ao_ficar_pronto.append(lambda: prontos.append(True))
    with pytest.raises(ModeloVisaoIndisponivel):
        v.ler_png(para_png(_imagem()))
    v._baixando and v._baixando.join(5)
    assert baixados == ["qwen2.5vl:7b"] and prontos == [True] and v.instalado()


# ------------------------------------------------------------ acervo
def test_acervo_le_imagens(tmp_path):
    ac = Acervo(tmp_path / "acervo", tmp_path / "idx", fake_embed, visao=VisaoFalsa())
    ac.guardar("nota.jpg", _imagem("JPEG"))
    assert ac.listar()[0]["trechos"] >= 1
    assert "4521" in ac.buscar("nota fiscal 4521", k=1)[0].texto


def test_sem_visao_imagem_nao_e_aceita(tmp_path):
    ac = Acervo(tmp_path / "acervo", tmp_path / "idx", fake_embed)
    with pytest.raises(ValueError):
        ac.guardar("foto.png", _imagem())


def test_imagem_fica_pendente_e_e_lida_depois(tmp_path):
    v = VisaoFalsa(pronto=False)
    ac = Acervo(tmp_path / "acervo", tmp_path / "idx", fake_embed, visao=v)
    ac.guardar("recibo.png", _imagem())
    item = ac.listar()[0]
    assert item["trechos"] == 0 and not item["indexado"] and "baixando" in item["aviso"]
    v.pronto = True
    r = ac.sincronizar(log=lambda s: None)
    assert r.atualizados == 1 and ac.listar()[0]["indexado"]


def test_pdf_escaneado_no_acervo(tmp_path):
    ac = Acervo(tmp_path / "acervo", tmp_path / "idx", fake_embed, visao=VisaoFalsa())
    b = io.BytesIO()
    Image.new("RGB", (200, 200), "white").save(b, "PDF")
    ac.guardar("contrato.pdf", b.getvalue())
    assert "locação" in ac.buscar("contrato de locação", k=1)[0].texto


def test_ferramenta_converte_imagem(tmp_path):
    ac = Acervo(tmp_path / "acervo", tmp_path / "idx", fake_embed, visao=VisaoFalsa())
    (ac.pasta / "foto.webp").write_bytes(_imagem("WEBP"))
    r = converter_imagem(SimpleNamespace(acervo=ac), "foto.webp", "jpg")
    assert "foto.jpg" in r and Image.open(ac.pasta / "foto.jpg").format == "JPEG"
    assert "não suportado" in converter_imagem(SimpleNamespace(acervo=ac), "foto.jpg", "xyz")
    (ac.pasta / "texto.txt").write_text("oi")
    assert "não é uma imagem" in converter_imagem(SimpleNamespace(acervo=ac), "texto.txt", "png")


# ------------------------------------------------------------ imagem colada no chat
def test_imagem_colada_no_chat(tmp_path):
    a, c = montar(tmp_path)
    a.visao = VisaoFalsa()
    url = "data:image/png;base64," + base64.b64encode(_imagem()).decode()
    evs = eventos(c.post("/api/conversa", json={"mensagem": "quando vence?", "imagens": [url]}))
    assert any(e["tipo"] == "ferramenta" and e["nome"] == "ler_imagem" for e in evs)
    assert "vence 15/12" in json.dumps(a.llm.ultimas_mensagens, ensure_ascii=False)
    ident = evs[0]["conversa"]
    salva = c.get(f"/api/conversas/{ident}").json()
    usuario = salva["mensagens"][0]
    assert usuario["content"] == "quando vence?" and usuario["imagens"][0].startswith("data:image/jpeg")
    assert "vence 15/12" in usuario["contexto"]


def test_so_imagem_sem_texto(tmp_path):
    a, c = montar(tmp_path)
    a.visao = VisaoFalsa()
    url = base64.b64encode(_imagem("JPEG")).decode()
    evs = eventos(c.post("/api/conversa", json={"mensagem": "", "imagens": [url]}))
    assert evs[-1]["tipo"] == "fim"


def test_imagem_invalida_e_recusada(tmp_path):
    a, c = montar(tmp_path)
    r = c.post("/api/conversa", json={"mensagem": "oi", "imagens": ["data:image/png;base64,bm9wZQ=="]})
    assert r.status_code == 400


# ------------------------------------------------------------ não dizer que fez sem fazer
def test_detecta_afirmacao_de_acao():
    assert afirma_acao("Pronto, salvei a nota no seu Obsidian.")
    assert afirma_acao("A nota foi criada na pasta ASTRA.")
    assert not afirma_acao("Posso salvar isso numa nota, se quiser.")
    assert pede_acao("anota no obsidian que a reunião é amanhã") and not pede_acao("como você está?")


def test_cobra_a_ferramenta_quando_diz_que_salvou_sem_salvar(tmp_path):
    a, _ = montar(tmp_path)

    class LLMMentiroso:
        def __init__(self):
            self.passos = 0

        def json(self, *args, **kw):
            return {"humor": "neutro", "intensidade": 0.3, "intencao": "comando", "complexidade": "simples",
                    "precisa_informacao_atual": False}

        def conversar(self, msgs, ferramentas=None, pensar=False, ao_escrever=None, ao_pensar=None, ao_corrigir=None):
            self.passos += 1
            if self.passos == 1:
                return Resposta(texto="Pronto, salvei a nota no seu Obsidian.")
            if self.passos == 2:
                assert "NÃO chamou nenhuma ferramenta" in msgs[-1]["content"]
                return Resposta(chamadas=[{"nome": "guardar_no_acervo",
                                           "argumentos": {"titulo": "Reunião", "conteudo": "amanhã às 10h"}}])
            return Resposta(texto="Guardei a anotação.")

    a.llm = LLMMentiroso()
    corrigidos = []
    r = a.responder("anota que a reunião é amanhã às 10h", historico=[],
                    ao_corrigir=lambda p, t: corrigidos.append(t))
    assert r.ferramentas_usadas == ["guardar_no_acervo"] and corrigidos == [""]
    assert (a.acervo.pasta / "notas" / "Reunião.md").exists()


# ------------------------------------------------------------ correções da revisão
def test_pedido_criativo_nao_e_cobrado():
    assert not pede_acao("cria um poema sobre o mar")
    assert not pede_acao("você lembra de mim?")
    assert pede_acao("salva isso no acervo") and pede_acao("me lembra de ligar às 18h")


def test_ollama_fechado_nao_finge_que_baixa():
    def fora():
        raise ConnectionError("recusado")
    baixados = []
    llm = SimpleNamespace(cliente=ClienteFalso(), modelos_instalados=fora,
                          baixar_modelo=lambda *a, **k: baixados.append(a))
    with pytest.raises(ModeloVisaoIndisponivel, match="Ollama não está respondendo"):
        Visao(llm, "qwen2.5vl:7b", log=lambda s: None).ler_png(para_png(_imagem()))
    assert baixados == []


def test_chat_respeita_leitura_de_imagens_desligada(tmp_path):
    a, c = montar(tmp_path)
    a.visao = None
    url = base64.b64encode(_imagem()).decode()
    c.post("/api/conversa", json={"mensagem": "o que é isso?", "imagens": [url]})
    assert "leitura de imagens está desligada" in json.dumps(a.llm.ultimas_mensagens, ensure_ascii=False)


def test_pdf_com_capa_digitada_e_paginas_escaneadas(tmp_path, monkeypatch):
    import pypdf
    paginas = [SimpleNamespace(extract_text=lambda: "Capa: Contrato entre Ztec e Lumos, versão final"),
               SimpleNamespace(extract_text=lambda: ""), SimpleNamespace(extract_text=lambda: "  ")]
    monkeypatch.setattr(pypdf, "PdfReader", lambda caminho: SimpleNamespace(pages=paginas))
    v = VisaoFalsa()
    pedidas = []
    v.ler_paginas_pdf = lambda arq, indices: pedidas.extend(indices) or {i: f"cláusula escaneada {i}" for i in indices}
    ac = Acervo(tmp_path / "acervo", tmp_path / "idx", fake_embed, visao=v)
    arq = ac.pasta / "contrato.pdf"
    arq.write_bytes(b"%PDF-1.4")
    texto = ac._extrair(arq)
    assert pedidas == [1, 2]
    assert "[página 1]\nCapa" in texto and "[página 3]\ncláusula escaneada 2" in texto
