"""Voz natural da ASTRA (vozes neurais da Microsoft, as mesmas do "Ler em voz alta" do Edge).

Soa como uma pessoa de verdade, bem diferente da voz do Windows/navegador. Precisa de internet:
o texto da resposta vai para o serviço de voz da Microsoft e volta como áudio MP3. Sem internet
(ou com voz.motor: navegador no config.yaml), a interface usa a voz do próprio aparelho.

Vozes em português do Brasil: pt-BR-FranciscaNeural (padrão, calorosa), pt-BR-ThalitaMultilingualNeural
(mais jovem e expressiva) e pt-BR-AntonioNeural (masculina).
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

VOZES = {
    "pt-BR-FranciscaNeural": "Francisca (feminina, calorosa)",
    "pt-BR-ThalitaMultilingualNeural": "Thalita (feminina, jovem e expressiva)",
    "pt-BR-AntonioNeural": "Antonio (masculina)",
}
MAX_CARACTERES = 1500       # cada pedido fala um trecho; a interface manda a resposta em partes
MAX_CACHE = 300             # áudios guardados (frases repetidas saem na hora)


def preparar(texto: str) -> str:
    """Tira o que não se fala: markdown, links, citações [1], código e emojis."""
    t = re.sub(r"```.*?```", " ", texto, flags=re.S)
    t = re.sub(r"\[([^\]]+)\]\((https?:[^)]+)\)", r"\1", t)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"\[\d{1,2}\]", "", t)
    t = re.sub(r"[*_#`>|]", "", t)
    t = re.sub(r"^\s*[-•]\s+", "", t, flags=re.M)
    t = re.sub(r"[\U0001F000-\U0001FAFF☀-➿️‍]", "", t)
    t = re.sub(r"R\$\s*([\d.,]+(?:\s*(?:mil|milhões|milhão|bilhões|bilhão))?)", r"\1 reais", t)
    t = t.replace("—", ", ").replace("–", ", ")
    t = re.sub(r"([^\s.,!?;:])[ \t]*\n+", r"\1. ", t)  # quebra de linha (itens de lista) vira pausa
    t = re.sub(r"\s+([.,!?;:])", r"\1", re.sub(r"\s+", " ", t))
    return t.strip()[:MAX_CARACTERES]


def _velocidade(v) -> str:
    """Aceita 1.1, "10%", "+10%" ou "-5%"; devolve no formato do serviço ("+10%")."""
    if isinstance(v, (int, float)):
        pct = round((float(v) - 1) * 100) if float(v) < 3 else round(float(v))
    else:
        pct = int(str(v).strip().rstrip("%") or 0)
    pct = max(-50, min(100, pct))
    return f"{pct:+d}%"


class Fala:
    def __init__(self, cfg: dict, pasta_cache: Path):
        self.motor = str(cfg.get("motor", "natural"))
        self.voz = str(cfg.get("nome") or "pt-BR-FranciscaNeural")
        self.velocidade = _velocidade(cfg.get("velocidade", "+5%"))
        self.tom = str(cfg.get("tom") or "+0Hz")
        self.cache = Path(pasta_cache)

    @property
    def ativa(self) -> bool:
        return self.motor == "natural"

    def _arquivo(self, texto: str) -> Path:
        chave = hashlib.sha1(f"{self.voz}|{self.velocidade}|{self.tom}|{texto}".encode()).hexdigest()[:20]
        return self.cache / f"{chave}.mp3"

    async def _sintetizar(self, texto: str) -> bytes:
        import edge_tts
        audio = bytearray()
        com = edge_tts.Communicate(texto, self.voz, rate=self.velocidade, pitch=self.tom)
        async for parte in com.stream():
            if parte["type"] == "audio":
                audio += parte["data"]
        return bytes(audio)

    async def falar(self, texto: str) -> bytes:
        """MP3 com o texto falado (vazio se não houver o que falar)."""
        texto = preparar(texto)
        if not texto:
            return b""
        arq = self._arquivo(texto)
        if arq.is_file():
            return arq.read_bytes()
        audio = await self._sintetizar(texto)
        if audio:
            self.cache.mkdir(parents=True, exist_ok=True)
            arq.write_bytes(audio)
            self._limpar_cache()
        return audio

    def _limpar_cache(self) -> None:
        arquivos = sorted(self.cache.glob("*.mp3"), key=lambda p: p.stat().st_mtime)
        for velho in arquivos[:-MAX_CACHE]:
            velho.unlink(missing_ok=True)
