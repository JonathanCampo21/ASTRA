"""Celular, TV e Windows: transmissão ao vivo, QR code, páginas do app e atalhos."""
import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn

from astra import sistema
from astra.rede import endereco_rede, ips_locais, qr_svg
from astra.servidor import criar_app, ja_rodando, tipo_aparelho
from tests.test_servidor import montar


def test_paginas_do_app(tmp_path):
    a, c = montar(tmp_path)
    assert 'data-modo="tv"' in c.get("/tv").text
    m = c.get("/manifest.webmanifest")
    assert m.headers["content-type"].startswith("application/manifest+json")
    assert json.loads(m.text)["start_url"] == "/"
    for icone in json.loads(m.text)["icons"]:
        assert c.get(icone["src"]).status_code == 200
    assert "caches" in c.get("/sw.js").text


@pytest.mark.parametrize("ua,esperado", [
    ("Mozilla/5.0 (SMART-TV; Linux; Tizen 6.0) AppleWebKit/537.36 SamsungBrowser/4.0 TV Safari/537.36", "tv"),
    ("Mozilla/5.0 (Web0S; Linux/SmartTV) AppleWebKit/537.36 Chrome/79.0 Safari/537.36", "tv"),
    ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36", "celular"),
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148", "celular"),
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36", "computador"),
])
def test_tipo_aparelho(ua, esperado):
    assert tipo_aparelho(ua) == esperado


def test_conectar_so_local(tmp_path):
    a, c = montar(tmp_path)
    assert c.get("/api/conectar").json()["rede_ativa"] is False


def test_conectar_na_rede(tmp_path, monkeypatch):
    monkeypatch.setattr("astra.rede.ips_locais", lambda: ["192.168.0.42"])
    a, _ = montar(tmp_path, "servidor:\n  senha: segredo\n")
    from fastapi.testclient import TestClient
    c = TestClient(criar_app(a, host="0.0.0.0", porta=8800), headers={"x-astra-senha": "segredo"})
    r = c.get("/api/conectar").json()
    assert r["rede_ativa"] and r["url"] == "http://192.168.0.42:8800/"
    assert r["url_tv"] == "http://192.168.0.42:8800/tv"
    assert r["qr"].lstrip().startswith("<?xml") and "<svg" in r["qr"]
    assert r["senha_no_qr"] is False  # quem pediu não é o próprio PC: a senha não vai no QR


def test_rede_utilidades():
    assert all(not ip.startswith("127.") for ip in ips_locais())
    url = endereco_rede(8800, "a b")
    assert url is None or url.endswith("#senha=a%20b")
    assert "<svg" in qr_svg("http://192.168.0.10:8800/")


def _porta_livre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_transmissao_ao_vivo(tmp_path):
    """Pergunta feita no 'celular' aparece, ao vivo, para a 'TV' conectada."""
    a, _ = montar(tmp_path)
    porta = _porta_livre()
    servidor = uvicorn.Server(uvicorn.Config(criar_app(a, porta=porta), host="127.0.0.1", port=porta, log_level="error"))
    threading.Thread(target=servidor.run, daemon=True).start()
    for _ in range(100):
        if ja_rodando(porta):
            break
        time.sleep(0.05)
    assert ja_rodando(porta)
    base = f"http://127.0.0.1:{porta}"
    recebidos = []

    def tv():
        with httpx.stream("GET", f"{base}/api/eventos", timeout=10) as r:
            for linha in r.iter_lines():
                if linha.startswith("data: "):
                    ev = json.loads(linha[6:])
                    recebidos.append(ev)
                    if ev["tipo"] in ("fim", "erro"):
                        return

    t = threading.Thread(target=tv, daemon=True)
    t.start()
    for _ in range(50):
        if httpx.get(f"{base}/api/estado").json()["aparelhos_conectados"] == 1:
            break
        time.sleep(0.05)
    celular = {"user-agent": "Mozilla/5.0 (Linux; Android 14) Mobile Safari/537.36", "x-astra-cliente": "cel-1"}
    r = httpx.post(f"{base}/api/conversa", json={"mensagem": "o que tem no acervo?"}, headers=celular, timeout=10)
    assert r.status_code == 200
    t.join(timeout=10)
    servidor.should_exit = True

    assert recebidos[0] == {"tipo": "usuario", "texto": "o que tem no acervo?", "origem": "cel-1", "aparelho": "celular"}
    assert [e["tipo"] for e in recebidos][-1] == "fim"
    assert "".join(e["texto"] for e in recebidos if e["tipo"] == "texto") == "Você tem um contrato [1]."
    assert all(e["origem"] == "cel-1" for e in recebidos)


def test_nova_conversa_avisa_aparelhos(tmp_path):
    a, c = montar(tmp_path)
    vistos = []
    c.app.state.transmissao.publicar = vistos.append
    c.post("/api/nova", headers={"x-astra-cliente": "pc"})
    assert vistos == [{"tipo": "nova", "origem": "pc"}]


def test_windows_instalar_e_remover(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "Usuário"))
    (tmp_path / "Usuário" / "Desktop").mkdir(parents=True)
    raiz = tmp_path / "C:astra com acento é"
    criados = sistema.instalar(8800, raiz=raiz, rede=True)
    assert sistema.instalado()
    vbs = criados[0].read_bytes()
    assert vbs.startswith(b"\xff\xfe")  # UTF-16 com BOM: o VBScript lê acentos certo
    texto = vbs.decode("utf-16")
    assert "astra com acento é" in texto and "servidor --sem-navegador --rede\", 0, False" in texto
    assert "\r\n" in texto and "\r\r\n" not in texto
    atalho = (tmp_path / "Usuário" / "Desktop" / "ASTRA.url").read_text(encoding="utf-8")
    assert "URL=http://localhost:8800/" in atalho
    assert len(sistema.remover()) == 2 and not sistema.instalado()


def test_windows_fora_do_windows(monkeypatch):
    monkeypatch.delenv("APPDATA", raising=False)
    with pytest.raises(RuntimeError, match="Windows"):
        sistema.pasta_inicializar()
