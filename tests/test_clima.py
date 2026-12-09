"""Ferramenta de clima (Open-Meteo) com as respostas da internet simuladas."""
from types import SimpleNamespace

from astra import ferramentas
from astra.config import PADROES

GEO = {"results": [
    {"name": "Campinas", "admin1": "São Paulo", "country": "Brasil", "country_code": "BR", "latitude": -22.9, "longitude": -47.06},
    {"name": "Campinas", "admin1": "Goiás", "country": "Brasil", "country_code": "BR", "latitude": -16.7, "longitude": -49.3},
]}
PREVISAO = {
    "current": {"time": "2026-12-09T14:00", "temperature_2m": 27.4, "apparent_temperature": 29.1,
                "relative_humidity_2m": 61, "weather_code": 2, "wind_speed_10m": 11.2, "precipitation": 0.0},
    "daily": {"time": ["2026-12-09", "2026-12-10", "2026-12-11"], "weather_code": [2, 63, 0],
              "temperature_2m_max": [30.1, 25.0, 28.3], "temperature_2m_min": [18.2, 17.9, 16.5],
              "precipitation_probability_max": [10, 85, 0]},
}


def _ctx(cidade=""):
    cfg = {k: v for k, v in PADROES.items()}
    cfg["local"] = {"cidade": cidade}
    return SimpleNamespace(cfg=cfg)


def _simular(monkeypatch):
    pedidos = []
    def baixar(url):
        pedidos.append(url)
        return GEO if "geocoding" in url else PREVISAO
    monkeypatch.setattr(ferramentas, "_baixar_json", baixar)
    return pedidos


def test_clima_agora_e_previsao(monkeypatch):
    pedidos = _simular(monkeypatch)
    r = ferramentas.clima(_ctx(), "Campinas")
    assert "27.4 °C" in r and "sensação de 29.1 °C" in r and "parcialmente nublado" in r
    assert "Amanhã (10/12)" in r and "chuva" in r and "85% de chance de chuva" in r
    assert "latitude=-22.9" in pedidos[1]  # sem estado: o primeiro do Brasil


def test_clima_escolhe_o_estado_certo(monkeypatch):
    pedidos = _simular(monkeypatch)
    r = ferramentas.clima(_ctx(), "Campinas, Goiás")
    assert "Goiás" in r and "latitude=-16.7" in pedidos[1]


def test_clima_usa_a_cidade_do_config(monkeypatch):
    pedidos = _simular(monkeypatch)
    ferramentas.clima(_ctx("Campinas"), "")
    assert "name=Campinas" in pedidos[0]


def test_clima_sem_cidade_pede_ao_usuario(monkeypatch):
    _simular(monkeypatch)
    assert "Pergunte a cidade" in ferramentas.clima(_ctx(), "")


def test_clima_cidade_inexistente(monkeypatch):
    monkeypatch.setattr(ferramentas, "_baixar_json", lambda url: {})
    assert "Não encontrei" in ferramentas.clima(_ctx(), "Xyzópolis")


def test_clima_aparece_para_o_modelo():
    nomes = [e["function"]["name"] for e in ferramentas.esquemas_ativos(PADROES)]
    assert "clima" in nomes
    esq = next(e for e in ferramentas.esquemas_ativos(PADROES) if e["function"]["name"] == "clima")
    assert esq["function"]["parameters"]["required"] == []
