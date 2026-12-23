"""Acervo: a pasta de documentos da ASTRA (o seu "servidor local de informações").

Tudo o que você colocar na pasta do acervo (PDF, Word, Excel, PowerPoint, LibreOffice, RTF,
e-books, e-mails, CSV, textos, Markdown, HTML, JSON, código...) é lido, dividido em trechos e indexado numa memória vetorial
separada. A ASTRA consulta o acervo sozinha quando a pergunta tem a ver com ele e
cita o arquivo de onde tirou a informação.

A pasta pode ficar em qualquer lugar: dentro do projeto (padrão: `acervo/`), em outro
disco ou numa pasta compartilhada da rede (ex.: um NAS, `\\\\SERVIDOR\\documentos`).
"""
from __future__ import annotations

import json
import re
import threading
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from astra.coletor import Documento
from astra.memoria import Embedder, Memoria, Trecho
from astra.textos import decodificar as _decodificar, normalizar
from astra.visao import IMAGENS, ModeloVisaoIndisponivel

EXTENSOES_TEXTO = {
    # textos e dados
    ".txt", ".md", ".markdown", ".rst", ".csv", ".tsv", ".json", ".jsonl", ".log", ".xml", ".yaml", ".yml",
    ".ini", ".cfg", ".conf", ".toml", ".tex", ".srt", ".vtt", ".sql", ".nfo",
    # código
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".kt", ".cs", ".c", ".h", ".cpp", ".hpp", ".go", ".rs",
    ".php", ".rb", ".swift", ".dart", ".lua", ".r", ".m", ".scala", ".sh", ".bat", ".ps1", ".css", ".scss",
    ".vue", ".svelte", ".gradle", ".properties",
}
EXTENSOES_DOCUMENTO = {
    ".pdf", ".docx", ".doc", ".odt", ".rtf", ".html", ".htm", ".epub",   # textos
    ".xlsx", ".xlsm", ".xls", ".ods",                                     # planilhas
    ".pptx", ".odp",                                                      # apresentações
    ".eml", ".msg", ".ipynb",                                             # e-mails e notebooks
}
EXTENSOES = EXTENSOES_TEXTO | EXTENSOES_DOCUMENTO
# o que nunca é texto (não adianta tentar ler)
BINARIOS = {".exe", ".dll", ".msi", ".zip", ".rar", ".7z", ".gz", ".tar", ".iso", ".mp3", ".wav", ".ogg", ".m4a", ".flac", ".mp4", ".mkv", ".avi", ".mov",
            ".webm", ".ttf", ".otf", ".woff", ".woff2", ".pyc", ".db", ".sqlite", ".bin", ".dat", ".lnk", ".tmp"}
DESCRICAO_TIPOS = ("imagens (PNG, JPG, HEIC do iPhone, WEBP, GIF, TIFF...), PDF (inclusive escaneado), Word (.docx e .doc), Excel (.xlsx e .xls), PowerPoint, LibreOffice, RTF, e-book (.epub), "
                   "e-mail (.eml e .msg), CSV, TXT, Markdown, HTML, JSON, legendas, código e qualquer outro arquivo de texto")
PREFIXO = "acervo://"
MAX_LINHAS_PLANILHA = 20000


def parece_texto(inicio: bytes) -> bool:
    """Arquivo de texto com extensão desconhecida? (sem bytes nulos e quase tudo legível)"""
    if not inicio:
        return False
    if b"\x00" in inicio:
        return False
    texto = _decodificar(inicio)
    legiveis = sum(c.isprintable() or c in "\n\r\t" for c in texto)
    return legiveis / max(len(texto), 1) > 0.95


def _ler_texto(arq: Path) -> str:
    return _decodificar(arq.read_bytes())


class _SemTags:
    """Tira as tags de um HTML/XML mantendo as quebras de parágrafo."""
    BLOCOS = re.compile(r"<(?:/p|br\s*/?|/div|/h\d|/li|/tr|text:p|/text:p|/text:h|text:line-break\s*/?)[^>]*>", re.I)

    @classmethod
    def limpar(cls, html: str) -> str:
        import html as h
        html = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
        html = re.sub(r"</(?:td|th|table:table-cell)>", " | ", html, flags=re.I)
        html = cls.BLOCOS.sub("\n", html)
        texto = h.unescape(re.sub(r"<[^>]+>", " ", html))
        linhas = (re.sub(r"[ \t]+", " ", l).strip(" |") for l in texto.splitlines())
        return "\n".join(l for l in linhas if l)


