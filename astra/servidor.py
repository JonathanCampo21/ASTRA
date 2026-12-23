"""Servidor local da ASTRA: interface visual no navegador, modo TV e API do acervo.

    python -m astra servidor            -> abre http://localhost:8800

Por padrão só aceita conexões do próprio computador. Para usar pelo celular, pela TV ou
por outro PC da casa, ponha uma `servidor.senha` no config.yaml e rode com `--rede`.
Cada aparelho tem a sua conversa; quem abre a mesma conversa vê tudo ao vivo (a TV acompanha todas).
"""
from __future__ import annotations

import asyncio
import json
import re
import queue
import secrets
import threading
import time
from contextlib import asynccontextmanager
from urllib.parse import unquote
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from astra import __version__
from astra.acervo import PREFIXO
from astra.nas import como_servir

PASTA_WEB = Path(__file__).resolve().parent / "web"
LOCAIS = {"127.0.0.1", "localhost", "::1"}
SEM_CACHE = {"Cache-Control": "no-store"}


class Mensagem(BaseModel):
    mensagem: str = ""
    conversa: str | None = None  # id da conversa deste aparelho; sem ele, começa uma nova
    imagens: list[str] = []      # imagens coladas no chat (data URL ou base64)
    claude: bool = False         # botão Claude: esta mensagem vai para o Claude


MAX_IMAGENS = 4
MAX_BYTES_IMAGEM = 15 * 1024 * 1024


def decodificar_imagem(dado: str) -> bytes:
    """Aceita data URL (data:image/png;base64,...) ou base64 puro."""
    import base64
    if dado.startswith("data:"):
        dado = dado.split(",", 1)[1] if "," in dado else ""
    try:
        b = base64.b64decode(dado, validate=False)
    except Exception as e:
        raise ValueError("imagem inválida") from e
    if not b:
        raise ValueError("imagem vazia")
    if len(b) > MAX_BYTES_IMAGEM:
        raise ValueError("imagem grande demais (máx. 15 MB)")
    return b


def miniatura(img, lado: int = 360) -> str:
    """Miniatura JPEG em data URL, para a imagem continuar aparecendo no histórico."""
    import base64
    from astra.visao import codificar
    return "data:image/jpeg;base64," + base64.b64encode(codificar(img, lado, "jpg")).decode()


def historico_para_modelo(mensagens: list[dict]) -> list[dict]:
    """O que vai para o modelo: o texto e, se houve imagem, o que a ASTRA leu nela (sem as miniaturas)."""
    saida = []
    for m in mensagens:
        conteudo = m.get("content", "")
        if m.get("contexto"):
            conteudo = f"{conteudo}\n\n{m['contexto']}".strip()
        saida.append({"role": m["role"], "content": conteudo})
    return saida


class Titulo(BaseModel):
    titulo: str


class TextoFalado(BaseModel):
    texto: str


class NovaPasta(BaseModel):
    nome: str
    dentro: str = ""


class Mudanca(BaseModel):
    caminho: str
    pasta: str | None = None  # None = continua onde está; "" = pasta principal
    nome: str | None = None


class EscolhaVoz(BaseModel):
    nome: str | None = None
    ritmo: str | None = None


INTERVALO_LEMBRETES = 5.0  # segundos entre uma conferida e outra


def _fonte(t) -> dict:
    do_acervo = t.url.startswith(PREFIXO)
    tipo = "acervo" if do_acervo else "obsidian" if t.url.startswith("obsidian://") else "web"
    return {"titulo": t.titulo, "url": t.url, "acervo": do_acervo, "tipo": tipo,
            "caminho": t.url[len(PREFIXO):] if do_acervo else None,
            "distancia": round(t.distancia, 3)}


def fontes_citadas(texto: str, trechos) -> list[dict]:
    """Só as fontes que a resposta usou de fato (marcadas como [n]); sem marca, nenhuma aparece."""
    usadas = {int(n) for n in re.findall(r"\[(\d{1,2})\](?!\()", texto)}
    vistas, saida = set(), []
    for i, t in enumerate(trechos, 1):
        if i in usadas and t.url not in vistas:
            vistas.add(t.url)
            saida.append(_fonte(t))
    return saida


