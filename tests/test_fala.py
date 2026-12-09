"""Voz natural: limpeza do texto, cache e a rota /api/falar (sem internet: o serviço é simulado)."""
import asyncio

from astra import fala as F
from tests.test_servidor import montar


def test_prepara_o_texto_para_falar():
    t = F.preparar("**Total** de R$ 50 mil [1]. Veja [o site](https://x.com) 😊\n- item\n```py\nx=1\n```")
    assert t == "Total de 50 mil reais. Veja o site. item."


def test_lista_vira_pausas():
    assert F.preparar("Ficou assim:\n- Desenvolvimento: R$ 32 mil\n- Reserva: R$ 10 mil\n\nTotal de R$ 50 mil.") == (
        "Ficou assim: Desenvolvimento: 32 mil reais. Reserva: 10 mil reais. Total de 50 mil reais.")


def test_velocidade():
    assert F._velocidade("+10%") == "+10%" and F._velocidade("-5%") == "-5%"
    assert F._velocidade(1.2) == "+20%" and F._velocidade("10") == "+10%" and F._velocidade("300%") == "+100%"


def test_cache_evita_pedir_de_novo(tmp_path, monkeypatch):
    pedidos = []

    async def sintetizar(self, texto):
        pedidos.append(texto)
        return b"ID3-audio-" + texto.encode()
    monkeypatch.setattr(F.Fala, "_sintetizar", sintetizar)
    f = F.Fala({}, tmp_path)
    assert asyncio.run(f.falar("Olá, tudo bem?")) == "ID3-audio-Olá, tudo bem?".encode()
    asyncio.run(f.falar("Olá, tudo bem?"))
    assert pedidos == ["Olá, tudo bem?"] and asyncio.run(f.falar("**")) == b""


def test_rota_falar(tmp_path, monkeypatch):
    async def sintetizar(self, texto):
        return b"mp3:" + texto.encode()
    monkeypatch.setattr(F.Fala, "_sintetizar", sintetizar)
    a, c = montar(tmp_path)
    r = c.post("/api/falar", json={"texto": "Bom dia!"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg" and r.content == b"mp3:Bom dia!"

    async def sem_internet(self, texto):
        raise OSError("sem internet")
    monkeypatch.setattr(F.Fala, "_sintetizar", sem_internet)
    assert c.post("/api/falar", json={"texto": "Outra frase"}).status_code == 503


def test_voz_do_navegador(tmp_path):
    a, c = montar(tmp_path, "voz:\n  motor: navegador\n")
    assert c.post("/api/falar", json={"texto": "oi"}).status_code == 503
