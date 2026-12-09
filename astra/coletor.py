"""Coletor web: busca páginas sobre os temas configurados e extrai o texto limpo."""
from __future__ import annotations

import json
import sqlite3
import time
import urllib.request
import urllib.robotparser
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable
from urllib.parse import urlparse

from astra.textos import hash_texto, normalizar

USER_AGENT = "ASTRA-bot/0.1 (IA pessoal local; uso educacional)"


@dataclass
class Documento:
    url: str
    titulo: str
    texto: str
    tema: str
    data_coleta: str
    autor: str = ""
    data_publicacao: str = ""

    @property
    def id(self) -> str:
        return hash_texto(self.url)


class Registro:
    """Banco SQLite que lembra quais URLs/conteúdos já foram coletados."""

    def __init__(self, caminho: Path):
        self.con = sqlite3.connect(str(caminho))
        self.con.execute(
            """CREATE TABLE IF NOT EXISTS documentos (
                   url TEXT PRIMARY KEY, titulo TEXT, tema TEXT,
                   hash_conteudo TEXT, data_coleta TEXT, trechos INTEGER DEFAULT 0)"""
        )
        self.con.execute("CREATE INDEX IF NOT EXISTS idx_hash ON documentos(hash_conteudo)")
        self.con.commit()

    def ja_tem_url(self, url: str) -> bool:
        return self.con.execute("SELECT 1 FROM documentos WHERE url=?", (url,)).fetchone() is not None

    def ja_tem_conteudo(self, h: str) -> bool:
        return self.con.execute("SELECT 1 FROM documentos WHERE hash_conteudo=?", (h,)).fetchone() is not None

    def salvar(self, doc: Documento, trechos: int) -> None:
        self.con.execute(
            "INSERT OR REPLACE INTO documentos VALUES (?,?,?,?,?,?)",
            (doc.url, doc.titulo, doc.tema, hash_texto(doc.texto), doc.data_coleta, trechos),
        )
        self.con.commit()

    def estatisticas(self) -> dict:
        total = self.con.execute("SELECT COUNT(*), COALESCE(SUM(trechos),0) FROM documentos").fetchone()
        por_tema = self.con.execute(
            "SELECT tema, COUNT(*) FROM documentos GROUP BY tema ORDER BY 2 DESC"
        ).fetchall()
        ultima = self.con.execute("SELECT MAX(data_coleta) FROM documentos").fetchone()[0]
        return {"documentos": total[0], "trechos": total[1], "por_tema": por_tema, "ultima_coleta": ultima}


class Coletor:
    def __init__(self, cfg_coleta: dict, registro: Registro, pasta_bruta: Path,
                 log: Callable[[str], None] = print):
        self.cfg = cfg_coleta
        self.registro = registro
        self.pasta_bruta = pasta_bruta
        self.pasta_bruta.mkdir(parents=True, exist_ok=True)
        self.log = log
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    # ---------- busca ----------
    def buscar_links(self, consulta: str, maximo: int) -> list[dict]:
        from ddgs import DDGS

        resultados: list[dict] = []
        regiao = self.cfg.get("regiao", "br-pt")
        try:
            with DDGS() as d:
                for r in d.text(consulta, region=regiao, max_results=maximo) or []:
                    resultados.append({"url": r.get("href"), "titulo": r.get("title", "")})
                if self.cfg.get("incluir_noticias"):
                    for r in d.news(consulta, region=regiao, max_results=max(2, maximo // 2)) or []:
                        resultados.append({"url": r.get("url"), "titulo": r.get("title", "")})
        except Exception as e:  # rede, limite de taxa etc.
            self.log(f"[yellow]Busca falhou para '{consulta}': {e}")
        vistos, unicos = set(), []
        for r in resultados:
            if r["url"] and r["url"] not in vistos:
                vistos.add(r["url"])
                unicos.append(r)
        return unicos

    # ---------- regras ----------
    def dominio_bloqueado(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return any(host == d or host.endswith("." + d) for d in self.cfg.get("dominios_bloqueados", []))

    def permitido_pelo_robots(self, url: str) -> bool:
        if not self.cfg.get("respeitar_robots_txt", True):
            return True
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            rp.set_url(base + "/robots.txt")
            try:
                req = urllib.request.Request(base + "/robots.txt", headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    rp.parse(resp.read().decode("utf-8", "ignore").splitlines())
                self._robots[base] = rp
            except Exception:
                self._robots[base] = None  # sem robots.txt acessível = permitido
        rp = self._robots[base]
        return True if rp is None else rp.can_fetch(USER_AGENT, url)

    # ---------- download e extração ----------
    def baixar(self, url: str, tema: str, titulo_busca: str = "") -> Documento | None:
        import trafilatura
        from trafilatura.settings import use_config

        conf = use_config()
        conf.set("DEFAULT", "DOWNLOAD_TIMEOUT", str(self.cfg.get("timeout", 20)))
        conf.set("DEFAULT", "USER_AGENTS", USER_AGENT)
        html = trafilatura.fetch_url(url, config=conf)
        if not html:
            return None
        res = trafilatura.bare_extraction(html, url=url, include_comments=False,
                                          include_tables=True, favor_precision=True,
                                          with_metadata=True, config=conf)
        if not res:
            return None
        dados = res.as_dict() if hasattr(res, "as_dict") else dict(res)
        texto = normalizar(dados.get("text") or "")
        if len(texto) < self.cfg.get("tamanho_minimo_texto", 400):
            return None
        return Documento(
            url=url,
            titulo=dados.get("title") or titulo_busca or url,
            texto=texto,
            tema=tema,
            data_coleta=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            autor=dados.get("author") or "",
            data_publicacao=dados.get("date") or "",
        )

    def coletar_urls(self, itens: Iterable[dict], tema: str, forcar: bool = False) -> list[Documento]:
        novos: list[Documento] = []
        pausa = float(self.cfg.get("pausa_entre_requisicoes", 1.5))
        for item in itens:
            url = item["url"]
            if self.dominio_bloqueado(url):
                continue
            if not forcar and self.registro.ja_tem_url(url):
                continue
            if not self.permitido_pelo_robots(url):
                self.log(f"  robots.txt não permite: {url}")
                continue
            try:
                doc = self.baixar(url, tema, item.get("titulo", ""))
            except Exception as e:
                self.log(f"  erro em {url}: {e}")
                doc = None
            time.sleep(pausa)
            if not doc:
                continue
            if self.registro.ja_tem_conteudo(hash_texto(doc.texto)):
                continue
            self._guardar_bruto(doc)
            novos.append(doc)
            self.log(f"  + {doc.titulo[:80]}")
        return novos

    def coletar_tema(self, tema: str, maximo: int | None = None) -> list[Documento]:
        maximo = maximo or int(self.cfg.get("resultados_por_tema", 8))
        self.log(f"[bold]Tema:[/bold] {tema}")
        return self.coletar_urls(self.buscar_links(tema, maximo), tema)

    def _guardar_bruto(self, doc: Documento) -> None:
        dia = doc.data_coleta[:10]
        with open(self.pasta_bruta / f"{dia}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(doc), ensure_ascii=False) + "\n")
