"""NAS da ASTRA: a sua nuvem particular, na mesma pasta do acervo.

Guarda QUALQUER tipo de arquivo (vídeo, zip, foto, instalador...), com pastas, mover, renomear,
lixeira e download. O que a ASTRA souber ler também entra na memória dela, em segundo plano:
quem está mandando arquivos nunca espera a leitura terminar.
"""
from __future__ import annotations

import json
import mimetypes
import os
import queue
import re
import secrets
import shutil
import tempfile
import threading
import unicodedata
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import BinaryIO, Callable

from astra.acervo import Acervo, nome_seguro
from astra.visao import IMAGENS, abrir_imagem, codificar

LIXEIRA = ".lixeira"
ENVIOS = ".envios"
FOLGA_DISCO = 1024 ** 3  # deixa pelo menos 1 GB livre no disco
TIPOS = {
    "imagem": IMAGENS,
    "video": {".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v"},
    "audio": {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac", ".opus"},
    "pdf": {".pdf"},
    "planilha": {".xlsx", ".xlsm", ".xls", ".ods", ".csv", ".tsv"},
    "compactado": {".zip", ".rar", ".7z", ".gz", ".tar"},
}
# só estes abrem dentro do navegador. HTML e SVG podem conter código que rodaria com a senha da ASTRA:
# eles (e todo o resto) são sempre baixados.
ABRE_NO_NAVEGADOR = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".pdf", ".txt", ".md", ".csv", ".log",
                     ".mp4", ".webm", ".mov", ".m4v", ".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac", ".opus"}


def tipo_de(nome: str) -> str:
    ext = Path(nome).suffix.lower()
    return next((t for t, exts in TIPOS.items() if ext in exts), "documento")


def como_servir(nome: str) -> tuple[str, str]:
    """(media type, "inline" ou "attachment") seguros para mandar um arquivo ao navegador."""
    ext = Path(nome).suffix.lower()
    if ext not in ABRE_NO_NAVEGADOR:
        return "application/octet-stream", "attachment"
    if ext in {".txt", ".md", ".csv", ".log"}:
        return "text/plain; charset=utf-8", "inline"
    return mimetypes.guess_type(nome)[0] or "application/octet-stream", "inline"


def sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.casefold()) if not unicodedata.combining(c))


