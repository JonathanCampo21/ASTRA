"""Integrações: lembretes, Obsidian, controle do PC, notícias, resumo do dia e acesso remoto."""
import json
import threading
import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from astra import integracoes as I
from astra import remoto, servidor
from astra.lembretes import Lembretes, interpretar_quando
from tests.test_servidor import montar

AGORA = datetime(2026, 12, 9, 14, 10)  # uma quarta-feira


# ------------------------------------------------------------ horários
@pytest.mark.parametrize("texto, esperado", [
    ("2026-12-09T18:00", datetime(2026, 12, 9, 18, 0)),
    ("em 20 minutos", datetime(2026, 12, 9, 14, 30)),
    ("daqui a 2 horas", datetime(2026, 12, 9, 16, 10)),
    ("em 1h30", datetime(2026, 12, 9, 15, 40)),
    ("em meia hora", datetime(2026, 12, 9, 14, 40)),
    ("18h", datetime(2026, 12, 9, 18, 0)),
    ("18h30", datetime(2026, 12, 9, 18, 30)),
    ("10:15", datetime(2026, 12, 10, 10, 15)),  # já passou hoje: amanhã
    ("8 da noite", datetime(2026, 12, 9, 20, 0)),
    ("amanhã às 9h", datetime(2026, 12, 10, 9, 0)),
    ("hoje às 18:30", datetime(2026, 12, 9, 18, 30)),
    ("25/12 às 10h", datetime(2026, 12, 25, 10, 0)),
    ("sexta às 14h", datetime(2026, 12, 11, 14, 0)),
    ("meio-dia", datetime(2026, 12, 10, 12, 0)),
])
def test_entende_horarios(texto, esperado):
    assert interpretar_quando(texto, AGORA) == esperado


def test_horario_incompreensivel():
    with pytest.raises(ValueError):
        interpretar_quando("qualquer dia desses", AGORA)


# ------------------------------------------------------------ lembretes
def test_lembretes_guardam_vencem_e_cancelam(tmp_path):
    arq = tmp_path / "lembretes.json"
    l = Lembretes(arq)
    a = l.criar("Ligar pro cliente", datetime.now() - timedelta(minutes=1))
    b = l.criar("Pagar a conta de luz", datetime.now() + timedelta(hours=2))
    assert [i["id"] for i in l.vencidos()] == [a["id"]]
    l.marcar_avisado([a["id"]])
    assert l.vencidos() == [] and [i["texto"] for i in Lembretes(arq).pendentes()] == ["Pagar a conta de luz"]
    assert l.cancelar("conta de luz")["id"] == b["id"]
    assert l.pendentes() == []


def test_ferramentas_de_lembrete(tmp_path):
    ctx = SimpleNamespace(lembretes=Lembretes(tmp_path / "l.json"))
    r = I.criar_lembrete(ctx, "Tomar remédio", "em 30 minutos")
    assert "Lembrete criado" in r and "Tomar remédio" in r
    assert "Tomar remédio" in I.listar_lembretes(ctx)
    assert "Não entendi" in I.criar_lembrete(ctx, "x", "um dia")
    assert "já passou" in I.criar_lembrete(ctx, "x", "2020-01-01T10:00")
    assert "Cancelei" in I.cancelar_lembrete(ctx, "remédio")
    assert I.listar_lembretes(ctx) == "Nenhum lembrete pendente."


def test_lembrete_avisa_os_aparelhos_na_hora(tmp_path, monkeypatch):
    monkeypatch.setattr(servidor, "INTERVALO_LEMBRETES", 0.02)
    astra = SimpleNamespace(lembretes=Lembretes(tmp_path / "l.json"), log=lambda s: None)
    astra.lembretes.criar("Reunião", datetime.now() - timedelta(seconds=1))
    publicados = []
    tx = SimpleNamespace(conectados=0, publicar=publicados.append)
    parar = threading.Event()
    threading.Thread(target=servidor.vigiar_lembretes, args=(astra, tx, parar), daemon=True).start()
    time.sleep(0.1)
    assert publicados == []  # ninguém conectado: espera alguém abrir
    tx.conectados = 1
    time.sleep(0.15)
    parar.set()
    assert [(e["tipo"], e["texto"]) for e in publicados] == [("lembrete", "Reunião")]  # só uma vez
    assert astra.lembretes.pendentes() == []