def tipo_aparelho(user_agent: str) -> str:
    ua = (user_agent or "").lower()
    if any(x in ua for x in ("smart-tv", "smarttv", "tizen", "webos", "web0s", "hbbtv", "googletv",
                             "android tv", "aft", "bravia", "netcast", "roku", "crkey")):
        return "tv"
    if any(x in ua for x in ("iphone", "android", "mobile")):
        return "celular"
    if "ipad" in ua or "tablet" in ua:
        return "tablet"
    return "computador"


class Transmissao:
    """Envia os eventos da conversa para todos os aparelhos conectados (Server-Sent Events)."""

    def __init__(self):
        self._ouvintes: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = set()
        self._trava = threading.Lock()

    def entrar(self) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue]:
        par = (asyncio.get_running_loop(), asyncio.Queue(maxsize=2000))
        with self._trava:
            self._ouvintes.add(par)
        return par

    def sair(self, par) -> None:
        with self._trava:
            self._ouvintes.discard(par)

    def publicar(self, evento: dict) -> None:
        """Pode ser chamado de qualquer thread."""
        with self._trava:
            ouvintes = list(self._ouvintes)
        for loop, fila in ouvintes:
            try:
                loop.call_soon_threadsafe(self._colocar, fila, evento)
            except RuntimeError:  # loop já fechou
                self.sair((loop, fila))

    @staticmethod
    def _colocar(fila: asyncio.Queue, evento: dict) -> None:
        if not fila.full():  # aparelho travado não segura os outros
            fila.put_nowait(evento)

    @property
    def conectados(self) -> int:
        return len(self._ouvintes)


class NovoLembrete(BaseModel):
    texto: str
    quando: str


def vigiar_lembretes(astra, transmissao: "Transmissao", parar: threading.Event) -> None:
    """Na hora de cada lembrete, avisa todos os aparelhos. Sem nenhum aparelho aberto, espera alguém abrir."""
    while not parar.wait(INTERVALO_LEMBRETES):
        try:
            if not transmissao.conectados:
                continue
            vencidos = astra.lembretes.vencidos()
            for item in vencidos:
                transmissao.publicar({"tipo": "lembrete", "id": item["id"], "texto": item["texto"],
                                      "quando": item["quando"]})
            if vencidos:
                astra.lembretes.marcar_avisado([i["id"] for i in vencidos])
        except Exception as e:  # um erro aqui não pode derrubar o servidor
            astra.log(f"[yellow]lembretes: {e}[/yellow]")