class Nas:
    def __init__(self, acervo: Acervo, pasta_dados: Path, tamanho_max_gb: float = 10, dias_lixeira: int = 30,
                 log: Callable[[str], None] = print):
        self.acervo = acervo
        self.raiz = acervo.pasta
        self.pasta_miniaturas = pasta_dados / "miniaturas"
        self.tamanho_max = int(tamanho_max_gb * 1024 ** 3)
        self.dias_lixeira = dias_lixeira
        self.log = log
        self._trava = threading.RLock()       # mexer nos arquivos (rápido)
        self._fila: queue.Queue = queue.Queue()  # leitura para a memória (lenta, em segundo plano)
        self._leitor: threading.Thread | None = None
        shutil.rmtree(self.raiz / ENVIOS, ignore_errors=True)  # envios que ficaram pela metade

    # ---------------- caminhos ----------------
    def caminho(self, relativo: str) -> Path:
        """Caminho dentro da NAS. Recusa sair da pasta e recusa pastas internas (.lixeira, .envios)."""
        p = self.acervo.caminho_seguro((relativo or "").strip().strip("/\\"))
        if any(parte.startswith(".") for parte in p.relative_to(self.raiz).parts):
            raise PermissionError("Pasta interna da ASTRA.")
        return p

    def _item(self, relativo: str) -> Path:
        p = self.caminho(relativo)
        if p == self.raiz:
            raise PermissionError("Essa é a pasta principal da NAS.")
        if not p.exists():
            raise FileNotFoundError(relativo)
        return p

    def _rel(self, p: Path) -> str:
        return "" if p == self.raiz else p.relative_to(self.raiz).as_posix()

    @staticmethod
    def _livre(destino: Path) -> Path:
        """Nunca sobrescreve: "foto.jpg" vira "foto (2).jpg"."""
        base, ext, i, p = destino.stem, destino.suffix, 2, destino
        while p.exists():
            p = destino.with_name(f"{base} ({i}){ext}")
            i += 1
        return p

    # ---------------- ver ----------------
    def _info(self, p: Path) -> dict:
        rel, st = self._rel(p), p.stat()
        lido = self.acervo.estado.get(rel)
        info = {"nome": p.name, "caminho": rel, "tamanho": st.st_size, "tipo": tipo_de(p.name),
                "modificado": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds")}
        if lido and lido["mtime"] == st.st_mtime and lido["tamanho"] == st.st_size:
            info["leitura"] = "lido" if lido["trechos"] else "guardado"
        elif st.st_size > self.acervo.tamanho_max or not self.acervo.aceita(p):
            info["leitura"] = "guardado"  # fica na NAS, mas não é um formato que ela leia
        else:
            info["leitura"] = "pendente"
            if lido and lido.get("pendente"):
                info["aviso"] = lido["pendente"]
        return info

    def listar(self, pasta: str = "") -> dict:
        p = self.caminho(pasta)
        if not p.is_dir():
            raise FileNotFoundError(pasta)
        pastas, arquivos = [], []
        for item in p.iterdir():
            if item.name.startswith("."):
                continue
            try:
                if item.is_dir():
                    pastas.append({"nome": item.name, "caminho": self._rel(item),
                                   "itens": sum(1 for x in item.iterdir() if not x.name.startswith("."))})
                else:
                    arquivos.append(self._info(item))
            except OSError:  # sumiu ou sem permissão enquanto listava
                continue
        ordem = lambda x: sem_acento(x["nome"])
        return {"pasta": self._rel(p), "pastas": sorted(pastas, key=ordem), "arquivos": sorted(arquivos, key=ordem),
                "disco": self.disco()}

    def disco(self) -> dict:
        d = shutil.disk_usage(self.raiz)
        return {"total": d.total, "livre": d.free}

    def _todos(self):
        """Todos os arquivos visíveis, sem entrar nas pastas internas."""
        for base, pastas, nomes in os.walk(self.raiz):
            pastas[:] = [d for d in pastas if not d.startswith(".")]
            for n in nomes:
                if not n.startswith("."):
                    yield Path(base) / n

    def procurar(self, termo: str, maximo: int = 50) -> list[dict]:
        """Procura pelo nome (sem ligar para acento e maiúscula). Todas as palavras precisam aparecer."""
        palavras = sem_acento(termo).split()
        achados = []
        if palavras:
            for p in self._todos():
                if all(w in sem_acento(self._rel(p)) for w in palavras):
                    achados.append(self._info(p))
                    if len(achados) >= maximo:
                        break
        return achados

    def citados(self, texto: str, maximo: int = 4) -> list[Path]:
        """Arquivos que o texto cita pelo nome completo, com a extensão ("contrato.pdf")."""
        t = sem_acento(texto)
        if "." not in t:
            return []
        return [p for p in self._todos() if p.suffix
                and re.search(rf"(?<![\w.-]){re.escape(sem_acento(p.name))}(?![\w-])", t)][:maximo]

    # ---------------- guardar e organizar ----------------
    def salvar(self, nome: str, dados: BinaryIO, pasta: str = "") -> Path:
        """Grava em pedaços (vídeo grande não enche a memória) e só aparece na NAS quando chegou inteiro."""
        destino_dir = self.caminho(pasta)
        envios = self.raiz / ENVIOS
        envios.mkdir(exist_ok=True)
        tmp = envios / secrets.token_hex(8)
        limite = min(self.tamanho_max, self.disco()["livre"] - FOLGA_DISCO)
        try:
            total = 0
            with open(tmp, "wb") as f:
                while bloco := dados.read(1024 * 1024):
                    total += len(bloco)
                    if total > limite:
                        raise ValueError("não cabe: passa do limite da NAS (nas.tamanho_max_gb) ou do espaço livre do disco")
                    f.write(bloco)
            with self._trava:
                destino_dir.mkdir(parents=True, exist_ok=True)
                destino = self._livre(destino_dir / nome_seguro(nome))
                os.replace(tmp, destino)
        finally:
            tmp.unlink(missing_ok=True)
        self.ler_novidades()
        return destino

    def criar_pasta(self, nome: str, dentro: str = "") -> str:
        with self._trava:
            p = self._livre(self.caminho(dentro) / nome_seguro(nome))
            p.mkdir(parents=True)
            return self._rel(p)

    def mover(self, origem: str, pasta: str | None = None, nome: str | None = None) -> str:
        """Muda de pasta e/ou de nome. A memória do arquivo vai junto, sem precisar reler."""
        with self._trava:
            de = self._item(origem)
            destino_dir = de.parent if pasta is None else self.caminho(pasta)
            if destino_dir == de or de in destino_dir.parents:
                raise ValueError("Não dá para mover uma pasta para dentro dela mesma.")
            novo = de.name
            if nome:
                novo = nome_seguro(nome)
                if de.is_file() and not Path(novo).suffix:
                    novo += de.suffix  # renomeou sem a extensão: mantém a original
            alvo = destino_dir / novo
            if alvo == de:
                return self._rel(de)
            destino_dir.mkdir(parents=True, exist_ok=True)
            # no Windows, "Foto.jpg" -> "foto.jpg" é o mesmo arquivo: não numera
            if not (alvo.exists() and alvo.samefile(de)):
                alvo = self._livre(alvo)
            antes = self._rel(de)
            os.replace(de, alvo)
            depois = self._rel(alvo)
        self._agendar(lambda: self.acervo.mover_indice(antes, depois))
        self.ler_novidades()
        return depois

    # ---------------- lixeira ----------------
    def _ficha(self, ident: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{16}", ident or ""):
            raise FileNotFoundError(ident)
        return self.raiz / LIXEIRA / f"{ident}.json"

    def apagar(self, relativo: str) -> str:
        """Vai para a lixeira (dá para restaurar)."""
        with self._trava:
            p = self._item(relativo)
            ident = secrets.token_hex(8)
            ficha = self._ficha(ident)
            ficha.parent.mkdir(exist_ok=True)
            ficha.write_text(json.dumps({"id": ident, "nome": p.name, "de": self._rel(p), "pasta": p.is_dir(),
                                         "quando": datetime.now().isoformat(timespec="seconds")},
                                        ensure_ascii=False), encoding="utf-8")
            try:
                os.replace(p, ficha.with_suffix(".item"))
            except OSError:  # aberto em outro programa: nada mudou
                ficha.unlink(missing_ok=True)
                raise
        self.ler_novidades()
        return ident

    def lixeira(self) -> list[dict]:
        itens = []
        for f in (self.raiz / LIXEIRA).glob("*.json"):
            try:
                itens.append(json.loads(f.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
        return sorted(itens, key=lambda i: i["quando"], reverse=True)

    def restaurar(self, ident: str) -> str:
        with self._trava:
            ficha = self._ficha(ident)
            if not ficha.is_file():
                raise FileNotFoundError(ident)
            alvo = self.caminho(json.loads(ficha.read_text(encoding="utf-8"))["de"])
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo = self._livre(alvo)
            os.replace(ficha.with_suffix(".item"), alvo)
            ficha.unlink()
        self.ler_novidades()
        return self._rel(alvo)

    def esvaziar_lixeira(self, mais_velhos_que_dias: int = 0) -> int:
        """Apaga de vez. Com dias > 0, só o que está na lixeira há mais tempo que isso."""
        corte = (datetime.now() - timedelta(days=mais_velhos_que_dias)).isoformat(timespec="seconds")
        n = 0
        with self._trava:
            for i in self.lixeira():
                if mais_velhos_que_dias and i["quando"] > corte:
                    continue
                ficha = self._ficha(i["id"])
                item = ficha.with_suffix(".item")
                try:
                    shutil.rmtree(item) if item.is_dir() else item.unlink(missing_ok=True)
                    ficha.unlink()
                    n += 1
                except OSError as e:
                    self.log(f"[yellow]lixeira: não consegui apagar {i['nome']}: {e}[/yellow]")
        return n

    # ---------------- baixar e miniaturas ----------------
    def compactar(self, relativo: str) -> Path:
        """Pasta -> .zip temporário (quem chama apaga depois de enviar)."""
        p = self.caminho(relativo)
        if not p.is_dir():
            raise FileNotFoundError(relativo)
        fd, nome = tempfile.mkstemp(suffix=".zip", prefix="astra-")
        os.close(fd)
        try:
            with zipfile.ZipFile(nome, "w", zipfile.ZIP_STORED, allowZip64=True, strict_timestamps=False) as z:
                for arq in self._todos():
                    if p in arq.parents:
                        z.write(arq, arq.relative_to(p).as_posix())
        except BaseException:
            os.unlink(nome)
            raise
        return Path(nome)

    def miniatura(self, relativo: str) -> Path:
        """Miniatura JPEG de uma foto, guardada para a próxima vez."""
        import hashlib
        p = self._item(relativo)
        if p.suffix.lower() not in IMAGENS:
            raise ValueError("não é imagem")
        st = p.stat()
        chave = hashlib.sha256(f"{self._rel(p)}|{st.st_mtime_ns}|{st.st_size}".encode()).hexdigest()[:32]
        arq = self.pasta_miniaturas / f"{chave}.jpg"
        if not arq.is_file():
            self.pasta_miniaturas.mkdir(parents=True, exist_ok=True)
            tmp = arq.with_name(f"{chave}-{secrets.token_hex(4)}.tmp")
            tmp.write_bytes(codificar(abrir_imagem(p.read_bytes()), 320, "jpg"))
            os.replace(tmp, arq)
        return arq

    # ---------------- leitura em segundo plano ----------------
    @property
    def lendo(self) -> bool:
        return self._fila.unfinished_tasks > 0

    def _agendar(self, tarefa: Callable[[], object]) -> None:
        with self._trava:
            self._fila.put(tarefa)
            if not self._leitor:
                self._leitor = threading.Thread(target=self._trabalhar, daemon=True, name="nas-leitura")
                self._leitor.start()

    def ler_novidades(self) -> None:
        if self._sincronizar not in self._fila.queue:  # várias mudanças seguidas = uma leitura só
            self._agendar(self._sincronizar)

    def _sincronizar(self) -> None:
        self.acervo.sincronizar(log=self.log)

    def _trabalhar(self) -> None:
        while True:
            tarefa = self._fila.get()
            try:
                tarefa()
            except Exception as e:  # Ollama fechado, por exemplo: o arquivo já está guardado
                self.log(f"[yellow]NAS: ainda não consegui ler os arquivos novos: {e}[/yellow]")
            finally:
                self._fila.task_done()

    def esperar_leitura(self) -> None:
        self._fila.join()
