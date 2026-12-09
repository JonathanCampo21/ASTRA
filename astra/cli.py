"""Linha de comando da ASTRA.  Uso: python -m astra <comando>   (python -m astra -h para ajuda)"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from astra import __version__
from astra.config import Config
from astra.models import PERFIS, detectar_vram_gb, perfil_por_vram

console = Console()


def _log(msg: str) -> None:
    console.print(msg)


def _astra(cfg: Config):
    from astra.agente import Astra
    from astra.llm import OllamaIndisponivel
    try:
        a = Astra(cfg, log=_log)
        a.llm.modelos_instalados()
        return a
    except OllamaIndisponivel as e:
        console.print(f"[red]{e}[/red]")
        sys.exit(1)


# ------------------------------------------------------------ doctor
def cmd_doctor(cfg: Config, args) -> None:
    from astra.llm import LLM, OllamaIndisponivel
    vram = detectar_vram_gb()
    console.print(Panel.fit(f"ASTRA {__version__} — diagnóstico", style="cyan"))
    console.print(f"Python: {sys.version.split()[0]}")
    console.print(f"GPU NVIDIA: {f'{vram:.1f} GB de VRAM' if vram else 'não detectada (vai usar CPU, ou GPU AMD/Apple via Ollama)'}")
    sugerido = perfil_por_vram(vram)
    console.print(f"Perfil sugerido: [bold]{sugerido.nome}[/bold] → {sugerido.modelo_chat}")
    console.print(f"Perfil em uso (config.yaml): [bold]{cfg['perfil']}[/bold] → modelo [bold]{cfg.modelo_chat}[/bold]")

    t = Table(title="Perfis disponíveis")
    for c in ("perfil", "VRAM mín.", "modelo (Ollama)", "base p/ fine-tuning", "obs."):
        t.add_column(c)
    for p in PERFIS.values():
        t.add_row(p.nome, f"{p.vram_min_gb:g} GB", p.modelo_chat, p.modelo_finetune, p.descricao)
    console.print(t)

    llm = LLM(cfg["ollama_host"], cfg.modelo_chat, cfg["modelo_embeddings"])
    try:
        instalados = llm.modelos_instalados()
        console.print(f"[green]Ollama OK[/green] em {cfg['ollama_host']}")
    except OllamaIndisponivel as e:
        console.print(f"[red]{e}[/red]")
        return
    for m in _modelos(cfg):
        ok = any(i == m or i == f"{m}:latest" or i.split(":")[0] == m for i in instalados)
        console.print(f"  {'[green]✓' if ok else '[red]✗'} {m}[/]" + ("" if ok else "  → rode: python -m astra instalar"))


def _modelos(cfg: Config) -> list[str]:
    """Modelos que a ASTRA usa: conversa, embeddings e (se ligado) o de visão, que lê imagens."""
    lista = [cfg.modelo_chat, cfg["modelo_embeddings"]]
    ac = cfg.get("acervo") or {}
    if ac.get("ler_imagens", True) and ac.get("modelo_visao"):
        lista.append(ac["modelo_visao"])
    return lista


def cmd_instalar(cfg: Config, args) -> None:
    from astra.llm import LLM, OllamaIndisponivel
    llm = LLM(cfg["ollama_host"], cfg.modelo_chat, cfg["modelo_embeddings"])
    try:
        instalados = llm.modelos_instalados()
    except OllamaIndisponivel as e:
        console.print(f"[red]{e}[/red]")
        sys.exit(1)
    for m in _modelos(cfg):
        if any(i == m or i == f"{m}:latest" for i in instalados):
            console.print(f"[green]✓ {m}[/green] já está instalado")
            continue
        if not _baixar_com_paciencia(llm, m):
            sys.exit(1)


def _baixar_com_paciencia(llm, modelo: str, tentativas: int = 30) -> bool:
    """Baixa um modelo; se a internet cair, espera e continua de onde parou (o Ollama guarda o que já veio)."""
    console.print(f"[cyan]Baixando {modelo}...[/cyan] (pode demorar na primeira vez)")
    for n in range(1, tentativas + 1):
        try:
            llm.baixar_modelo(modelo, progresso=lambda s: console.print(f"  {s:<60}", end="\r"))
            console.print(f"\n[green]✓ {modelo}[/green]")
            return True
        except KeyboardInterrupt:
            console.print(f"\n[yellow]Download pausado.[/yellow] O que já baixou fica guardado: rode "
                          "[bold]astra instalar[/bold] de novo para continuar.")
            sys.exit(130)
        except Exception as e:
            espera = min(10 * n, 60)
            motivo = str(e).split("(status code")[0].strip()[-160:]
            console.print(f"\n[yellow]A conexão falhou (tentativa {n} de {tentativas}). "
                          f"Continuo de onde parou em {espera}s...[/yellow]\n[dim]{motivo}[/dim]")
            time.sleep(espera)
    console.print(f"[red]Não consegui baixar {modelo}. Verifique a internet e rode 'astra instalar' de novo.[/red]")
    return False


# ------------------------------------------------------------ aprender
def cmd_aprender(cfg: Config, args) -> None:
    a = _astra(cfg)
    temas = args.tema or None
    console.print(f"[cyan]Aprendendo sobre: {', '.join(temas or cfg['temas'])}[/cyan]")
    r = a.aprender(temas, args.max)
    console.print(f"[green]Pronto:[/green] {r['documentos']} páginas novas, {r['trechos']} trechos na memória "
                  f"(total: {a.memoria.total()}).")


def cmd_auto(cfg: Config, args) -> None:
    a = _astra(cfg)
    horas = args.horas or cfg["auto"]["intervalo_horas"]
    console.print(f"[cyan]Modo automático: aprende a cada {horas}h. Ctrl+C para parar.[/cyan]")
    while True:
        try:
            r = a.aprender()
            console.print(f"[green]{time.strftime('%d/%m %H:%M')}[/green] +{r['documentos']} páginas, "
                          f"+{r['trechos']} trechos. Próxima rodada em {horas}h.")
            time.sleep(horas * 3600)
        except KeyboardInterrupt:
            console.print("Parado.")
            return


def cmd_ensinar(cfg: Config, args) -> None:
    a = _astra(cfg)
    for caminho in args.arquivos:
        p = Path(caminho)
        arquivos = [x for x in p.rglob("*") if x.suffix.lower() in (".txt", ".md")] if p.is_dir() else [p]
        for arq in arquivos:
            texto = arq.read_text(encoding="utf-8", errors="ignore")
            n = a.memoria.adicionar_texto(texto, arq.name, origem=str(arq.resolve()))
            console.print(f"[green]+[/green] {arq.name}: {n} trechos")


# ------------------------------------------------------------ conversa
def _imprimir_resposta(a, pergunta: str) -> None:
    mostrar = a.cfg["conversa"]["mostrar_raciocinio"]
    estado = {"pensando": False}

    def escrever(t: str) -> None:
        if estado["pensando"]:
            sys.stdout.write("\n\n")
            estado["pensando"] = False
        sys.stdout.write(t)
        sys.stdout.flush()

    def pensar(t: str) -> None:
        if mostrar:
            if not estado["pensando"]:
                console.print("[dim]💭 raciocínio:[/dim]")
                estado["pensando"] = True
            sys.stdout.write(f"\033[2m{t}\033[0m")
            sys.stdout.flush()

    def ferramenta(nome: str, argumentos: dict) -> None:
        console.print(f"\n[dim]🔧 {nome}({', '.join(f'{k}={v!r}' for k, v in argumentos.items())[:120]})[/dim]")

    console.print(f"[bold magenta]{a.cfg['nome']}:[/bold magenta] ", end="")
    r = a.responder(pergunta, escrever, pensar, ferramenta)
    print()
    extras = []
    if r.leitura:
        extras.append(f"humor: {r.leitura.humor}")
    if r.fontes:
        console.print("[dim]Fontes da memória:[/dim]")
        for i, t in enumerate(r.fontes, 1):
            console.print(f"[dim]  [{i}] {t.titulo[:70]} — {t.url}[/dim]")
    if extras:
        console.print(f"[dim]({'; '.join(extras)})[/dim]")


def cmd_perguntar(cfg: Config, args) -> None:
    a = _astra(cfg)
    _imprimir_resposta(a, " ".join(args.pergunta))


AJUDA_CHAT = """Comandos: /sair  /nova (esquece a conversa atual)  /lembrar <fato>  /esquecer <palavra>
           /aprender <tema>  /persona  /memoria  /pensar (liga/desliga raciocínio visível)  /ajuda"""


def cmd_chat(cfg: Config, args) -> None:
    a = _astra(cfg)
    console.print(Panel.fit(f"{a.cfg['nome']} • modelo {a.llm.modelo} • {a.memoria.total()} trechos na memória"
                            + (f" • plugins: {', '.join(a.plugins)}" if a.plugins else ""), style="magenta"))
    console.print(f"[dim]{AJUDA_CHAT}[/dim]")
    while True:
        try:
            entrada = console.input("\n[bold cyan]Você:[/bold cyan] ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not entrada:
            continue
        if entrada.startswith("/"):
            cmd, _, resto = entrada.partition(" ")
            if cmd in ("/sair", "/exit", "/q"):
                return
            elif cmd == "/nova":
                a.nova_conversa(); console.print("[dim]Conversa nova.[/dim]")
            elif cmd == "/lembrar":
                console.print(a.persona.lembrar(resto))
            elif cmd == "/esquecer":
                console.print(f"Removidos {a.persona.esquecer(resto)} fatos.")
            elif cmd == "/aprender":
                r = a.aprender([resto] if resto else None, 5)
                console.print(f"+{r['documentos']} páginas, +{r['trechos']} trechos.")
            elif cmd == "/persona":
                console.print(Panel(a.persona.prompt_sistema(), title="Persona atual"))
            elif cmd == "/memoria":
                _mostrar_stats(a)
            elif cmd == "/pensar":
                c = a.cfg["conversa"]; c["mostrar_raciocinio"] = not c["mostrar_raciocinio"]
                a.cfg.dados["pensar"] = c["mostrar_raciocinio"]
                console.print(f"Raciocínio visível: {'ligado' if c['mostrar_raciocinio'] else 'desligado'}")
            else:
                console.print(f"[dim]{AJUDA_CHAT}[/dim]")
            continue
        try:
            _imprimir_resposta(a, entrada)
        except KeyboardInterrupt:
            console.print("\n[dim](interrompido)[/dim]")
        except Exception as e:  # erro do Ollama, da rede etc.: avisa e continua o chat
            console.print(f"\n[red]Erro: {e}[/red]")
            if "not found" in str(e).lower():
                console.print("[yellow]Parece que falta um modelo. Rode: python -m astra instalar[/yellow]")


# ------------------------------------------------------------ persona / stats
def cmd_persona(cfg: Config, args) -> None:
    a = _astra(cfg)
    if args.absorver:
        texto = Path(args.absorver).read_text(encoding="utf-8", errors="ignore")
        r = a.persona.absorver(a.llm, texto)
        console.print(Panel(str(r), title="Personalidade absorvida"))
    elif args.resetar:
        a.persona.resetar_personalidade()
        console.print("Personalidade absorvida apagada (volta à do config.yaml).")
    console.print(Panel(a.persona.prompt_sistema(), title="Persona atual"))


def _mostrar_stats(a) -> None:
    s = a.registro.estatisticas()
    console.print(f"Páginas aprendidas: [bold]{s['documentos']}[/bold] • trechos na memória: "
                  f"[bold]{a.memoria.total()}[/bold] • última coleta: {s['ultima_coleta'] or '-'}")
    for tema, n in s["por_tema"]:
        console.print(f"  {tema}: {n}")
    console.print(f"Fatos sobre você: {len(a.persona.dados['usuario']['fatos'])} • "
                  f"interações: {a.persona.dados['interacoes']}")


def cmd_stats(cfg: Config, args) -> None:
    _mostrar_stats(_astra(cfg))


# ------------------------------------------------------------ servidor / acervo
def cmd_servidor(cfg: Config, args) -> None:
    from astra.agente import Astra
    from astra.llm import OllamaIndisponivel
    from astra.servidor import rodar
    # Não exige o Ollama no ar: ao iniciar com o Windows ele pode demorar mais que a ASTRA.
    a = Astra(cfg, log=_log)
    try:
        a.llm.modelos_instalados()
    except OllamaIndisponivel as e:
        console.print(f"[yellow]Aviso: {e} A interface abre mesmo assim e funciona quando o Ollama subir.[/yellow]")
    host = "0.0.0.0" if args.rede else args.host
    rodar(a, host, args.porta, False if args.sem_navegador else None)


def cmd_acervo(cfg: Config, args) -> None:
    a = _astra(cfg)
    console.print(f"[dim]Pasta do acervo: {a.acervo.pasta}[/dim]")
    if args.acao == "sincronizar":
        r = a.sincronizar_acervo()
        console.print(f"[green]Acervo sincronizado:[/green] {r.resumo()}")
        for e in r.erros or []:
            console.print(f"  [yellow]{e}[/yellow]")
    elif args.acao == "listar":
        itens = a.acervo.listar()
        for i in itens:
            marca = "[green]✓[/green]" if i["indexado"] else "[yellow]…[/yellow]"
            console.print(f"  {marca} {i['caminho']} [dim]({i['trechos']} trechos)[/dim]")
        console.print(f"{len(itens)} arquivos, {a.acervo.total_trechos()} trechos indexados.")
    elif args.acao == "buscar":
        termo = " ".join(args.termo or [])
        if not termo:
            console.print("Use: python -m astra acervo buscar <o que procurar>")
            return
        for t in a.acervo.buscar(termo, 5):
            console.print(Panel(t.texto[:600], title=f"{t.titulo} [dim](distância {t.distancia:.2f})[/dim]"))


def cmd_windows(cfg: Config, args) -> None:
    from astra import sistema
    porta = cfg["servidor"]["porta"]
    try:
        if args.acao == "instalar":
            if args.rede and not cfg["servidor"].get("senha"):
                console.print("[red]Para abrir na rede, defina servidor.senha no config.yaml antes.[/red]")
                return
            for p in sistema.instalar(porta, rede=args.rede):
                console.print(f"[green]✓[/green] {p}")
            console.print("Pronto! A ASTRA vai iniciar escondida sempre que você entrar no Windows"
                          + (" (aberta para a rede)" if args.rede else "") + ".")
            console.print("Para abrir: atalho [bold]ASTRA[/bold] na área de trabalho. Para iniciar agora sem "
                          "reiniciar o PC: dê dois cliques em 'Abrir ASTRA.bat'.")
        elif args.acao == "remover":
            removidos = sistema.remover()
            console.print("Removido: " + ", ".join(p.name for p in removidos) if removidos else "Nada para remover.")
        else:
            console.print("Inicia com o Windows: " + ("[green]sim[/green]" if sistema.instalado() else "não"))
    except RuntimeError as e:
        console.print(f"[red]{e}[/red]")


def cmd_remoto(cfg: Config, args) -> None:
    """Liga/desliga o acesso de qualquer lugar (Tailscale) e mostra o endereço."""
    from astra import remoto
    exe = remoto.executavel()
    if not exe:
        console.print("O Tailscale não está instalado neste PC.\n"
                      f"1. Instale: [bold]{remoto.INSTALAR}[/bold] (no PC e no celular) e entre com a mesma conta.\n"
                      "2. Rode de novo: [bold]astra remoto ligar[/bold]")
        return
    porta = cfg["servidor"]["porta"]
    if args.acao == "ligar":
        r = remoto.ligar(exe, porta)
        saida = (r.stdout + r.stderr).strip()
        if r.returncode != 0:
            console.print(f"[red]O Tailscale recusou:[/red]\n{saida}")
            console.print("Se ele mostrar um link pedindo para ativar HTTPS/Serve, abra o link, ative e rode de novo.")
            return
        if saida:
            console.print(saida)
    elif args.acao == "desligar":
        remoto.desligar(exe)
        console.print("Acesso de fora desligado.")
        return
    e = remoto.estado(exe)
    if not e["conectado"]:
        console.print(f"[yellow]O Tailscale não está conectado.[/yellow] Abra o app do Tailscale e entre na conta. {e.get('erro', '')}")
        return
    console.print(f"[green]Endereço de qualquer lugar:[/green] [bold]{e['endereco']}[/bold]")
    console.print("Abra esse endereço no celular (com o app do Tailscale ligado, na mesma conta). "
                  "A ASTRA precisa estar aberta neste PC.")
    if not cfg["servidor"].get("senha"):
        console.print("[yellow]Dica:[/yellow] defina servidor.senha no config.yaml. Só os seus aparelhos entram na "
                      "rede Tailscale, mas a senha protege se alguém pegar um deles.")


# ------------------------------------------------------------ fine-tuning
def cmd_dataset(cfg: Config, args) -> None:
    from astra.dataset import gerar_dataset
    a = _astra(cfg)
    saida = cfg.pasta_dados / "finetune" / "dataset.jsonl"
    n = gerar_dataset(a, saida, args.max or cfg["finetune"]["max_trechos"], log=_log)
    console.print(f"[green]{n} exemplos salvos em {saida}[/green]")
    console.print("Próximo passo (precisa de GPU NVIDIA): python -m astra finetune")


def cmd_finetune(cfg: Config, args) -> None:
    from astra.finetune import treinar
    treinar(cfg, log=_log)


# ------------------------------------------------------------ main
def _sem_terminal() -> None:
    """Rodando escondida (pythonw, ao iniciar com o Windows) não há terminal: grava num arquivo."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    from astra.config import RAIZ
    log = RAIZ / "data" / "servidor.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    f = open(log, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or f
    sys.stderr = sys.stderr or f