def criar_app(astra, host: str = "127.0.0.1", porta: int = 8800) -> FastAPI:
    parar_lembretes = threading.Event()

    @asynccontextmanager
    async def ciclo(_app):
        threading.Thread(target=vigiar_lembretes, args=(astra, transmissao, parar_lembretes), daemon=True).start()
        threading.Thread(target=astra.nas.esvaziar_lixeira, args=(astra.nas.dias_lixeira,), daemon=True).start()
        yield
        parar_lembretes.set()

    app = FastAPI(title="ASTRA", version=__version__, docs_url=None, redoc_url=None, lifespan=ciclo)
    senha = str(astra.cfg["servidor"].get("senha") or "")
    trava_conversa = threading.Lock()
    estado_sync: dict[str, Any] = {"rodando": False, "ultimo": None}
    transmissao = Transmissao()
    app.state.transmissao = transmissao

    # ---------------- senha (opcional) ----------------
    @app.middleware("http")
    async def exigir_senha(request: Request, call_next):
        if senha and request.url.path.startswith("/api/") and request.url.path != "/api/info":
            # o navegador manda a senha do cabeçalho codificada (aceita acentos e emoji)
            enviada = unquote(request.headers.get("x-astra-senha") or "") or request.query_params.get("senha") or ""
            if not secrets.compare_digest(enviada.encode("utf-8"), str(senha).encode("utf-8")):
                return JSONResponse({"erro": "senha incorreta"}, status_code=401)
        resposta = await call_next(request)
        if request.url.path.startswith("/web/"):
            # o navegador sempre confere se o arquivo mudou: depois de atualizar, a tela nova aparece sozinha
            resposta.headers["Cache-Control"] = "no-cache"
        return resposta

    # ---------------- páginas ----------------
    @app.get("/")
    def pagina():
        return FileResponse(PASTA_WEB / "index.html", headers=SEM_CACHE)

    @app.get("/tv")
    def pagina_tv():
        return FileResponse(PASTA_WEB / "tv.html", headers=SEM_CACHE)

    # o app instalável (PWA) precisa destes dois na raiz do site
    @app.get("/manifest.webmanifest")
    def manifesto():
        return FileResponse(PASTA_WEB / "manifest.webmanifest", media_type="application/manifest+json")

    @app.get("/sw.js")
    def service_worker():
        return FileResponse(PASTA_WEB / "sw.js", media_type="text/javascript", headers=SEM_CACHE)

    app.mount("/web", StaticFiles(directory=PASTA_WEB), name="web")

    # ---------------- informações ----------------
    @app.get("/api/info")
    def info():
        return {"nome": astra.cfg["nome"], "versao": __version__, "precisa_senha": bool(senha)}

    contagem: dict[str, Any] = {"ate": 0.0, "lista": []}

    def arquivos_do_acervo() -> list[dict]:
        """A tela pede o estado o tempo todo: com milhares de arquivos, contar tudo toda vez pesa."""
        if time.monotonic() > contagem["ate"]:
            contagem["lista"] = astra.acervo.listar()
            contagem["ate"] = time.monotonic() + (0 if len(contagem["lista"]) < 500 else 20)
        return contagem["lista"]

    @app.get("/api/estado")
    def estado():
        arquivos = arquivos_do_acervo()
        return {
            "nome": astra.cfg["nome"], "versao": __version__, "modelo": astra.llm.modelo,
            "memoria_trechos": astra.memoria.total(),
            "acervo_arquivos": len(arquivos), "acervo_trechos": astra.acervo.total_trechos(),
            "acervo_pendentes": sum(1 for a in arquivos if not a["indexado"]),
            "acervo_pasta": str(astra.acervo.pasta),
            "claude": astra.claude.caminho(),
            "sincronizando": estado_sync["rodando"] or astra.nas.lendo, "ultima_sincronizacao": estado_sync["ultimo"],
            "plugins": astra.plugins, "fatos_usuario": len(astra.persona.dados["usuario"]["fatos"]),
            "ocupada": trava_conversa.locked(), "aparelhos_conectados": transmissao.conectados,
        }

    @app.get("/api/conectar")
    def conectar(request: Request):
        """Endereço e QR code para abrir a ASTRA no celular ou na TV."""
        from astra.rede import endereco_rede, qr_svg
        em_rede = host not in LOCAIS
        resposta: dict[str, Any] = {"rede_ativa": em_rede, "porta": porta, "tem_senha": bool(senha)}
        if not em_rede:
            return resposta
        # a senha só vai junto no QR quando quem pede é o próprio PC (quem já está na frente dele)
        do_pc = (request.client.host if request.client else "") in LOCAIS
        url = endereco_rede(porta, senha if do_pc else "")
        url_tv = endereco_rede(porta, "", "/tv")
        if not url:
            resposta["erro"] = "Não encontrei o endereço deste PC na rede. Ele está conectado ao Wi-Fi ou cabo?"
            return resposta
        resposta.update({"url": url.split("#")[0], "url_tv": url_tv, "qr": qr_svg(url),
                         "senha_no_qr": bool(senha and do_pc)})
        return resposta

    # ---------------- lembretes ----------------
    @app.get("/api/lembretes")
    def lembretes():
        return astra.lembretes.pendentes()

    @app.post("/api/lembretes")
    def criar_lembrete(novo: NovoLembrete):
        from astra.lembretes import interpretar_quando
        try:
            quando = interpretar_quando(novo.quando)
        except ValueError as e:
            raise HTTPException(400, f"Não entendi o horário: {e}")
        return astra.lembretes.criar(novo.texto, quando)

    @app.delete("/api/lembretes/{ident}")
    def cancelar_lembrete(ident: str):
        if not astra.lembretes.cancelar(ident):
            raise HTTPException(404, "Lembrete não encontrado.")
        return {"ok": True}

    # ---------------- voz natural ----------------
    from astra.fala import Fala
    fala = Fala(astra.cfg.get("voz") or {}, astra.cfg.pasta_dados / "voz_cache", astra.cfg.pasta_dados / "voz.json")

    @app.get("/api/voz")
    def voz_estado():
        return fala.estado()

    @app.put("/api/voz")
    def voz_escolher(e: EscolhaVoz):
        try:
            fala.escolher(e.nome, e.ritmo)
        except ValueError as erro:
            raise HTTPException(400, str(erro))
        return fala.estado()

    @app.post("/api/falar")
    async def falar(t: TextoFalado):
        if not fala.ativa:
            raise HTTPException(503, "Voz natural desligada (voz.motor: navegador).")
        try:
            audio = await asyncio.wait_for(fala.falar(t.texto), timeout=25)
        except Exception as e:  # sem internet ou serviço fora do ar: a interface usa a voz do aparelho
            astra.log(f"[yellow]voz natural indisponível: {e}[/yellow]")
            raise HTTPException(503, f"Voz natural indisponível: {e}")
        return Response(audio, media_type="audio/mpeg", headers={"Cache-Control": "private, max-age=86400"})

    # ---------------- conversas guardadas (uma por aparelho, todas ficam no histórico) ----------------
    @app.get("/api/conversas")
    def conversas_listar():
        return astra.conversas.listar()

    @app.get("/api/conversas/{ident}")
    def conversas_abrir(ident: str):
        c = astra.conversas.obter(ident)
        if not c:
            raise HTTPException(404, "Conversa não encontrada.")
        return c

    @app.patch("/api/conversas/{ident}")
    def conversas_renomear(ident: str, t: Titulo):
        c = astra.conversas.renomear(ident, t.titulo)
        if not c:
            raise HTTPException(404, "Conversa não encontrada.")
        return {"ok": True, "titulo": c["titulo"]}

    @app.delete("/api/conversas/{ident}")
    def conversas_apagar(ident: str):
        if not astra.conversas.apagar(ident):
            raise HTTPException(404, "Conversa não encontrada.")
        return {"ok": True}

    # ---------------- eventos ao vivo (todos os aparelhos) ----------------
    @app.get("/api/eventos")
    async def eventos(request: Request):
        par = transmissao.entrar()
        _, fila = par

        async def fluxo():
            try:
                yield "retry: 3000\n\n"
                while True:
                    if await request.is_disconnected():
                        return
                    try:
                        ev = await asyncio.wait_for(fila.get(), timeout=15)
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"  # mantém a conexão viva (TVs e celulares derrubam conexões paradas)
                        continue
                    yield f"data: {json.dumps(ev, ensure_ascii=False, default=str)}\n\n"
            finally:
                transmissao.sair(par)

        return StreamingResponse(fluxo(), media_type="text/event-stream",
                                 headers={**SEM_CACHE, "X-Accel-Buffering": "no"})

    # ---------------- conversa (streaming em NDJSON) ----------------
    @app.post("/api/conversa")
    def conversa(m: Mensagem, request: Request):
        texto = m.mensagem.strip()
        if not texto and not m.imagens:
            raise HTTPException(400, "mensagem vazia")
        if len(m.imagens) > MAX_IMAGENS:
            raise HTTPException(400, f"no máximo {MAX_IMAGENS} imagens por mensagem")
        try:
            from astra.visao import abrir_imagem
            imagens = [abrir_imagem(decodificar_imagem(i)) for i in m.imagens]  # abre uma vez só
            miniaturas = [miniatura(img) for img in imagens]
        except Exception as e:
            raise HTTPException(400, f"Não consegui abrir a imagem: {e}")
        origem = request.headers.get("x-astra-cliente", "")[:64]
        aparelho = tipo_aparelho(request.headers.get("user-agent", ""))
        atual = astra.conversas.obter(m.conversa or "") or astra.conversas.criar(aparelho)
        ident = atual["id"]
        fila: queue.Queue = queue.Queue()
        FIM = object()

        def enviar(evento: dict) -> None:
            evento = {**evento, "conversa": ident}
            fila.put(evento)
            transmissao.publicar({**evento, "origem": origem})

        def pelo_claude() -> None:
            """Não usa o modelo local: os outros aparelhos continuam conversando com a ASTRA enquanto isso."""
            enviar({"tipo": "ferramenta", "nome": "claude", "argumentos": {}})
            historico = (astra.conversas.obter(ident) or atual)["mensagens"]
            r = astra.responder_com_claude(
                texto or "O que tem nesta imagem?", historico_para_modelo(historico), imagens,
                ao_escrever=lambda t: enviar({"tipo": "texto", "texto": t}))
            salva = astra.conversas.acrescentar(ident, texto, r.texto, miniaturas, autor="claude") or atual
            enviar({"tipo": "fim", "texto": r.texto, "ferramentas": r.ferramentas_usadas, "autor": "claude",
                    "fontes": [_fonte(t) for t in r.fontes], "titulo": salva["titulo"]})

        def trabalhar() -> None:
            try:
                transmissao.publicar({"tipo": "usuario", "texto": texto, "origem": origem, "aparelho": aparelho,
                                      "conversa": ident, **({"imagens": miniaturas} if miniaturas else {})})
                if m.claude or astra.quer_claude(texto):
                    return pelo_claude()
                with trava_conversa:
                    historico = (astra.conversas.obter(ident) or atual)["mensagens"]
                    contexto = ""
                    if imagens:
                        if astra.visao:
                            enviar({"tipo": "ferramenta", "nome": "ler_imagem", "argumentos": {"quantas": len(imagens)}})
                        contexto = astra.ler_imagens(imagens)
                    pergunta = texto or "O que tem nesta imagem?"
                    if contexto:
                        pergunta = f"{pergunta}\n\n{contexto}"
                    r = astra.responder(
                        pergunta, historico=historico_para_modelo(historico),
                        ao_escrever=lambda t: enviar({"tipo": "texto", "texto": t}),
                        ao_pensar=lambda t: enviar({"tipo": "pensamento", "texto": t}),
                        ao_corrigir=lambda p, t: enviar({"tipo": "corrigir", "pensamento": p, "texto": t}),
                        ao_usar_ferramenta=lambda n, a: enviar({"tipo": "ferramenta", "nome": n, "argumentos": a}),
                        ao_ler=lambda l, tr: enviar({
                            "tipo": "leitura", "humor": l.humor, "intensidade": l.intensidade,
                            "intencao": l.intencao, "complexidade": l.complexidade}),
                    )
                    salva = astra.conversas.acrescentar(ident, texto, r.texto, miniaturas, contexto) or atual
                    enviar({"tipo": "fim", "texto": r.texto, "ferramentas": r.ferramentas_usadas,
                            "fontes": fontes_citadas(r.texto, r.fontes), "titulo": salva["titulo"]})
            except Exception as e:  # Ollama fora do ar, modelo faltando etc.
                dica = ""
                if "not found" in str(e).lower():
                    dica = " Parece que falta um modelo: rode `python -m astra instalar`."
                enviar({"tipo": "erro", "erro": f"{e}{dica}"})
            finally:
                fila.put(FIM)

        fila.put({"tipo": "conversa", "conversa": ident, "titulo": atual["titulo"]})  # o aparelho guarda o id
        threading.Thread(target=trabalhar, daemon=True).start()

        def fluxo():
            while True:
                ev = fila.get()
                if ev is FIM:
                    return
                yield json.dumps(ev, ensure_ascii=False, default=str) + "\n"

        return StreamingResponse(fluxo(), media_type="application/x-ndjson",
                                 headers={**SEM_CACHE, "X-Accel-Buffering": "no"})

    def entregar(p: Path, nome: str, baixar: bool = False, **extra) -> FileResponse:
        tipo, modo = como_servir(nome)
        return FileResponse(p, filename=nome, media_type=tipo, content_disposition_type="attachment" if baixar else modo,
                            headers={"X-Content-Type-Options": "nosniff"}, **extra)

    # ---------------- NAS: qualquer arquivo, com pastas e lixeira ----------------
    def na_nas(acao, *args):
        """Roda uma ação da NAS e traduz os erros para a tela."""
        try:
            return acao(*args)
        except FileNotFoundError:
            raise HTTPException(404, "Não encontrei esse item. Ele pode ter sido movido ou apagado.")
        except PermissionError as e:
            raise HTTPException(403, str(e) if not e.errno else "O arquivo está aberto em outro programa.")
        except ValueError as e:
            raise HTTPException(400, str(e))
        except OSError as e:
            raise HTTPException(409, f"O Windows não deixou concluir: {e.strerror or e}")

    @app.get("/api/nas")
    def nas_listar(pasta: str = ""):
        return na_nas(astra.nas.listar, pasta)

    @app.post("/api/nas")
    def nas_enviar(pasta: str = "", arquivos: list[UploadFile] = File(...)):
        salvos, erros = [], []
        for up in arquivos:
            try:
                p = astra.nas.salvar(up.filename or "arquivo", up.file, pasta)
                salvos.append(p.relative_to(astra.nas.raiz).as_posix())
            except (ValueError, OSError) as e:
                erros.append(f"{up.filename}: {e}")
        contagem["ate"] = 0
        return {"salvos": salvos, "erros": erros}

    @app.post("/api/nas/pasta")
    def nas_criar_pasta(n: NovaPasta):
        return {"caminho": na_nas(astra.nas.criar_pasta, n.nome, n.dentro)}

    @app.patch("/api/nas")
    def nas_mover(mudanca: Mudanca):
        return {"caminho": na_nas(astra.nas.mover, mudanca.caminho, mudanca.pasta, mudanca.nome)}

    @app.delete("/api/nas")
    def nas_apagar(caminho: str):
        contagem["ate"] = 0
        return {"id": na_nas(astra.nas.apagar, caminho)}

    @app.get("/api/nas/procurar")
    def nas_procurar(q: str):
        return astra.nas.procurar(q)

    @app.get("/api/nas/arquivo")
    def nas_arquivo(caminho: str, baixar: bool = False):
        p = na_nas(astra.nas.caminho, caminho)
        if p.is_dir():
            from starlette.background import BackgroundTask
            zip_ = na_nas(astra.nas.compactar, caminho)
            return entregar(zip_, f"{p.name if caminho else 'NAS'}.zip", True,
                            background=BackgroundTask(zip_.unlink, missing_ok=True))
        if not p.is_file():
            raise HTTPException(404, "Não encontrei esse arquivo.")
        return entregar(p, p.name, baixar)

    @app.get("/api/nas/miniatura")
    def nas_miniatura(caminho: str):
        try:
            arq = astra.nas.miniatura(caminho)
        except Exception:  # imagem estragada ou formato estranho: a tela mostra o ícone
            raise HTTPException(404, "sem miniatura")
        return FileResponse(arq, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})

    @app.get("/api/nas/lixeira")
    def nas_lixeira():
        return {"itens": astra.nas.lixeira(), "dias": astra.nas.dias_lixeira}

    @app.post("/api/nas/lixeira/{ident}")
    def nas_restaurar(ident: str):
        return {"caminho": na_nas(astra.nas.restaurar, ident)}

    @app.delete("/api/nas/lixeira")
    def nas_esvaziar():
        return {"apagados": na_nas(astra.nas.esvaziar_lixeira)}

    # ---------------- acervo ----------------
    @app.get("/api/acervo")
    def acervo_listar():
        return astra.acervo.listar()

    @app.post("/api/acervo")
    async def acervo_enviar(arquivos: list[UploadFile] = File(...)):
        salvos, erros = [], []
        for up in arquivos:
            try:
                conteudo = await up.read()
                p = await asyncio.to_thread(astra.acervo.guardar, up.filename or "arquivo", conteudo)
                salvos.append(p.relative_to(astra.acervo.pasta).as_posix())
            except Exception as e:
                erros.append(f"{up.filename}: {e}")
        return {"salvos": salvos, "erros": erros}

    @app.delete("/api/acervo")
    def acervo_apagar(caminho: str):
        try:
            astra.acervo.apagar(caminho)
        except PermissionError as e:
            raise HTTPException(403, str(e))
        except FileNotFoundError:
            raise HTTPException(404, "arquivo não encontrado")
        return {"ok": True}

    @app.get("/api/acervo/arquivo")
    def acervo_arquivo(caminho: str):
        try:
            p = astra.acervo.caminho_seguro(caminho)
        except PermissionError as e:
            raise HTTPException(403, str(e))
        if not p.is_file():
            raise HTTPException(404, "arquivo não encontrado")
        return entregar(p, p.name)

    @app.get("/api/acervo/buscar")
    def acervo_buscar(q: str, k: int = 8):
        return [{**_fonte(t), "texto": t.texto} for t in astra.acervo.buscar(q, k)]

    @app.post("/api/acervo/sincronizar")
    def acervo_sincronizar():
        if estado_sync["rodando"]:
            return {"iniciado": False, "motivo": "já está sincronizando"}
        iniciar_sincronizacao()
        return {"iniciado": True}

    def iniciar_sincronizacao() -> None:
        estado_sync["rodando"] = True

        def rodar():
            try:
                r = astra.sincronizar_acervo()
                estado_sync["ultimo"] = r.resumo()
            except Exception as e:
                estado_sync["ultimo"] = f"erro: {e}"
            finally:
                contagem["ate"] = 0
                estado_sync["rodando"] = False

        threading.Thread(target=rodar, daemon=True).start()

    app.state.iniciar_sincronizacao = iniciar_sincronizacao
    return app