def _paginas_pdf(arq: Path) -> list[str]:
    from pypdf import PdfReader
    return [(p.extract_text() or "").strip() for p in PdfReader(str(arq)).pages]


def _juntar_paginas(textos: list[str]) -> str:
    return "\n\n".join(f"[página {i}]\n{t}" for i, t in enumerate(textos, 1) if t.strip())


def _ler_pdf(arq: Path) -> str:
    return _juntar_paginas(_paginas_pdf(arq))


def _ler_docx(arq: Path) -> str:
    import docx
    d = docx.Document(str(arq))
    partes = [p.text for p in d.paragraphs if p.text.strip()]
    for tabela in d.tables:
        for linha in tabela.rows:
            partes.append(" | ".join(c.text.strip() for c in linha.cells))
    return "\n".join(partes)


def _ler_doc(arq: Path) -> str:
    """Word antigo (.doc, 97-2003): leitura aproximada do texto guardado no arquivo."""
    import olefile
    with olefile.OleFileIO(str(arq)) as ole:
        dados = ole.openstream("WordDocument").read()
    candidatos = []
    for codif, padrao in (("utf-16-le", rb"(?:[\x20-\x7e\xa0-\xff\r\n\t]\x00){4,}"),
                          ("cp1252", rb"[\x20-\x7e\xa0-\xff\r\n\t]{4,}")):
        trechos = [m.decode(codif, errors="ignore") for m in re.findall(padrao, dados)]
        candidatos.append("\n".join(t.strip() for t in trechos if sum(c.isalpha() for c in t) >= 3))
    return max(candidatos, key=lambda t: sum(c.isalpha() for c in t)).replace("\r", "\n")


def _ler_xlsx(arq: Path) -> str:
    import openpyxl
    livro = openpyxl.load_workbook(str(arq), read_only=True, data_only=True)
    partes = []
    for aba in livro.worksheets:
        linhas = []
        for linha in aba.iter_rows(values_only=True):
            celulas = ["" if v is None else str(v).strip() for v in linha]
            if any(celulas):
                linhas.append(" | ".join(celulas).rstrip(" |"))
            if len(linhas) >= MAX_LINHAS_PLANILHA:
                break
        if linhas:
            partes.append(f"[planilha {aba.title}]\n" + "\n".join(linhas))
    livro.close()
    return "\n\n".join(partes)


def _ler_xls(arq: Path) -> str:
    import xlrd
    livro = xlrd.open_workbook(str(arq))
    partes = []
    for aba in livro.sheets():
        linhas = []
        for i in range(min(aba.nrows, MAX_LINHAS_PLANILHA)):
            celulas = [str(v).strip() for v in aba.row_values(i)]
            if any(celulas):
                linhas.append(" | ".join(celulas).rstrip(" |"))
        if linhas:
            partes.append(f"[planilha {aba.name}]\n" + "\n".join(linhas))
    return "\n\n".join(partes)


def _ler_pptx(arq: Path) -> str:
    from pptx import Presentation
    partes = []
    for i, slide in enumerate(Presentation(str(arq)).slides, 1):
        textos = []
        for forma in slide.shapes:
            if getattr(forma, "has_text_frame", False) and forma.text_frame.text.strip():
                textos.append(forma.text_frame.text.strip())
            if getattr(forma, "has_table", False):
                for linha in forma.table.rows:
                    textos.append(" | ".join(c.text.strip() for c in linha.cells))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
            textos.append("Anotações: " + slide.notes_slide.notes_text_frame.text.strip())
        if textos:
            partes.append(f"[slide {i}]\n" + "\n".join(textos))
    return "\n\n".join(partes)


def _ler_opendocument(arq: Path) -> str:
    import zipfile
    with zipfile.ZipFile(arq) as z:
        return _SemTags.limpar(z.read("content.xml").decode("utf-8", errors="ignore"))


def _ler_epub(arq: Path) -> str:
    import zipfile
    with zipfile.ZipFile(arq) as z:
        capitulos = sorted(n for n in z.namelist() if n.lower().endswith((".xhtml", ".html", ".htm")))
        return "\n\n".join(_SemTags.limpar(z.read(n).decode("utf-8", errors="ignore")) for n in capitulos)


def _ler_rtf(arq: Path) -> str:
    from striprtf.striprtf import rtf_to_text
    return rtf_to_text(_ler_texto(arq), errors="ignore")