def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="astra", description="ASTRA — IA local que aprende com a internet")
    ap.add_argument("--config", help="caminho do config.yaml")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="verifica GPU, Ollama e modelos")
    sub.add_parser("instalar", help="baixa os modelos do perfil escolhido")
    p = sub.add_parser("aprender", help="busca e estuda os temas na internet")
    p.add_argument("-t", "--tema", action="append", help="tema (pode repetir). Sem isso, usa os do config")
    p.add_argument("-m", "--max", type=int, help="resultados por tema")
    p = sub.add_parser("auto", help="aprende sozinha de tempos em tempos")
    p.add_argument("--horas", type=float)
    p = sub.add_parser("ensinar", help="ensina arquivos .txt/.md seus (ou uma pasta)")
    p.add_argument("arquivos", nargs="+")
    p = sub.add_parser("perguntar", help="faz uma pergunta e sai")
    p.add_argument("pergunta", nargs="+")
    sub.add_parser("chat", help="conversa interativa")
    p = sub.add_parser("persona", help="mostra/absorve/reseta a personalidade")
    p.add_argument("--absorver", metavar="ARQUIVO", help="texto de onde absorver personalidade")
    p.add_argument("--resetar", action="store_true")
    sub.add_parser("stats", help="o que ela já aprendeu")
    p = sub.add_parser("servidor", help="abre a interface visual no navegador")
    p.add_argument("--host", help="endereço (padrão do config.yaml: 127.0.0.1)")
    p.add_argument("--porta", type=int)
    p.add_argument("--rede", action="store_true", help="aceita conexões da rede local (exige servidor.senha)")
    p.add_argument("--sem-navegador", action="store_true", help="não abre o navegador sozinho")
    p = sub.add_parser("acervo", help="sincroniza, lista ou busca no acervo de documentos")
    p.add_argument("acao", choices=["sincronizar", "listar", "buscar"])
    p.add_argument("termo", nargs="*")
    p = sub.add_parser("windows", help="iniciar a ASTRA junto com o Windows e criar atalho")
    p.add_argument("acao", choices=["instalar", "remover", "status"])
    p.add_argument("--rede", action="store_true", help="já iniciar aberta para celular/TV (exige senha)")
    p = sub.add_parser("remoto", help="usar de qualquer lugar com internet (Tailscale, com HTTPS)")
    p.add_argument("acao", choices=["ligar", "desligar", "status"], nargs="?", default="status")
    p = sub.add_parser("dataset", help="gera dataset de perguntas/respostas para fine-tuning")
    p.add_argument("-m", "--max", type=int)
    sub.add_parser("finetune", help="treina um LoRA com o dataset e instala no Ollama")

    args = ap.parse_args(argv)
    _sem_terminal()
    cfg = Config.carregar(args.config)
    cmds = {"doctor": cmd_doctor, "instalar": cmd_instalar, "aprender": cmd_aprender, "auto": cmd_auto,
            "ensinar": cmd_ensinar, "perguntar": cmd_perguntar, "chat": cmd_chat, "persona": cmd_persona,
            "stats": cmd_stats, "servidor": cmd_servidor, "acervo": cmd_acervo, "windows": cmd_windows, "remoto": cmd_remoto, "dataset": cmd_dataset, "finetune": cmd_finetune}
    cmds[args.cmd](cfg, args)
