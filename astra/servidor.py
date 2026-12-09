"""Servidor local da ASTRA: interface visual no navegador + API do acervo.

    python -m astra servidor            -> abre http://localhost:8800

Por padrão só aceita conexões do próprio computador. Para usar pelo celular ou por
outro PC da casa, ponha `servidor.host: 0.0.0.0` e uma `servidor.senha` no config.yaml.
"""
from __future__ import annotations

import json
import queue
import secrets
import threading
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from astra import __version__
from astra.acervo import PREFIXO

PASTA_WEB = Path(__file__).resolve().parent / "web"
LOCAIS = {"127.0.0.1", "localhost", "::1"}


class Mensagem(BaseModel):
    mensagem: str


def _fonte(t) -> dict:
    do_acervo = t.url.startswith(PREFIXO)
    return {"titulo": t.titulo, "url": t.url, "acervo": do_acervo,
            "caminho": t.url[len(PREFIXO):] if do_acervo else None,
            "distancia": round(t.distancia, 3)}


def criar_app(astra) -> FastAPI:
    app = FastAPI(title="ASTRA", version=__version__, docs_url=None, redoc_url=None)
    senha = str(astra.cfg["servidor"].get("senha") or "")
    trava_conversa = threading.Lock()
    estado_sync: dict[str, Any] = {"rodando": False, "ultimo": None}

    # ---------------- senha (opcional) ----------------
    @app.middleware("http")
    async def exigir_senha(request: Request, call_next):
        if senha and request.url.path.startswith("/api/") and request.url.path != "/api/info":
            enviada = request.headers.get("x-astra-senha") or request.query_params.get("senha") or ""
            if not secrets.compare_digest(enviada, senha):
                return JSONResponse({"erro": "senha incorreta"}, status_code=401)
        return await call_next(request)

    # ---------------- páginas ----------------
    @app.get("/")
    def pagina():
        return FileResponse(PASTA_WEB / "index.html", headers={"Cache-Control": "no-store"})

    app.mount("/web", StaticFiles(directory=PASTA_WEB), name="web")

    # ---------------- informações ----------------
    @app.get("/api/info")
    def info():
        return {"nome": astra.cfg["nome"], "versao": __version__, "precisa_senha": bool(senha)}

    @app.get("/api/estado")
    def estado():
        arquivos = astra.acervo.listar()
        return {
            "nome": astra.cfg["nome"], "versao": __version__, "modelo": astra.llm.modelo,
            "memoria_trechos": astra.memoria.total(),
            "acervo_arquivos": len(arquivos), "acervo_trechos": astra.acervo.total_trechos(),
            "acervo_pendentes": sum(1 for a in arquivos if not a["indexado"]),
            "acervo_pasta": str(astra.acervo.pasta),
            "sincronizando": estado_sync["rodando"], "ultima_sincronizacao": estado_sync["ultimo"],
            "plugins": astra.plugins, "fatos_usuario": len(astra.persona.dados["usuario"]["fatos"]),
            "ocupada": trava_conversa.locked(),
        }

    @app.get("/api/historico")
    def historico():
        return [m for m in astra.historico if m["role"] in ("user", "assistant")]

    @app.post("/api/nova")
    def nova():
        with trava_conversa:
            astra.nova_conversa()
        return {"ok": True}

    # ---------------- conversa (streaming em NDJSON) ----------------
    @app.post("/api/conversa")
    def conversa(m: Mensagem):
        texto = m.mensagem.strip()
        if not texto:
            raise HTTPException(400, "mensagem vazia")
        fila: queue.Queue = queue.Queue()
        FIM = object()

        def enviar(evento: dict) -> None:
            fila.put(evento)

        def trabalhar() -> None:
            try:
                with trava_conversa:
                    r = astra.responder(
                        texto,
                        ao_escrever=lambda t: enviar({"tipo": "texto", "texto": t}),
                        ao_pensar=lambda t: enviar({"tipo": "pensamento", "texto": t}),
                        ao_usar_ferramenta=lambda n, a: enviar({"tipo": "ferramenta", "nome": n, "argumentos": a}),
                        ao_ler=lambda l, tr: enviar({
                            "tipo": "leitura", "humor": l.humor, "intensidade": l.intensidade,
                            "intencao": l.intencao, "complexidade": l.complexidade}),
                    )
                    enviar({"tipo": "fim", "texto": r.texto, "ferramentas": r.ferramentas_usadas,
                            "fontes": [_fonte(t) for t in r.fontes]})
            except Exception as e:  # Ollama fora do ar, modelo faltando etc.
                dica = ""
                if "not found" in str(e).lower():
                    dica = " Parece que falta um modelo: rode `python -m astra instalar`."
                enviar({"tipo": "erro", "erro": f"{e}{dica}"})
            finally:
                fila.put(FIM)

        threading.Thread(target=trabalhar, daemon=True).start()

        def fluxo():
            while True:
                ev = fila.get()
                if ev is FIM:
                    return
                yield json.dumps(ev, ensure_ascii=False, default=str) + "\n"

        return StreamingResponse(fluxo(), media_type="application/x-ndjson",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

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
                p = astra.acervo.guardar(up.filename or "arquivo", conteudo)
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
        return FileResponse(p, filename=p.name, content_disposition_type="inline")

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
                estado_sync["rodando"] = False

        threading.Thread(target=rodar, daemon=True).start()

    app.state.iniciar_sincronizacao = iniciar_sincronizacao
    return app


def rodar(astra, host: str | None = None, porta: int | None = None, abrir: bool | None = None) -> None:
    import uvicorn

    s = astra.cfg["servidor"]
    host = host or s["host"]
    porta = int(porta or s["porta"])
    abrir = s.get("abrir_navegador", True) if abrir is None else abrir
    if host not in LOCAIS and not s.get("senha"):
        raise SystemExit("Para abrir a ASTRA na rede (host diferente de 127.0.0.1), defina "
                         "servidor.senha no config.yaml. Sem senha, qualquer pessoa da rede poderia usá-la.")
    app = criar_app(astra)
    if astra.cfg["acervo"].get("sincronizar_ao_iniciar", True):
        app.state.iniciar_sincronizacao()
    endereco = f"http://{'localhost' if host in LOCAIS or host == '0.0.0.0' else host}:{porta}"
    astra.log(f"[bold magenta]{astra.cfg['nome']}[/bold magenta] no ar em [link={endereco}]{endereco}[/link]  "
              f"(Ctrl+C para desligar)")
    if host == "0.0.0.0":
        astra.log("[dim]Na rede: use o IP deste computador, ex.: http://192.168.0.10:"
                  f"{porta} (descubra com `ipconfig`).[/dim]")
    if abrir:
        import webbrowser
        threading.Timer(1.5, lambda: webbrowser.open(endereco)).start()
    uvicorn.run(app, host=host, port=porta, log_level="warning")
