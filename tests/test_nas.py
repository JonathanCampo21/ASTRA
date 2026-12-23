"""NAS: guardar qualquer arquivo, organizar, lixeira, baixar e manter a memória da ASTRA em dia."""
import io
import zipfile

import pytest

from tests.test_servidor import montar

CONTRATO = "Contrato do galpão: aluguel de 5 mil por mês. " * 5


def enviar(c, nome, dados, pasta=""):
    return c.post("/api/nas", params={"pasta": pasta}, files=[("arquivos", (nome, dados))]).json()


def test_guarda_qualquer_formato_e_le_o_que_sabe(tmp_path):
    a, c = montar(tmp_path)
    assert enviar(c, "viagem.mp4", b"\x00video")["salvos"] == ["viagem.mp4"]
    enviar(c, "contrato.md", CONTRATO.encode(), "casa/2026")
    assert enviar(c, "viagem.mp4", b"\x00outro")["salvos"] == ["viagem (2).mp4"]  # nunca sobrescreve
    a.nas.esperar_leitura()
    r = c.get("/api/nas").json()
    assert [p["nome"] for p in r["pastas"]] == ["casa"] and r["disco"]["livre"] > 0
    assert {x["nome"]: x["leitura"] for x in r["arquivos"]} == {"viagem.mp4": "guardado", "viagem (2).mp4": "guardado"}
    assert c.get("/api/nas", params={"pasta": "casa/2026"}).json()["arquivos"][0]["leitura"] == "lido"
    assert not list((a.nas.raiz / ".envios").iterdir())


def test_mover_leva_a_memoria_sem_reler(tmp_path):
    a, c = montar(tmp_path)
    enviar(c, "contrato.md", CONTRATO.encode(), "entrada")
    a.nas.esperar_leitura()
    a.acervo._extrair = lambda arq: pytest.fail("não devia reler o arquivo")
    r = c.patch("/api/nas", json={"caminho": "entrada", "pasta": "casa", "nome": "papeis"})
    assert r.json() == {"caminho": "casa/papeis"}
    a.nas.esperar_leitura()
    assert set(a.acervo.estado) == {"casa/papeis/contrato.md"}
    achado = c.get("/api/acervo/buscar", params={"q": "aluguel galpão"}).json()
    assert {x["caminho"] for x in achado} == {"casa/papeis/contrato.md"}
    # renomear sem extensão mantém a original
    assert c.patch("/api/nas", json={"caminho": "casa/papeis/contrato.md", "nome": "aluguel"}).json()["caminho"].endswith("aluguel.md")
    assert c.patch("/api/nas", json={"caminho": "casa", "pasta": "casa/papeis"}).status_code == 400


def test_lixeira(tmp_path):
    a, c = montar(tmp_path)
    enviar(c, "contrato.md", CONTRATO.encode(), "casa")
    a.nas.esperar_leitura()
    ident = c.delete("/api/nas", params={"caminho": "casa"}).json()["id"]
    a.nas.esperar_leitura()
    assert a.acervo.estado == {} and c.get("/api/nas").json()["pastas"] == []
    assert c.get("/api/nas/lixeira").json()["itens"][0]["de"] == "casa"
    assert a.nas.esvaziar_lixeira(30) == 0  # ainda é recente
    assert c.post(f"/api/nas/lixeira/{ident}").json() == {"caminho": "casa"}
    assert (a.nas.raiz / "casa/contrato.md").read_text(encoding="utf-8") == CONTRATO
    c.delete("/api/nas", params={"caminho": "casa"})
    assert c.delete("/api/nas/lixeira").json() == {"apagados": 1}
    assert c.get("/api/nas/lixeira").json()["itens"] == []


def test_nao_sai_da_pasta_nem_mexe_no_que_e_interno(tmp_path):
    a, c = montar(tmp_path)
    for ruim in ("../config.yaml", ".lixeira", ".envios/x"):
        assert c.get("/api/nas/arquivo", params={"caminho": ruim}).status_code == 403
        assert c.delete("/api/nas", params={"caminho": ruim}).status_code == 403
        assert c.patch("/api/nas", json={"caminho": ruim, "nome": "x"}).status_code == 403
    assert c.delete("/api/nas", params={"caminho": ""}).status_code == 403
    assert c.post("/api/nas/lixeira/..%2F..%2Fconfig").status_code == 404
    assert enviar(c, "../../fora.txt", b"oi")["salvos"] == ["fora.txt"]


def test_html_nunca_abre_dentro_da_astra(tmp_path):
    a, c = montar(tmp_path)
    enviar(c, "pagina.html", b"<script>alert(1)</script>")
    enviar(c, "nota.txt", b"oi")
    for rota in ("/api/nas/arquivo", "/api/acervo/arquivo"):
        r = c.get(rota, params={"caminho": "pagina.html"})
        assert r.headers["content-disposition"].startswith("attachment") and "html" not in r.headers["content-type"]
        assert c.get(rota, params={"caminho": "nota.txt"}).headers["content-disposition"].startswith("inline")
    # vídeo em pedaços (o iPhone só toca assim)
    enviar(c, "v.mp4", b"0123456789")
    r = c.get("/api/nas/arquivo", params={"caminho": "v.mp4"}, headers={"Range": "bytes=2-4"})
    assert r.status_code == 206 and r.content == b"234"


def test_baixar_pasta_miniatura_e_procurar(tmp_path):
    from PIL import Image
    a, c = montar(tmp_path)
    b = io.BytesIO(); Image.new("RGB", (900, 600), "blue").save(b, "PNG")
    enviar(c, "Praia São João.png", b.getvalue(), "fotos/2026")
    r = c.get("/api/nas/arquivo", params={"caminho": "fotos"})
    assert zipfile.ZipFile(io.BytesIO(r.content)).namelist() == ["2026/Praia São João.png"]
    m = c.get("/api/nas/miniatura", params={"caminho": "fotos/2026/Praia São João.png"})
    assert m.headers["content-type"] == "image/jpeg" and Image.open(io.BytesIO(m.content)).width == 320
    assert [x["nome"] for x in c.get("/api/nas/procurar", params={"q": "sao joao"}).json()] == ["Praia São João.png"]


def test_limite_nao_deixa_resto(tmp_path):
    a, c = montar(tmp_path)
    a.nas.tamanho_max = 10
    r = enviar(c, "grande.bin", b"x" * 100)
    assert r["salvos"] == [] and "não cabe" in r["erros"][0]
    assert not list((a.nas.raiz / ".envios").iterdir())


def test_ferramentas_da_astra(tmp_path):
    from astra import ferramentas as F
    a, c = montar(tmp_path)
    enviar(c, "Nota fiscal.pdf", b"%PDF-")
    assert "Nota fiscal.pdf" in F.executar(a, "procurar_arquivo", {"nome_do_arquivo": "nota"})
    assert "notas/Nota fiscal.pdf" in F.executar(a, "mover_arquivo", {"caminho": "Nota fiscal.pdf", "pasta": "notas"})
    assert "Não encontrei" in F.executar(a, "mover_arquivo", {"caminho": "nada.pdf"})


def test_nome_vindo_do_iphone(tmp_path):
    import unicodedata
    a, c = montar(tmp_path)
    assert enviar(c, unicodedata.normalize("NFD", "Férias.txt"), b"oi")["salvos"] == ["Férias.txt"]
    assert enviar(c, ".env", b"oi")["salvos"] == ["env"]  # nome com ponto na frente sumiria da lista
