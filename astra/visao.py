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
MODELO_PADRAO = "qwen2.5vl:7b"

INSTRUCAO = (
    "Você é o leitor de imagens de uma assistente pessoal. Responda em português do Brasil, sem comentários extras.\n"
    "1. Em 'Texto na imagem:', transcreva fielmente TODO o texto visível (mantenha números, valores, datas, "
    "nomes e a ordem das linhas; tabelas viram linhas com ' | '). Se não houver texto, escreva 'nenhum'.\n"
    "2. Em 'Descrição:', descreva a imagem em 2 a 5 frases: o que é (foto, print de tela, documento, gráfico, "
    "diagrama...), o que mostra e qualquer detalhe útil para encontrá-la depois numa busca."
)


class ModeloVisaoIndisponivel(RuntimeError):
    """O modelo de visão ainda não está instalado (pode estar sendo baixado)."""


def _abrir_imagem(dados: bytes):
    from PIL import Image, ImageOps
    try:  # fotos do iPhone (HEIC) e AVIF
        import pillow_heif
        pillow_heif.register_heif_opener()
    except Exception:
        pass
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


def para_png(dados: bytes, lado_max: int = LADO_MAX) -> bytes:
    """Converte qualquer imagem suportada para PNG RGB, reduzida se for grande."""
    img = _abrir_imagem(dados)
    img.thumbnail((lado_max, lado_max))
    saida = io.BytesIO()
    img.save(saida, "PNG", optimize=True)
    return saida.getvalue()


def converter(arq: Path, destino: Path, formato: str = "png") -> Path:
    """Converte uma imagem para outro formato (png, jpg, webp, pdf). Devolve o arquivo criado."""
    formato = formato.lower().lstrip(".")
    nomes = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "webp": "WEBP", "pdf": "PDF", "bmp": "BMP", "tiff": "TIFF"}
    if formato not in nomes:
        raise ValueError(f"Formato de saída não suportado: {formato}. Use: {', '.join(sorted(nomes))}.")
    img = _abrir_imagem(arq.read_bytes())
    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino, nomes[formato], **({"quality": 92} if nomes[formato] == "JPEG" else {}))
    return destino


def paginas_pdf(arq: Path, limite: int = PAGINAS_ESCANEADAS, escala: float = 2.0,
                indices: list[int] | None = None) -> list[bytes]:
    """Renderiza páginas de um PDF como PNG (as escaneadas, sem texto). `indices` começa em 0."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(arq))
    try:
        saida = []
        for i in (indices if indices is not None else range(len(pdf)))[:limite]:
            img = pdf[i].render(scale=escala).to_pil().convert("RGB")
            img.thumbnail((LADO_MAX * 1.25, LADO_MAX * 1.25))
            b = io.BytesIO()
            img.save(b, "PNG")
            saida.append(b.getvalue())
        return saida
    finally:
        pdf.close()


class Visao:
    """Lê imagens com um modelo multimodal do Ollama. Se o modelo faltar, baixa em segundo plano."""

    def __init__(self, llm, modelo: str = MODELO_PADRAO, baixar_sozinho: bool = True,
                 log: Callable[[str], None] = print):
        self.llm = llm
        self.modelo = modelo or MODELO_PADRAO
        self.baixar_sozinho = baixar_sozinho
        self.log = log
        self.ao_ficar_pronto: list[Callable[[], None]] = []
        self._pronto = False
        self._baixando: threading.Thread | None = None
        self._trava = threading.Lock()

    def instalado(self) -> bool:
        if self._pronto:
            return True
        try:
            nomes = self.llm.modelos_instalados()
        except Exception as e:  # Ollama fechado: não adianta tentar baixar
            raise ModeloVisaoIndisponivel("O Ollama não está respondendo; abra o Ollama e tente de novo.") from e
        m = self.modelo
        self._pronto = any(i == m or i == f"{m}:latest" for i in nomes)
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
        indices = indices[:PAGINAS_ESCANEADAS]
        return {i: self.ler_png(png, f"{arq.name}, página {i + 1}")
                for i, png in zip(indices, paginas_pdf(arq, indices=indices))}
