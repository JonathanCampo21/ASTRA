"""O Claude só entra quando o usuário pede, e só recebe o que precisa. Usa um programa `claude` falso."""
import json
import os
import stat
import sys

import pytest

from astra.claude import Claude, ClaudeIndisponivel, pediu_claude
from tests.test_servidor import eventos, montar


@pytest.mark.parametrize("texto", [
    "Claude, revisa esse texto", "ei claude: o que acha?", "usa o Claude pra isso", "pergunta pro claude se compensa",
    "pede ao Claude um plano de estudos", "manda isso pro Claude", "Astra, chama o claude", "pode pedir ajuda pro Claude?"])
def test_pediu(texto):
    assert pediu_claude(texto)


@pytest.mark.parametrize("texto", [
    "o que é o Claude?", "não usa o claude nisso", "como eu faço pra usar o Claude?", "oi", "", "o Claude é bom?",
    "perguntei pro claude ontem", "prefiro você sem usar o claude"])
def test_nao_pediu(texto):
    assert not pediu_claude(texto)


def programa_falso(tmp_path, corpo):
    arq = tmp_path / "claude"
    arq.write_text(f"#!{sys.executable}\nimport json, sys, os\nentrada = sys.stdin.read()\n{corpo}", encoding="utf-8")
    arq.chmod(arq.stat().st_mode | stat.S_IEXEC)
    return str(arq)


RESPONDE = """
open(os.path.join(os.path.dirname(__file__), "recebido.json"), "w").write(json.dumps([entrada, sys.argv, os.listdir(".")]))
print("aviso solto que não é json")
for t in ("Olá, ", "sou eu."):
    print(json.dumps({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": t}}}), flush=True)
print(json.dumps({"type": "result", "is_error": False, "result": "Olá, sou eu."}))
"""
pytestmark = pytest.mark.skipif(os.name == "nt", reason="o programa falso é um script com #!")


def test_conversa_pelo_claude(tmp_path):
    a, c = montar(tmp_path)
    a.claude = Claude({"via": "programa", "programa": programa_falso(tmp_path, RESPONDE)})
    c.post("/api/nas", files=[("arquivos", ("contrato.md", b"aluguel de 5 mil")), ("arquivos", ("segredo.md", b"senha 123"))])
    ev = eventos(c.post("/api/conversa", json={"mensagem": "Claude, revisa o contrato.md"}))
    fim = ev[-1]
    assert fim["tipo"] == "fim" and fim["autor"] == "claude" and fim["texto"] == "Olá, sou eu."
    assert [e["texto"] for e in ev if e["tipo"] == "texto"] == ["Olá, ", "sou eu."]
    assert [f["caminho"] for f in fim["fontes"]] == ["contrato.md"]  # a tela mostra o que foi enviado
    assert a.llm.chamadas == 0  # o modelo local não participou
    entrada, args, pasta = json.loads((tmp_path / "recebido.json").read_text())
    assert "aluguel de 5 mil" in json.dumps(json.loads(entrada), ensure_ascii=False)
    assert "senha 123" not in entrada and "segredo" not in entrada
    assert args[args.index("--tools") + 1] == "" and "--safe-mode" in args and pasta == []
    guardada = c.get(f"/api/conversas/{fim['conversa']}").json()["mensagens"]
    assert guardada[1] == {"role": "assistant", "content": "Olá, sou eu.", "autor": "claude"}
    # a conversa continua com a ASTRA quando ele não é chamado
    ev = eventos(c.post("/api/conversa", json={"mensagem": "e você?", "conversa": fim["conversa"]}))
    assert ev[-1].get("autor") is None and a.llm.chamadas == 0 and ev[-1]["ferramentas"] == ["listar_acervo"]


def test_botao_e_imagem(tmp_path):
    import base64, io
    from PIL import Image
    a, c = montar(tmp_path)
    a.claude = Claude({"via": "programa", "programa": programa_falso(tmp_path, RESPONDE)})
    b = io.BytesIO(); Image.new("RGB", (20, 20), "red").save(b, "PNG")
    ev = eventos(c.post("/api/conversa", json={"mensagem": "o que é isso?", "claude": True,
                                               "imagens": [base64.b64encode(b.getvalue()).decode()]}))
    assert ev[-1]["autor"] == "claude"
    blocos = json.loads(json.loads((tmp_path / "recebido.json").read_text())[0])["message"]["content"]
    assert [x["type"] for x in blocos] == ["text", "image", "text"]


@pytest.mark.parametrize("saida, esperado", [
    ('print(json.dumps({"type": "result", "is_error": True, "result": "Not logged in · Please run /login"}))', "sem login"),
    ('print("error: unknown option --safe-mode")', "claude update"),
    ('sys.exit(1)', "fechou sem responder")])
def test_erros_viram_instrucao(tmp_path, saida, esperado):
    with pytest.raises(ClaudeIndisponivel, match=esperado):
        Claude({"via": "programa", "programa": programa_falso(tmp_path, saida)}).perguntar("oi")


def test_sem_nada_instalado_explica_e_desligado_nao_chama(tmp_path, monkeypatch):
    a, c = montar(tmp_path)
    a.claude.programa = lambda: None
    monkeypatch.setattr(Claude, "_tem_credencial_api", staticmethod(lambda: False))
    ev = eventos(c.post("/api/conversa", json={"mensagem": "Claude, me ajuda"}))
    assert ev[-1]["tipo"] == "erro" and "Claude Code" in ev[-1]["erro"]
    a.claude.via = "desligado"
    assert not a.quer_claude("Claude, me ajuda")
    ev = eventos(c.post("/api/conversa", json={"mensagem": "Claude, me ajuda", "claude": True}))
    assert "desligado" in ev[-1]["erro"]


def test_api(monkeypatch):
    """A chamada da API passa pelo SDK de verdade; só o servidor é falso."""
    import http.server, threading
    pedidos = []

    class Servidor(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def _responder(self, tipo, corpo):
            self.send_response(200); self.send_header("content-type", tipo)
            self.send_header("content-length", str(len(corpo))); self.end_headers(); self.wfile.write(corpo)

        def do_GET(self):
            itens = [{"id": i, "type": "model", "display_name": i, "created_at": "2026-01-01T00:00:00Z"}
                     for i in ("rapido-1", "opus-novo", "opus-velho")]
            self._responder("application/json", json.dumps(
                {"data": itens, "has_more": False, "first_id": "rapido-1", "last_id": "opus-velho"}).encode())

        def do_POST(self):
            pedidos.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            evs = [{"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant", "model": "opus-novo",
                    "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 0}}},
                   {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
                   {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Tudo certo."}},
                   {"type": "content_block_stop", "index": 0},
                   {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 3}},
                   {"type": "message_stop"}]
            self._responder("text/event-stream", "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in evs).encode())

    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Servidor)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "teste")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{s.server_port}")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    escrito = []
    try:
        r = Claude({"via": "api"}).perguntar("oi", [{"role": "user", "content": "antes"}], ao_escrever=escrito.append)
    finally:
        s.shutdown()
    assert r == "Tudo certo." and escrito == ["Tudo certo."]
    assert pedidos[0]["model"] == "opus-novo" and pedidos[0]["fallbacks"] == "default"
    assert "antes" in pedidos[0]["messages"][0]["content"][0]["text"]
