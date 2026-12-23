"""Memória de longo prazo: banco vetorial (Chroma) com o que a ASTRA aprendeu."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from astra.coletor import Documento
from astra.textos import dividir_em_trechos, hash_texto

Embedder = Callable[[list[str]], list[list[float]]]


@dataclass
class Trecho:
    texto: str
    url: str
    titulo: str
    tema: str
    distancia: float


class Memoria:
    def __init__(self, pasta: Path, embedder: Embedder, tamanho_trecho: int = 1200,
                 sobreposicao: int = 200, colecao: str = "conhecimento"):
        import chromadb
        from chromadb.config import Settings

        self.cliente = chromadb.PersistentClient(path=str(pasta),
                                                 settings=Settings(anonymized_telemetry=False))
        self.colecao = self.cliente.get_or_create_collection(
            colecao, metadata={"hnsw:space": "cosine"})
        self.embedder = embedder
        self.tamanho = tamanho_trecho
        self.sobreposicao = sobreposicao

    def adicionar(self, doc: Documento) -> int:
        trechos = dividir_em_trechos(doc.texto, self.tamanho, self.sobreposicao)
        if not trechos:
            return 0
        # o título vai junto no texto indexado: melhora a busca
        textos_idx = [f"{doc.titulo}\n\n{t}" for t in trechos]
        vetores = self.embedder(textos_idx)
        ids = [f"{hash_texto(doc.url)}-{i}" for i in range(len(trechos))]
        metas = [{"url": doc.url, "titulo": doc.titulo[:300], "tema": doc.tema,
                  "data_coleta": doc.data_coleta, "parte": i} for i in range(len(trechos))]
        self.colecao.upsert(ids=ids, embeddings=vetores, documents=trechos, metadatas=metas)
        return len(trechos)

    def adicionar_texto(self, texto: str, titulo: str, origem: str = "manual", tema: str = "pessoal") -> int:
        """Ensina algo diretamente (ex.: um arquivo seu, uma nota)."""
        from datetime import datetime, timezone
        doc = Documento(url=origem, titulo=titulo, texto=texto, tema=tema,
                        data_coleta=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        return self.adicionar(doc)

    def buscar(self, pergunta: str, k: int = 5, distancia_maxima: float = 1.0) -> list[Trecho]:
        if self.colecao.count() == 0:
            return []
        vetor = self.embedder([pergunta])[0]
        r = self.colecao.query(query_embeddings=[vetor], n_results=min(k, self.colecao.count()))
        trechos = []
        for texto, meta, dist in zip(r["documents"][0], r["metadatas"][0], r["distances"][0]):
            if dist <= distancia_maxima:
                trechos.append(Trecho(texto, meta.get("url", ""), meta.get("titulo", ""),
                                      meta.get("tema", ""), float(dist)))
        return trechos

    def remover(self, url: str) -> None:
        """Apaga todos os trechos de uma origem (para reindexar ou esquecer um documento)."""
        self.colecao.delete(where={"url": url})

    def mover(self, url: str, nova: str, titulo: str) -> int:
        """O documento mudou de lugar: reaproveita os vetores em vez de ler tudo de novo."""
        r = self.colecao.get(where={"url": url}, include=["embeddings", "documents", "metadatas"])
        if not r["ids"]:
            return 0
        metas = [{**m, "url": nova, "titulo": titulo[:300]} for m in r["metadatas"]]
        ids = [f"{hash_texto(nova)}-{m['parte']}" for m in metas]
        self.remover(nova)
        self.colecao.upsert(ids=ids, embeddings=r["embeddings"], documents=r["documents"], metadatas=metas)
        self.remover(url)
        return len(ids)

    def total(self) -> int:
        return self.colecao.count()

    def todos_trechos(self, limite: int | None = None) -> list[dict]:
        r = self.colecao.get(limit=limite, include=["documents", "metadatas"])
        return [{"texto": t, **m} for t, m in zip(r["documents"], r["metadatas"])]


def formatar_contexto(trechos: list[Trecho]) -> str:
    if not trechos:
        return ""
    partes = []
    for i, t in enumerate(trechos, 1):
        partes.append(f"[{i}] {t.titulo} ({t.url})\n{t.texto}")
    return "\n\n---\n\n".join(partes)
