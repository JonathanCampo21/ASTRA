"""Plugin de exemplo: cotação de moedas (API pública e gratuita AwesomeAPI).

Copie este arquivo para criar suas próprias ferramentas. Tudo em plugins/*.py
é carregado automaticamente quando a ASTRA inicia.
"""
import json
import urllib.request

from astra.ferramentas import ferramenta


@ferramenta("Cotação atual de uma moeda em reais (ex.: USD, EUR, BTC).", moeda="Código da moeda, ex.: USD")
def cotacao(ctx, moeda: str = "USD") -> str:
    par = f"{moeda.upper()}-BRL"
    with urllib.request.urlopen(f"https://economia.awesomeapi.com.br/json/last/{par}", timeout=10) as r:
        d = json.loads(r.read())[par.replace("-", "")]
    return f"1 {moeda.upper()} = R$ {float(d['bid']):.4f} (atualizado {d['create_date']})"
