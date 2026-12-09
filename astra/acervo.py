"""Acervo: a pasta de documentos da ASTRA (o seu "servidor local de informações").

Tudo o que você colocar na pasta do acervo (PDF, Word, planilhas CSV, textos, Markdown,
HTML, JSON, código...) é lido, dividido em trechos e indexado numa memória vetorial
separada. A ASTRA consulta o acervo sozinha quando a pergunta tem a ver com ele e
cita o arquivo de onde tirou a informação.

A pasta pode ficar em qualquer lugar: dentro do projeto (padrão: `acervo/`), em outro
disco ou numa pasta compartilhada da rede (ex.: um NAS, `\\\\SERVIDOR\\documentos`).
"""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from astra.coletor import Documento
from astra.memoria import Embedder, Memoria, Trecho
from astra.textos import normalizar

EXTENSOES_TEXTO = {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".log", ".py", ".js", ".ts",
                   ".java", ".cs", ".sql", ".yaml", ".yml", ".ini", ".xml"}
EXTENSOES = EXTENSOES_TEXTO | {".pdf", ".docx", ".html", ".htm"}
PREFIXO = "acervo://"


def extrair_texto(arq: Path) -> str:
    """Lê o texto de um arquivo conforme o tipo. Retorna "" se não souber ler."""
    ext = arq.suffix.lower()
    if ext in EXTENSOES_TEXTO:
        return arq.read_text(encoding="utf-8", errors="ignore")
    if ext == ".pdf":
        from pypdf import PdfReader
        leitor = PdfReader(str(arq))
        paginas = []
        for i, pagina in enumerate(leitor.pages, 1):
            t = (pagina.extract_text() or "").strip()
            if t:
                paginas.append(f"[página {i}]\n{t}")
        return "\n\n".join(paginas)
    if ext == ".docx":
        import docx
        d = docx.Document(str(arq))
        partes = [p.text for p in d.paragraphs if p.text.strip()]
        for tabela in d.tables:
            for linha in tabela.rows:
                partes.append(" | ".join(c.text.strip() for c in linha.cells))
        return "\n".join(partes)
    if ext in (".html", ".htm"):
        import trafilatura
        html = arq.read_text(encoding="utf-8", errors="ignore")
        return trafilatura.extract(html, include_tables=True) or ""
    return ""


def nome_seguro(nome: str) -> str:
    """Limpa um nome de arquivo vindo de fora (upload): sem pastas, sem caracteres estranhos."""
    nome = Path(nome.replace("\\", "/")).name.strip()
    nome = re.sub(r"[^\w.\- ()À-ÿ]", "_", nome)
    return nome.lstrip(".") or "arquivo"


@dataclass
class ResultadoSync:
    novos: int = 0
    atualizados: int = 0
    removidos: int = 0
    trechos: int = 0
    erros: list[str] | None = None

    def resumo(self) -> str:
        r = (f"{self.novos} novos, {self.atualizados} atualizados, {self.removidos} removidos "
             f"({self.trechos} trechos indexados)")
        if self.erros:
            r += f"; {len(self.erros)} com erro"
        return r


class Acervo:
    def __init__(self, pasta: Path, pasta_indice: Path, embedder: Embedder,
                 tamanho_trecho: int = 1200, sobreposicao: int = 200, tamanho_max_mb: float = 30,
                 colecao: str = "acervo", url_de: Callable[[str], str] | None = None,
                 extensoes: set[str] | None = None):
        """`url_de` e `extensoes` permitem usar a mesma classe para outras pastas (ex.: o vault do Obsidian)."""
        pasta.mkdir(parents=True, exist_ok=True)
        self.pasta = pasta.resolve()
        pasta_indice.mkdir(parents=True, exist_ok=True)
        self.memoria = Memoria(pasta_indice, embedder, tamanho_trecho, sobreposicao, colecao=colecao)
        self._url = url_de or (lambda rel: PREFIXO + rel)
        self.extensoes = extensoes or EXTENSOES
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

    def arquivos(self) -> list[Path]:
        return sorted(p for p in self.pasta.rglob("*")
                      if p.is_file() and p.suffix.lower() in self.extensoes
                      and not any(parte.startswith(".") for parte in p.relative_to(self.pasta).parts))

    # ---------- indexação ----------
    def _indexar_arquivo(self, arq: Path) -> int:
        rel = self._relativo(arq)
        url = self._url(rel)
        self.memoria.remover(url)
        texto = normalizar(extrair_texto(arq))
        n = 0
        if texto:
            doc = Documento(url=url, titulo=rel, texto=texto, tema="acervo",
                            data_coleta=datetime.now(timezone.utc).isoformat(timespec="seconds"))
            n = self.memoria.adicionar(doc)
        st = arq.stat()
        self.estado[rel] = {"mtime": st.st_mtime, "tamanho": st.st_size, "trechos": n}
        self._salvar_estado()
        return n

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
                          "trechos": info["trechos"] if info else 0, "indexado": indexado})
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
        if Path(nome).suffix.lower() not in self.extensoes:
            raise ValueError(f"Tipo de arquivo não suportado. Aceitos: {', '.join(sorted(self.extensoes))}")
        if len(conteudo) > self.tamanho_max:
            raise ValueError("Arquivo maior que o limite configurado (acervo.tamanho_max_mb).")
        destino = destino_dir / nome
        base, ext, i = destino.stem, destino.suffix, 2
        while destino.exists():
            destino = destino_dir / f"{base} ({i}){ext}"
            i += 1
        destino.write_bytes(conteudo)
        self._indexar_arquivo(destino)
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

    def apagar(self, relativo: str) -> None:
        with self._trava:
            self._apagar(relativo)