def _ler_eml(arq: Path) -> str:
    from email import policy
    from email.parser import BytesParser
    msg = BytesParser(policy=policy.default).parsebytes(arq.read_bytes())
    cabecalho = "\n".join(f"{nome}: {msg[campo]}" for campo, nome in
                          (("subject", "Assunto"), ("from", "De"), ("to", "Para"), ("date", "Data")) if msg[campo])
    corpo = msg.get_body(preferencelist=("plain", "html"))
    texto = corpo.get_content() if corpo else ""
    if corpo and corpo.get_content_type() == "text/html":
        texto = _SemTags.limpar(texto)
    return f"{cabecalho}\n\n{texto}"


def _ler_msg(arq: Path) -> str:
    """E-mail salvo do Outlook (.msg)."""
    import olefile
    campos = {"0037": "Assunto", "0C1A": "De", "0E04": "Para", "1000": "Mensagem"}
    partes = []
    with olefile.OleFileIO(str(arq)) as ole:
        for cod, nome in campos.items():
            for tipo, codif in (("001F", "utf-16-le"), ("001E", "cp1252")):
                caminho = f"__substg1.0_{cod}{tipo}"
                if ole.exists(caminho):
                    valor = ole.openstream(caminho).read().decode(codif, errors="ignore").strip("\x00 ")
                    if valor:
                        partes.append(valor if nome == "Mensagem" else f"{nome}: {valor}")
                    break
    return "\n".join(partes)


def _ler_ipynb(arq: Path) -> str:
    nb = json.loads(_ler_texto(arq))
    return "\n\n".join("".join(c.get("source", "")) for c in nb.get("cells", []))


def _ler_html(arq: Path) -> str:
    import trafilatura
    html = _ler_texto(arq)
    return trafilatura.extract(html, include_tables=True) or _SemTags.limpar(html)


LEITORES: dict[str, Callable[[Path], str]] = {
    ".pdf": _ler_pdf, ".docx": _ler_docx, ".doc": _ler_doc, ".rtf": _ler_rtf,
    ".odt": _ler_opendocument, ".ods": _ler_opendocument, ".odp": _ler_opendocument,
    ".xlsx": _ler_xlsx, ".xlsm": _ler_xlsx, ".xls": _ler_xls, ".pptx": _ler_pptx,
    ".epub": _ler_epub, ".eml": _ler_eml, ".msg": _ler_msg, ".ipynb": _ler_ipynb,
    ".html": _ler_html, ".htm": _ler_html,
}


def extrair_texto(arq: Path) -> str:
    """Lê o texto de um arquivo conforme o tipo. Retorna "" se não souber ler."""
    ext = arq.suffix.lower()
    if ext in LEITORES:
        return LEITORES[ext](arq)
    if ext in EXTENSOES_TEXTO:
        return _ler_texto(arq)
    if ext not in BINARIOS:  # extensão desconhecida: se for texto, lê
        with open(arq, "rb") as f:
            if parece_texto(f.read(4096)):
                return _ler_texto(arq)
    return ""


def nome_seguro(nome: str) -> str:
    """Limpa um nome de arquivo vindo de fora (upload): sem pastas, sem caracteres estranhos."""
    # o iPhone e o Mac mandam "é" como duas letras (e + acento): junta antes de limpar
    nome = unicodedata.normalize("NFC", Path(nome.replace("\\", "/")).name).strip()
    nome = re.sub(r"[^\w.\- ()À-ÿ]", "_", nome)
    return nome.lstrip(".").rstrip(". ") or "arquivo"  # o Windows não aceita ponto no fim


@dataclass
class ResultadoSync:
    novos: int = 0
    atualizados: int = 0
    removidos: int = 0
    pendentes: int = 0
    trechos: int = 0
    erros: list[str] | None = None

    def resumo(self) -> str:
        r = (f"{self.novos} novos, {self.atualizados} atualizados, {self.removidos} removidos "
             f"({self.trechos} trechos indexados)")
        if self.pendentes:
            r += f"; {self.pendentes} imagens esperando o modelo de visão"
        if self.erros:
            r += f"; {len(self.erros)} com erro"
        return r