def test_api_de_lembretes(tmp_path):
    a, c = montar(tmp_path)
    r = c.post("/api/lembretes", json={"texto": "Buscar as crianças", "quando": "em 2 horas"})
    assert r.status_code == 200
    ident = r.json()["id"]
    assert [i["texto"] for i in c.get("/api/lembretes").json()] == ["Buscar as crianças"]
    assert c.post("/api/lembretes", json={"texto": "x", "quando": "sei lá"}).status_code == 400
    assert c.delete(f"/api/lembretes/{ident}").status_code == 200
    assert c.delete(f"/api/lembretes/{ident}").status_code == 404


# ------------------------------------------------------------ Obsidian
@pytest.fixture
def com_vault(tmp_path):
    vault = tmp_path / "MeuVault"
    (vault / "Projetos").mkdir(parents=True)
    (vault / ".obsidian").mkdir()
    (vault / ".obsidian" / "config.md").write_text("interno", encoding="utf-8")
    (vault / "Projetos" / "Lumos.md").write_text("# Lumos\nO projeto Lumos entrega o painel solar em março.", encoding="utf-8")
    (vault / "Receitas.md").write_text("Bolo de cenoura com cobertura de chocolate.", encoding="utf-8")
    (vault / "foto.png").write_bytes(b"\x89PNG")
    a, c = montar(tmp_path, f'obsidian:\n  vault: "{vault.as_posix()}"\n')
    a.obsidian.memoria.embedder = a.llm.embeddings
    a.sincronizar_acervo()
    return a, c, vault


def test_obsidian_indexa_so_as_notas(com_vault):
    a, _, _ = com_vault
    assert [x["caminho"] for x in a.obsidian.listar()] == ["Projetos/Lumos.md", "Receitas.md"]  # sem .obsidian nem png
    trechos = a.buscar_conhecimento("projeto Lumos painel solar março")
    assert any(t.url.startswith("obsidian://open?vault=MeuVault&file=Projetos/Lumos") for t in trechos)


def test_ferramentas_do_obsidian(com_vault):
    a, _, vault = com_vault
    assert "Lumos" in I.buscar_notas(a, "projeto Lumos painel solar")
    assert "painel solar em março" in I.ler_nota(a, "lumos")
    assert "Não achei" in I.ler_nota(a, "nota que não existe")
    r = I.criar_nota(a, "Ideias para a ASTRA", "- falar por voz\n- lembretes")
    assert "ASTRA/Ideias para a ASTRA.md" in r
    assert "origem: ASTRA" in (vault / "ASTRA" / "Ideias para a ASTRA.md").read_text(encoding="utf-8")
    assert "Acrescentei" in I.anexar_nota(a, "hoje", "- Reunião com o cliente às 14h")
    diaria = vault / "Diário" / f"{datetime.now():%Y-%m-%d}.md"
    assert "Reunião com o cliente" in diaria.read_text(encoding="utf-8")
    I.anexar_nota(a, "Lumos", "Atualização: atrasou uma semana.")
    assert "atrasou uma semana" in (vault / "Projetos" / "Lumos.md").read_text(encoding="utf-8")
    assert "Lumos" in I.ler_nota(a, "Projetos/Lumos")


def test_tags_no_padrao_do_obsidian():
    assert I.tags_obsidian("Projeto Lumos, #reunião; 2026, a b/c") == ["projeto-lumos", "reunião", "ano-2026", "a-b/c"]
    assert I.tags_obsidian("") == []


