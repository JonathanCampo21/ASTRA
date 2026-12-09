"""Gera um dataset de perguntas e respostas a partir do que a ASTRA aprendeu.

O próprio modelo local lê cada trecho da memória e cria pares pergunta/resposta.
Esse arquivo depois alimenta o fine-tuning (LoRA), que "grava" o conhecimento
e o estilo nos pesos do modelo.
"""
from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Callable

ESQUEMA = {
    "type": "object",
    "properties": {"pares": {"type": "array", "items": {
        "type": "object",
        "properties": {"pergunta": {"type": "string"}, "resposta": {"type": "string"}},
        "required": ["pergunta", "resposta"]}}},
    "required": ["pares"],
}


def gerar_dataset(astra, saida: Path, max_trechos: int, log: Callable[[str], None] = print) -> int:
    saida.parent.mkdir(parents=True, exist_ok=True)
    trechos = astra.memoria.todos_trechos()
    random.shuffle(trechos)
    trechos = trechos[:max_trechos]
    pares_por = astra.cfg["finetune"]["pares_por_trecho"]
    sistema = astra.persona.prompt_sistema()
    total = 0
    with open(saida, "w", encoding="utf-8") as f:
        for i, t in enumerate(trechos, 1):
            try:
                r = astra.llm.json(
                    f"Crie {pares_por} pares de pergunta e resposta em português, baseados SOMENTE no texto. "
                    "Perguntas naturais, como um usuário faria. Respostas completas, corretas e no estilo "
                    f"desta personalidade:\n{sistema[:1500]}", t["texto"], ESQUEMA, temperatura=0.6)
            except Exception as e:
                log(f"  trecho {i}: falhou ({e})")
                continue
            for p in r.get("pares", [])[:pares_por]:
                if len(p.get("pergunta", "")) < 8 or len(p.get("resposta", "")) < 20:
                    continue
                f.write(json.dumps({"messages": [
                    {"role": "system", "content": sistema},
                    {"role": "user", "content": p["pergunta"]},
                    {"role": "assistant", "content": p["resposta"]},
                ], "fonte": t.get("url", "")}, ensure_ascii=False) + "\n")
                total += 1
            if i % 10 == 0:
                log(f"  {i}/{len(trechos)} trechos • {total} exemplos")
    return total