class Acervo:
    def __init__(self, pasta: Path, pasta_indice: Path, embedder: Embedder,
                 tamanho_trecho: int = 1200, sobreposicao: int = 200, tamanho_max_mb: float = 30,
                 colecao: str = "acervo", url_de: Callable[[str], str] | None = None,
                 extensoes: set[str] | None = None, visao=None):
        """`url_de` e `extensoes` permitem usar a mesma classe para outras pastas (ex.: o vault do Obsidian)."""
        pasta.mkdir(parents=True, exist_ok=True)
        self.pasta = pasta.resolve()
        pasta_indice.mkdir(parents=True, exist_ok=True)
        self.memoria = Memoria(pasta_indice, embedder, tamanho_trecho, sobreposicao, colecao=colecao)
        self._url = url_de or (lambda rel: PREFIXO + rel)
        self.extensoes = extensoes or EXTENSOES
        self.aceitar_texto = extensoes is None  # o Obsidian lê só .md; o acervo aceita qualquer texto
        self.visao = visao  # lê imagens e PDFs escaneados (astra.visao.Visao); None = não lê
        self.arq_estado = pasta_indice / "estado.json"
        self.tamanho_max = tamanho_max_mb * 1024 * 1024
        self.estado: dict[str, dict] = {}
        # upload, sincronização e apagar podem acontecer ao mesmo tempo (servidor web)
        self._trava = threading.RLock()
        if self.arq_estado.exists():
            self.estado = json.loads(self.arq_estado.read_text(encoding="utf-8"))

    def _salvar_estado(self) -> None:
        self.arq_estado.write_text(json.dumps(self.estado, ensure_ascii=False, indent=1), encoding="utf-8")

    def _relativo(self, arq: Path) -> str:
        return arq.relative_to(self.pasta).as_posix()

    def aceita(self, arq: Path, inicio: bytes | None = None) -> bool:
        """Formato conhecido, ou (no acervo) qualquer arquivo que seja texto."""
        ext = arq.suffix.lower()
        if ext in self.extensoes:
            return True
        if ext in IMAGENS:
            return self.visao is not None
        if not self.aceitar_texto or ext in BINARIOS:
            return False
        if inicio is None:
            try:
                with open(arq, "rb") as f:
                    inicio = f.read(4096)
            except OSError:
                return False
        return parece_texto(inicio)

    def arquivos(self) -> list[Path]:
        return sorted(p for p in self.pasta.rglob("*")
                      if p.is_file() and not any(parte.startswith(".") for parte in p.relative_to(self.pasta).parts)
                      and self.aceita(p))

    # ---------- indexação ----------
    def _indexar_arquivo(self, arq: Path) -> int:
        rel = self._relativo(arq)
        url = self._url(rel)
        self.memoria.remover(url)
        st = arq.stat()
        try:
            texto = normalizar(self._extrair(arq))
        except ModeloVisaoIndisponivel as e:
            # o modelo de visão ainda está chegando: guarda como pendente e relê depois
            self.estado[rel] = {"mtime": 0, "tamanho": st.st_size, "trechos": 0, "pendente": str(e)}
            self._salvar_estado()
            raise
        n = 0
        if texto:
            doc = Documento(url=url, titulo=rel, texto=texto, tema="acervo",
                            data_coleta=datetime.now(timezone.utc).isoformat(timespec="seconds"))
            n = self.memoria.adicionar(doc)
        self.estado[rel] = {"mtime": st.st_mtime, "tamanho": st.st_size, "trechos": n}
        self._salvar_estado()
        return n

    def _extrair(self, arq: Path) -> str:
        ext = arq.suffix.lower()
        if ext in IMAGENS:
            return self.visao.ler_imagem(arq) if self.visao else ""
        if ext == ".pdf" and self.visao:
            return self._ler_pdf_com_visao(arq)
        return extrair_texto(arq)

    def _ler_pdf_com_visao(self, arq: Path) -> str:
        """PDF página a página: as que têm texto são lidas direto; as escaneadas, pelo modelo de visão."""
        textos = _paginas_pdf(arq)
        vazias = [i for i, t in enumerate(textos) if len(t) < 20]
        if vazias:
            for i, t in self.visao.ler_paginas_pdf(arq, vazias).items():
                textos[i] = t
        return _juntar_paginas(textos)

    def _sincronizar(self, log: Callable[[str], None] = print) -> ResultadoSync:
        """Indexa arquivos novos/alterados e esquece os que foram apagados da pasta."""
        r = ResultadoSync(erros=[])
        vistos = set()
        for arq in self.arquivos():
            rel = self._relativo(arq)
            vistos.add(rel)
            st = arq.stat()
            antigo = self.estado.get(rel)
            if antigo and antigo["mtime"] == st.st_mtime and antigo["tamanho"] == st.st_size:
                continue
            if st.st_size > self.tamanho_max:
                r.erros.append(f"{rel}: maior que o limite ({st.st_size // 1024 // 1024} MB)")
                continue
            try:
                n = self._indexar_arquivo(arq)
            except ModeloVisaoIndisponivel as e:
                r.pendentes += 1
                log(f"  … {rel}: {e}")
                continue
            except Exception as e:
                r.erros.append(f"{rel}: {e}")
                log(f"  [yellow]erro em {rel}: {e}[/yellow]")
                continue
            r.trechos += n
            if antigo:
                r.atualizados += 1
            else:
                r.novos += 1
            log(f"  + {rel} ({n} trechos)")
        for rel in list(self.estado):
            if rel not in vistos:
                self.memoria.remover(self._url(rel))
                del self.estado[rel]
                r.removidos += 1
        self._salvar_estado()
        return r

    # ---------- uso ----------
    def buscar(self, pergunta: str, k: int = 4, distancia_maxima: float = 1.0) -> list[Trecho]:
        return self.memoria.buscar(pergunta, k, distancia_maxima)

    def listar(self) -> list[dict]:
        saida = []
        for arq in self.arquivos():
            rel = self._relativo(arq)
            st = arq.stat()
            info = self.estado.get(rel)
            indexado = bool(info and info["mtime"] == st.st_mtime and info["tamanho"] == st.st_size)
            saida.append({"caminho": rel, "tamanho": st.st_size,
                          "modificado": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                          "trechos": info["trechos"] if info else 0, "indexado": indexado,
                          **({"aviso": info["pendente"]} if info and info.get("pendente") else {})})
        return saida

    def caminho_seguro(self, relativo: str) -> Path:
        base = self.pasta.resolve()
        p = (base / relativo).resolve()
        if base != p and base not in p.parents:
            raise PermissionError("Fora da pasta do acervo.")
        return p

    def _guardar(self, nome: str, conteudo: bytes, subpasta: str = "") -> Path:
        """Salva um arquivo no acervo (upload ou nota) e já indexa. Não sobrescreve: numera."""
        destino_dir = self.caminho_seguro(subpasta) if subpasta else self.pasta
        destino_dir.mkdir(parents=True, exist_ok=True)
        nome = nome_seguro(nome)
        if not self.aceita(Path(nome), conteudo[:4096]):
            ext = Path(nome).suffix.lower() or "sem extensão"
            raise ValueError(f"O formato {ext} ainda não é lido pela ASTRA. Aceitos: {DESCRICAO_TIPOS}.")
        if len(conteudo) > self.tamanho_max:
            raise ValueError("Arquivo maior que o limite configurado (acervo.tamanho_max_mb).")
        destino = destino_dir / nome
        base, ext, i = destino.stem, destino.suffix, 2
        while destino.exists():
            destino = destino_dir / f"{base} ({i}){ext}"
            i += 1
        destino.write_bytes(conteudo)
        try:
            self._indexar_arquivo(destino)
        except ModeloVisaoIndisponivel:
            pass  # fica guardado e é lido quando o modelo de visão chegar
        return destino

    def _apagar(self, relativo: str) -> None:
        p = self.caminho_seguro(relativo)
        if not p.is_file():
            raise FileNotFoundError(relativo)
        p.unlink()
        rel = self._relativo(p)
        self.memoria.remover(self._url(rel))
        self.estado.pop(rel, None)
        self._salvar_estado()

    def total_trechos(self) -> int:
        return self.memoria.total()

    # ---------- versões seguras para threads ----------
    def indexar_arquivo(self, arq: Path) -> int:
        with self._trava:
            return self._indexar_arquivo(arq)

    def sincronizar(self, log: Callable[[str], None] = print) -> ResultadoSync:
        with self._trava:
            return self._sincronizar(log)

    def guardar(self, nome: str, conteudo: bytes, subpasta: str = "") -> Path:
        with self._trava:
            return self._guardar(nome, conteudo, subpasta)

    def ler(self, arq: Path) -> str:
        """Texto de um arquivo do acervo (o mesmo que vai para a memória)."""
        return normalizar(self._extrair(arq))

    def mover_indice(self, antes: str, depois: str) -> None:
        """Um arquivo (ou pasta) mudou de lugar: leva junto o que já foi lido."""
        with self._trava:
            for rel in list(self.estado):
                if rel == antes or rel.startswith(antes + "/"):
                    novo = depois + rel[len(antes):]
                    self.memoria.mover(self._url(rel), self._url(novo), novo)
                    self.estado[novo] = self.estado.pop(rel)
            self._salvar_estado()

    def apagar(self, relativo: str) -> None:
        with self._trava:
            self._apagar(relativo)