def test_nota_no_formato_do_obsidian(com_vault):
    a, _, vault = com_vault
    I.criar_nota(a, "Reunião: Lumos?", "Combinamos a entrega do painel solar do projeto Lumos em março.",
                 tags="reunião, Projeto Lumos")
    texto = (vault / "ASTRA" / "Reunião Lumos.md").read_text(encoding="utf-8")
    assert texto.startswith("---\ncriado: ")
    assert "tags:\n  - astra\n  - reunião\n  - projeto-lumos" in texto
    assert "## Relacionadas\n- [[Lumos]]" in texto  # ligou sozinha à nota parecida
    I.anexar_nota(a, "hoje", "Ligar para o cliente")
    diaria = (vault / "Diário" / f"{datetime.now():%Y-%m-%d}.md").read_text(encoding="utf-8")
    assert "  - diario" in diaria and f"- **{datetime.now():%H:%M}** Ligar para o cliente" in diaria


def test_tags_e_links_de_volta(com_vault):
    a, _, vault = com_vault
    (vault / "Ata.md").write_text("---\ntags: [reuniao, projeto/lumos]\n---\nVer [[Lumos|o projeto]] e #urgente\n",
                                  encoding="utf-8")
    (vault / "Codigo.md").write_text("```\n#projeto\n```\nNada aqui.", encoding="utf-8")
    a.sincronizar_acervo()
    r = I.notas_por_tag(a, "#projeto")
    assert "Ata.md" in r and "Codigo.md" not in r
    assert "Ata.md" in I.notas_por_tag(a, "urgente")
    assert "Nenhuma nota" in I.notas_por_tag(a, "inexistente")
    assert "Ata.md" in I.notas_que_citam(a, "Lumos")
    assert "Nenhuma nota" in I.notas_que_citam(a, "Receitas")


def test_obsidian_sem_configurar(tmp_path):
    a, _ = montar(tmp_path)
    assert a.obsidian is None
    assert "não está configurado" in I.buscar_notas(a, "x")


def test_fonte_do_obsidian_vem_marcada(com_vault):
    a, c, _ = com_vault
    trechos = a.buscar_conhecimento("bolo de cenoura chocolate")
    fontes = [servidor._fonte(t) for t in trechos]
    assert any(f["tipo"] == "obsidian" and f["url"].startswith("obsidian://") for f in fontes)


# ------------------------------------------------------------ controle do PC
def test_controle_do_pc_fora_do_windows(monkeypatch):
    monkeypatch.setattr(I.sys, "platform", "linux")
    ctx = SimpleNamespace(cfg={"pc": {"controle": True}})
    assert "só funciona no Windows" in I.abrir_programa(ctx, "spotify")
    assert "desligado" in I.midia(SimpleNamespace(cfg={"pc": {"controle": False}}), "proxima")


def test_abrir_programa_e_site_no_windows(monkeypatch, tmp_path):
    monkeypatch.setattr(I.sys, "platform", "win32")
    abertos = []
    monkeypatch.setattr(I, "_iniciar", abertos.append)
    menu = tmp_path / "menu"
    menu.mkdir()
    (menu / "Discord.lnk").write_text("")
    monkeypatch.setattr(I, "_atalhos_menu_iniciar", lambda: list(menu.glob("*.lnk")))
    ctx = SimpleNamespace(cfg={"pc": {"controle": True}})
    assert I.abrir_programa(ctx, "Spotify") == "Abri Spotify." and abertos[-1] == "spotify:"
    assert I.abrir_programa(ctx, "discord") == "Abri Discord." and abertos[-1].endswith("Discord.lnk")
    assert "Não achei" in I.abrir_programa(ctx, "programa inexistente")
    sites = []
    monkeypatch.setattr(I.webbrowser, "open", sites.append)
    I.abrir_site(ctx, "youtube.com")
    I.abrir_site(ctx, "receita de bolo")
    assert sites == ["https://youtube.com", "https://www.google.com/search?q=receita%20de%20bolo"]