def aquecer(astra) -> None:
    """Carrega o modelo assim que a ASTRA abre: a primeira resposta não espera por isso."""
    try:
        astra.llm.aquecer()
    except Exception as e:  # Ollama ainda fechado ou modelo faltando: a conversa avisa se for o caso
        astra.log(f"[dim]modelo ainda não carregado: {e}[/dim]")


def ja_rodando(porta: int) -> bool:
    """Já tem uma ASTRA nesta porta? (ex.: iniciada com o Windows)"""
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/info", timeout=1.5) as r:
            return "versao" in json.loads(r.read())
    except Exception:
        return False


def rodar(astra, host: str | None = None, porta: int | None = None, abrir: bool | None = None) -> None:
    import uvicorn
    import webbrowser

    s = astra.cfg["servidor"]
    host = host or s["host"]
    porta = int(porta or s["porta"])
    abrir = s.get("abrir_navegador", True) if abrir is None else abrir
    if host not in LOCAIS and not s.get("senha"):
        raise SystemExit("Para abrir a ASTRA na rede (celular, TV, outro PC), defina servidor.senha "
                         "no config.yaml. Sem senha, qualquer pessoa da rede poderia usá-la.")
    endereco = f"http://localhost:{porta}"
    if ja_rodando(porta):
        astra.log(f"A ASTRA já está rodando em {endereco}. Abrindo o navegador.")
        if abrir:
            webbrowser.open(endereco)
        return
    app = criar_app(astra, host, porta)
    if astra.cfg["acervo"].get("sincronizar_ao_iniciar", True):
        app.state.iniciar_sincronizacao()
    threading.Thread(target=aquecer, args=(astra,), daemon=True).start()
    astra.log(f"[bold magenta]{astra.cfg['nome']}[/bold magenta] no ar em [link={endereco}]{endereco}[/link]  "
              f"(Ctrl+C para desligar)")
    if host not in LOCAIS:
        from astra.rede import endereco_rede
        url = endereco_rede(porta)
        if url:
            astra.log(f"[cyan]Na rede:[/cyan] {url}   •   TV: {url.rstrip('/')}/tv")
            astra.log("[dim]Ou clique em \"📱 Aparelhos\" na interface e leia o QR code com o celular.[/dim]")
    if abrir:
        threading.Timer(1.5, lambda: webbrowser.open(endereco)).start()
    uvicorn.run(app, host=host, port=porta, log_level="warning", timeout_graceful_shutdown=3)
