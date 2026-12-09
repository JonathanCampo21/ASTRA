"""Integrações da ASTRA com o dia a dia: lembretes, Obsidian, controle do PC, notícias e resumo do dia.

Cada função aqui é uma ferramenta que o modelo decide usar sozinho (igual a `clima` e `buscar_web`).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from astra.ferramentas import ferramenta
from astra.lembretes import descrever, interpretar_quando

# ============================================================ lembretes

@ferramenta("Cria um lembrete: na hora marcada, a ASTRA avisa em todos os aparelhos (e fala, se a voz estiver ligada). "
            "Use quando pedirem 'me lembra', 'me avisa', 'não me deixa esquecer'.",
            texto="O que lembrar, curto e claro (ex.: 'Ligar para o cliente')",
            quando="Quando avisar: 'AAAA-MM-DDTHH:MM', ou 'em 20 minutos', '18h', 'amanhã às 9h', 'sexta às 14h'")
def criar_lembrete(ctx, texto: str, quando: str) -> str:
    try:
        data = interpretar_quando(quando)
    except ValueError:
        return f"Não entendi o horário '{quando}'. Use o formato AAAA-MM-DDTHH:MM (hoje é {datetime.now():%Y-%m-%d %H:%M})."
    if data < datetime.now().replace(second=0, microsecond=0):
        return f"Esse horário ({data:%d/%m/%Y %H:%M}) já passou. Confirme com o usuário."
    item = ctx.lembretes.criar(texto, data)
    return f"Lembrete criado para {descrever(data)}: {item['texto']} (id {item['id']})."


@ferramenta("Lista os lembretes que ainda vão tocar.")
def listar_lembretes(ctx) -> str:
    itens = ctx.lembretes.pendentes()
    if not itens:
        return "Nenhum lembrete pendente."
    return "\n".join(f"- {descrever(datetime.fromisoformat(i['quando']))}: {i['texto']} (id {i['id']})" for i in itens)


@ferramenta("Cancela um lembrete pendente.", qual="O id do lembrete ou um pedaço do texto dele")
def cancelar_lembrete(ctx, qual: str) -> str:
    item = ctx.lembretes.cancelar(qual)
    return f"Cancelei: {item['texto']}." if item else f"Não achei lembrete pendente com '{qual}'."


# ============================================================ Obsidian

def _vault(ctx):
    v = getattr(ctx, "obsidian", None)
    if v is None:
        return None, ("O Obsidian não está configurado. Peça ao usuário para colocar o caminho do vault em "
                      "obsidian.vault no config.yaml (ex.: C:/Users/nome/Documents/MeuVault) e reabrir a ASTRA.")
    return v, ""


def _achar_nota(vault, nome: str) -> Path | None:
    nome = nome.strip().removesuffix(".md")
    try:
        direto = vault.caminho_seguro(nome + ".md")
        if direto.is_file():
            return direto
    except PermissionError:
        return None
    alvo = nome.lower().split("/")[-1]
    notas = vault.arquivos()
    for comparar in (lambda p: p.stem.lower() == alvo, lambda p: alvo in p.stem.lower()):
        achadas = [p for p in notas if comparar(p)]
        if achadas:
            return min(achadas, key=lambda p: len(p.stem))
    return None


def _nota_diaria(ctx, vault) -> Path:
    modelo = ctx.cfg.get("obsidian", {}).get("nota_diaria", "Diário/{data}.md")
    return vault.caminho_seguro(modelo.replace("{data}", datetime.now().strftime("%Y-%m-%d")))


@ferramenta("Procura nas notas do Obsidian do usuário (o 'segundo cérebro' dele) e mostra os trechos mais parecidos.",
            consulta="O que procurar nas notas")
def buscar_notas(ctx, consulta: str) -> str:
    vault, erro = _vault(ctx)
    if erro:
        return erro
    trechos = vault.buscar(consulta, 5, 0.8)
    nomes = [p for p in vault.arquivos() if any(w in p.stem.lower() for w in consulta.lower().split() if len(w) > 3)]
    saida = [f"- [{t.titulo}] {t.texto[:500]}" for t in trechos]
    saida += [f"- [{vault._relativo(p)}] (o nome da nota combina)" for p in nomes[:5]
              if vault._relativo(p) not in {t.titulo for t in trechos}]
    return "\n".join(saida) if saida else "Nada encontrado nas notas."


@ferramenta("Lê uma nota inteira do Obsidian (ou 'hoje' para a nota diária).",
            nota="Nome ou caminho da nota (ex.: 'Projeto Lumos' ou 'Projetos/Lumos')")
def ler_nota(ctx, nota: str) -> str:
    nome = nota
    vault, erro = _vault(ctx)
    if erro:
        return erro
    if nome.strip().lower() in ("hoje", "diário", "diario", "diária", "diaria", "nota diária", "nota de hoje"):
        p = _nota_diaria(ctx, vault)
    else:
        p = _achar_nota(vault, nome)
    if not p or not p.is_file():
        return f"Não achei a nota '{nome}'."
    return f"# {vault._relativo(p)}\n\n{p.read_text(encoding='utf-8', errors='replace')[:6000]}"


@ferramenta("Cria uma nota nova no Obsidian do usuário (em Markdown). Use quando ele pedir para anotar, registrar ou "
            "criar uma nota no Obsidian.",
            titulo="Título da nota", conteudo="Conteúdo em Markdown",
            pasta="Pasta dentro do vault (vazio = a pasta padrão da ASTRA)")
def criar_nota(ctx, titulo: str, conteudo: str, pasta: str = "") -> str:
    vault, erro = _vault(ctx)
    if erro:
        return erro
    pasta = pasta.strip() or ctx.cfg.get("obsidian", {}).get("pasta", "ASTRA")
    cabecalho = f"---\ncriado: {datetime.now():%Y-%m-%d %H:%M}\norigem: ASTRA\n---\n\n"
    try:
        destino = vault.guardar(titulo.strip() + ".md", (cabecalho + conteudo.strip() + "\n").encode("utf-8"), pasta)
    except (ValueError, PermissionError) as e:
        return f"Não consegui criar a nota: {e}"
    return (f"Nota criada no Obsidian: {vault._relativo(destino)} (vault '{vault.pasta.name}', "
            f"arquivo {destino}). Diga ao usuário em que pasta ela ficou.")


@ferramenta("Acrescenta texto no fim de uma nota do Obsidian (ou na nota diária de hoje).",
            nota="Nome da nota, ou 'hoje' para a nota diária", texto="O que acrescentar (Markdown)")
def anexar_nota(ctx, nota: str, texto: str) -> str:
    nome = nota
    vault, erro = _vault(ctx)
    if erro:
        return erro
    diaria = nome.strip().lower() in ("hoje", "diário", "diario", "diária", "diaria", "nota diária", "nota de hoje")
    p = _nota_diaria(ctx, vault) if diaria else _achar_nota(vault, nome)
    if not p:
        return f"Não achei a nota '{nome}'. Se quiser, crie com criar_nota."
    p.parent.mkdir(parents=True, exist_ok=True)
    antes = p.read_text(encoding="utf-8", errors="replace") if p.exists() else f"# {datetime.now():%d/%m/%Y}\n"
    p.write_text(antes.rstrip("\n") + "\n\n" + texto.strip() + "\n", encoding="utf-8")
    vault.indexar_arquivo(p)
    return f"Acrescentei em {vault._relativo(p)}."


# ============================================================ controle do PC (Windows)

PROGRAMAS = {
    "bloco de notas": "notepad", "notepad": "notepad", "calculadora": "calc", "paint": "mspaint",
    "explorador": "explorer", "explorador de arquivos": "explorer", "arquivos": "explorer",
    "prompt": "cmd", "cmd": "cmd", "terminal": "wt", "powershell": "powershell",
    "configurações": "ms-settings:", "configuracoes": "ms-settings:", "gerenciador de tarefas": "taskmgr",
    "spotify": "spotify:", "whatsapp": "whatsapp:", "câmera": "microsoft.windows.camera:", "camera": "microsoft.windows.camera:",
    "chrome": "chrome", "google chrome": "chrome", "edge": "msedge", "navegador": "https://www.google.com",
    "vscode": "code", "vs code": "code", "visual studio code": "code", "obsidian": "obsidian:",
    "word": "winword", "excel": "excel", "powerpoint": "powerpnt", "outlook": "outlook",
}
TECLAS = {  # teclas de mídia e volume do Windows (as mesmas do teclado)
    "tocar_pausar": 0xB3, "proxima": 0xB0, "anterior": 0xB1, "parar": 0xB2,
    "aumentar_volume": 0xAF, "diminuir_volume": 0xAE, "mudo": 0xAD,
}


def _pode_controlar(ctx) -> str:
    if not ctx.cfg.get("pc", {}).get("controle", True):
        return "O controle do computador está desligado (pc.controle no config.yaml)."
    if sys.platform != "win32":
        return "Controlar o computador só funciona no Windows por enquanto."
    return ""


def _atalhos_menu_iniciar() -> list[Path]:
    pastas = [Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "Microsoft/Windows/Start Menu/Programs",
              Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs"]
    return [p for pasta in pastas if pasta.is_dir() for p in pasta.rglob("*.lnk")]


def _iniciar(alvo: str) -> None:
    os.startfile(alvo)  # type: ignore[attr-defined]  # só existe no Windows


@ferramenta("Abre um programa no computador (ex.: Spotify, Chrome, Bloco de Notas, Calculadora, VS Code, Word).",
            programa="Nome do programa")
def abrir_programa(ctx, programa: str) -> str:
    nome = programa
    erro = _pode_controlar(ctx)
    if erro:
        return erro
    chave = nome.strip().lower()
    if chave in PROGRAMAS:
        try:
            _iniciar(PROGRAMAS[chave])
            return f"Abri {nome}."
        except OSError:
            pass  # não está instalado com esse nome: procura no menu Iniciar
    atalhos = _atalhos_menu_iniciar()
    achados = [a for a in atalhos if a.stem.lower() == chave] or [a for a in atalhos if chave in a.stem.lower()]
    if not achados:
        return f"Não achei o programa '{nome}' no menu Iniciar."
    atalho = min(achados, key=lambda a: len(a.stem))
    _iniciar(str(atalho))
    return f"Abri {atalho.stem}."


@ferramenta("Abre um site no navegador do computador. Se não for um endereço, pesquisa no Google.",
            endereco="Endereço (ex.: youtube.com) ou o que pesquisar")
def abrir_site(ctx, endereco: str) -> str:
    erro = _pode_controlar(ctx)
    if erro:
        return erro
    e = endereco.strip()
    if re.match(r"^https?://", e):
        url = e
    elif re.match(r"^[\w-]+(\.[\w-]+)+(/\S*)?$", e):
        url = "https://" + e
    else:
        url = "https://www.google.com/search?q=" + quote(e)
    webbrowser.open(url)
    return f"Abri {url} no navegador."


@ferramenta("Controla a música e o volume do computador (funciona com Spotify, YouTube e outros players).",
            acao="Uma de: tocar_pausar, proxima, anterior, parar, aumentar_volume, diminuir_volume, mudo",
            vezes="Para o volume: quantos passos (cada passo = 2%). Padrão 5")
def midia(ctx, acao: str, vezes: int = 5) -> str:
    erro = _pode_controlar(ctx)
    if erro:
        return erro
    acao = acao.strip().lower().replace(" ", "_").replace("ó", "o").replace("í", "i")
    apelidos = {"pausar": "tocar_pausar", "tocar": "tocar_pausar", "play": "tocar_pausar", "pause": "tocar_pausar",
                "proximo": "proxima", "pular": "proxima", "voltar": "anterior", "aumentar": "aumentar_volume",
                "diminuir": "diminuir_volume", "abaixar": "diminuir_volume", "silenciar": "mudo"}
    acao = apelidos.get(acao, acao)
    if acao not in TECLAS:
        return f"Ação desconhecida. Use uma de: {', '.join(TECLAS)}."
    import ctypes
    repetir = max(1, min(int(vezes), 50)) if "volume" in acao else 1
    for _ in range(repetir):
        ctypes.windll.user32.keybd_event(TECLAS[acao], 0, 0, 0)       # type: ignore[attr-defined]
        ctypes.windll.user32.keybd_event(TECLAS[acao], 0, 2, 0)       # type: ignore[attr-defined]
    return f"Feito: {acao.replace('_', ' ')}."


@ferramenta("Bloqueia a tela do computador (pede a senha do Windows para voltar).")
def bloquear_pc(ctx) -> str:
    erro = _pode_controlar(ctx)
    if erro:
        return erro
    import ctypes
    ctypes.windll.user32.LockWorkStation()  # type: ignore[attr-defined]
    return "Tela bloqueada."


# ============================================================ notícias e resumo do dia

@ferramenta("Últimas notícias (de hoje) sobre um assunto, com fonte e link. Vazio = principais notícias do Brasil.",
            tema="Assunto das notícias (ex.: tecnologia, economia, futebol)")
def noticias(ctx, tema: str = "") -> str:
    from ddgs import DDGS
    with DDGS() as d:
        res = d.news(tema.strip() or "Brasil", region=ctx.cfg["coleta"].get("regiao", "br-pt"),
                     max_results=6, timelimit="d") or []
    if not res:
        return "Não encontrei notícias agora."
    return "\n\n".join(f"- {r.get('title')} ({r.get('source', '')}, {str(r.get('date', ''))[:16].replace('T', ' ')})\n"
                       f"  {r.get('url')}\n  {r.get('body', '')[:300]}" for r in res)


@ferramenta("Resumo do dia: data e hora, clima, lembretes de hoje e principais notícias. Use quando pedirem "
            "'resumo do dia', 'bom dia', 'como está meu dia' ou 'o que tenho hoje'.")
def resumo_do_dia(ctx) -> str:
    from astra import ferramentas as F
    partes = [f"Agora: {F.data_hora(ctx)}"]
    cidade = ctx.cfg.get("local", {}).get("cidade", "")
    if cidade:
        try:
            partes.append(F.clima(ctx, cidade))
        except Exception as e:
            partes.append(f"Clima: não consegui ver agora ({e}).")
    else:
        partes.append("Clima: a cidade do usuário não está configurada (local.cidade no config.yaml).")
    hoje = datetime.now().date()
    do_dia = [i for i in ctx.lembretes.pendentes() if datetime.fromisoformat(i["quando"]).date() == hoje]
    partes.append("Lembretes de hoje:\n" + ("\n".join(f"- {i['quando'][11:16]}: {i['texto']}" for i in do_dia)
                                           if do_dia else "- nenhum"))
    try:
        partes.append("Notícias:\n" + noticias(ctx, ""))
    except Exception as e:
        partes.append(f"Notícias: não consegui buscar agora ({e}).")
    return "\n\n".join(partes)
