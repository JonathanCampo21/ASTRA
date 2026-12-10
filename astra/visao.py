"""Leitura de imagens: converte o que for preciso e pede a um modelo de visão do Ollama para
transcrever o texto visível e descrever a imagem. Também lê PDFs escaneados (páginas sem texto).

Conversões automáticas:
- HEIC/HEIF (fotos do iPhone), AVIF, TIFF, WEBP, GIF, BMP, ICO -> PNG (Pillow, pillow-heif)
- fotos grandes são reduzidas e giradas conforme o EXIF antes de ir para o modelo
- PDF escaneado -> uma imagem por página (pypdfium2)
"""
from __future__ import annotations

import io
import threading
from pathlib import Path
from typing import Callable

IMAGENS = {".png", ".jpg", ".jpeg", ".jfif", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".heic", ".heif",
           ".avif", ".ico"}
LADO_MAX = 1600            # maior lado enviado ao modelo (px)
PAGINAS_ESCANEADAS = 30    # limite de páginas de um PDF escaneado

INSTRUCAO = (
    "Você é o leitor de imagens de uma assistente pessoal. Responda em português do Brasil, sem comentários extras.\n"
    "1. Em 'Texto na imagem:', transcreva fielmente TODO o texto visível (mantenha números, valores, datas, "
    "nomes e a ordem das linhas; tabelas viram linhas com ' | '). Se não houver texto, escreva 'nenhum'.\n"
    "2. Em 'Descrição:', descreva a imagem em 2 a 5 frases: o que é (foto, print de tela, documento, gráfico, "
    "diagrama...), o que mostra e qualquer detalhe útil para encontrá-la depois numa busca."
)


class ModeloVisaoIndisponivel(RuntimeError):
    """O modelo de visão ainda não está instalado (pode estar sendo baixado)."""


_heif_registrado = False


def abrir_imagem(dados: bytes):
    """Abre qualquer imagem suportada como RGB, já girada conforme o EXIF."""
    global _heif_registrado
    from PIL import Image, ImageOps
    if not _heif_registrado:  # fotos do iPhone (HEIC) e AVIF
        try:
            import pillow_heif
            pillow_heif.register_heif_opener()
        except Exception:
            pass
        _heif_registrado = True
    img = Image.open(io.BytesIO(dados))
    img.seek(0)  # GIF/TIFF animado ou com várias páginas: a primeira
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "P"):
        fundo = Image.new("RGB", img.size, "white")  # transparência vira fundo branco (texto fica legível)
        rgba = img.convert("RGBA")
        fundo.paste(rgba, mask=rgba.getchannel("A"))
        img = fundo
    elif img.mode != "RGB":
        img = img.convert("RGB")
    return img


FORMATOS = {"jpg": "JPEG", "png": "PNG", "webp": "WEBP", "pdf": "PDF", "bmp": "BMP", "tiff": "TIFF"}


def codificar(img, lado: int | None = None, formato: str = "png") -> bytes:
    """Reduz (se `lado`) e grava a imagem no formato pedido. PNG rápido: só vai para o modelo local."""
    if lado:
        img = img.copy()
        img.thumbnail((lado, lado))
    opcoes = {"PNG": {"compress_level": 1}, "JPEG": {"quality": 88}}.get(FORMATOS[formato], {})
    saida = io.BytesIO()
    img.save(saida, FORMATOS[formato], **opcoes)
    return saida.getvalue()


def para_png(dados: bytes, lado_max: int = LADO_MAX) -> bytes:
    """Converte qualquer imagem suportada para PNG RGB, reduzida se for grande."""
    return codificar(abrir_imagem(dados), lado_max)


def formato_saida(formato: str) -> str:
    """'JPEG', '.jpg' -> 'jpg'. Erro amigável se o formato não for suportado."""
    f = formato.lower().lstrip(".")
    f = {"jpeg": "jpg", "tif": "tiff"}.get(f, f)
    if f not in FORMATOS:
        raise ValueError(f"Formato de saída não suportado: {formato}. Use: {', '.join(sorted(FORMATOS))}.")
    return f


def paginas_pdf(arq: Path, indices: list[int], escala: float = 2.0):
    """Renderiza, uma por vez, as páginas pedidas de um PDF (começando em 0) como PNG."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(arq))
    try:
        for i in indices:
            yield i, codificar(pdf[i].render(scale=escala).to_pil().convert("RGB"), int(LADO_MAX * 1.25))
    finally:
        pdf.close()


class Visao:
    """Lê imagens com um modelo multimodal do Ollama. Se o modelo faltar, baixa em segundo plano."""

    def __init__(self, llm, modelo: str, baixar_sozinho: bool = True, log: Callable[[str], None] = print):
        self.llm = llm
        self.modelo = modelo
        self.baixar_sozinho = baixar_sozinho
        self.log = log
        self.ao_ficar_pronto: list[Callable[[], None]] = []
        self._pronto = False
        self._baixando: threading.Thread | None = None
        self._trava = threading.Lock()

    def instalado(self) -> bool:
        if self._pronto:
            return True
        from astra.llm import tem_modelo
        try:
            nomes = self.llm.modelos_instalados()
        except Exception as e:  # Ollama fechado: não adianta tentar baixar
            raise ModeloVisaoIndisponivel("O Ollama não está respondendo; abra o Ollama e tente de novo.") from e
        self._pronto = tem_modelo(nomes, self.modelo)
        return self._pronto

    def _baixar(self) -> None:
        try:
            self.log(f"Baixando o modelo de visão {self.modelo} (para ler imagens)...")
            self.llm.baixar_modelo(self.modelo, progresso=lambda s: None)
            self._pronto = True
            self.log(f"Modelo de visão {self.modelo} pronto.")
            for f in self.ao_ficar_pronto:
                try:
                    f()
                except Exception as e:
                    self.log(f"Erro ao reler imagens: {e}")
        except Exception as e:
            self.log(f"Não consegui baixar o modelo de visão {self.modelo}: {e}")
        finally:
            self._baixando = None

    def garantir(self) -> None:
        if self.instalado():
            return
        with self._trava:
            if self.baixar_sozinho and self._baixando is None:
                self._baixando = threading.Thread(target=self._baixar, daemon=True)
                self._baixando.start()
        msg = (f"Estou baixando o modelo de visão ({self.modelo}); a imagem é lida assim que ele terminar."
               if self.baixar_sozinho else f"Para ler imagens, rode: ollama pull {self.modelo}")
        raise ModeloVisaoIndisponivel(msg)

    def ler_png(self, png: bytes, contexto: str = "") -> str:
        """Texto + descrição de uma imagem PNG."""
        self.garantir()
        pedido = INSTRUCAO + (f"\nArquivo: {contexto}" if contexto else "")
        r = self.llm.cliente.chat(model=self.modelo, messages=[{"role": "user", "content": pedido, "images": [png]}],
                                  options={"temperature": 0.1, "num_ctx": 8192})
        return (r.message.content or "").strip()

    def ler_imagem(self, arq: Path) -> str:
        return self.ler_png(para_png(arq.read_bytes()), arq.name)

    def ler_paginas_pdf(self, arq: Path, indices: list[int]) -> dict[int, str]:
        """Lê como imagem as páginas indicadas (começando em 0). Devolve {índice: texto}."""
        self.garantir()
        return {i: self.ler_png(png, f"{arq.name}, página {i + 1}")
                for i, png in paginas_pdf(arq, indices[:PAGINAS_ESCANEADAS])}