def test_midia_aperta_as_teclas(monkeypatch):
    monkeypatch.setattr(I.sys, "platform", "win32")
    teclas = []
    import ctypes
    falso = SimpleNamespace(user32=SimpleNamespace(keybd_event=lambda vk, a, flag, b: teclas.append((vk, flag))))
    monkeypatch.setattr(ctypes, "windll", falso, raising=False)
    ctx = SimpleNamespace(cfg={"pc": {"controle": True}})
    assert "proxima" in I.midia(ctx, "próxima")
    assert teclas == [(0xB0, 0), (0xB0, 2)]
    teclas.clear()
    I.midia(ctx, "aumentar", vezes=3)
    assert len(teclas) == 6
    assert "Ação desconhecida" in I.midia(ctx, "dançar")


# ------------------------------------------------------------ notícias e resumo do dia
class DDGSFalso:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def news(self, consulta, **kw):
        return [{"title": f"Manchete sobre {consulta}", "source": "Jornal", "date": "2026-12-09T10:00:00",
                 "url": "https://jornal.example/1", "body": "Resumo da notícia."}]


def test_noticias_e_resumo_do_dia(tmp_path, monkeypatch):
    import ddgs
    monkeypatch.setattr(ddgs, "DDGS", DDGSFalso)
    a, _ = montar(tmp_path)
    assert "Manchete sobre tecnologia" in I.noticias(a, "tecnologia")
    a.lembretes.criar("Dentista", datetime.now().replace(hour=23, minute=59))
    r = I.resumo_do_dia(a)
    assert "Agora:" in r and "Dentista" in r and "Manchete sobre Brasil" in r and "local.cidade" in r


# ------------------------------------------------------------ acesso remoto (Tailscale)
def test_remoto_le_o_endereco(monkeypatch):
    status = {"BackendState": "Running", "Self": {"DNSName": "meu-pc.tail1234.ts.net.", "TailscaleIPs": ["100.64.0.1"]}}
    chamadas = []

    def rodar(exe, *args, **kw):
        chamadas.append(args)
        return SimpleNamespace(returncode=0, stdout=json.dumps(status) if args[0] == "status" else "", stderr="")
    monkeypatch.setattr(remoto, "_rodar", rodar)
    assert remoto.estado("tailscale")["endereco"] == "https://meu-pc.tail1234.ts.net"
    remoto.ligar("tailscale", 8800)
    assert ("serve", "--bg", "8800") in chamadas


# ------------------------------------------------------------ config escrita no Windows
def test_caminho_copiado_do_explorador(tmp_path):
    from astra.config import Config
    arq = tmp_path / "config.yaml"
    arq.write_bytes('obsidian:\n  vault: "C:\\Users\\Jonathan\\Documents\\Cofre Pessoal"   # copiado do Explorador\n'
                    "acervo:\n  pasta: C:\\Users\\Jonathan\\Acervo\n".encode("utf-8-sig"))
    c = Config.carregar(arq)
    assert c["obsidian"]["vault"] == "C:\\Users\\Jonathan\\Documents\\Cofre Pessoal"
    assert c["acervo"]["pasta"] == "C:\\Users\\Jonathan\\Acervo"


def test_config_salva_em_ansi(tmp_path):
    from astra.config import Config
    arq = tmp_path / "config.yaml"
    arq.write_bytes('obsidian:\n  vault: "C:\\Users\\João\\Cofre"\n'.encode("cp1252"))
    assert Config.carregar(arq)["obsidian"]["vault"] == "C:\\Users\\João\\Cofre"


def test_caminho_ja_escapado_nao_muda(tmp_path):
    from astra.config import Config
    arq = tmp_path / "config.yaml"
    arq.write_text('obsidian:\n  vault: "C:\\\\Users\\\\Ana\\\\Cofre"\n', encoding="utf-8")
    assert Config.carregar(arq)["obsidian"]["vault"] == "C:\\Users\\Ana\\Cofre"
