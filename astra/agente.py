"""O cérebro da ASTRA: junta persona, humor, memória, ferramentas e o modelo local."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable
from urllib.parse import quote

from astra import ferramentas as F
from astra.acervo import Acervo
from astra import humor
from astra.coletor import Coletor, Documento, Registro
from astra.claude import Claude, pediu_claude
from astra.config import RAIZ, Config
from astra.conversas import Conversas
from astra.lembretes import Lembretes
from astra.llm import LLM
from astra.memoria import Memoria, Trecho, formatar_contexto
from astra.nas import Nas
from astra.persona import Persona
from astra.visao import Visao

DISTANCIA_PAPO = 0.4  # em conversa casual, só usa conhecimento muito ligado ao assunto

REGRAS = """Regras:
- Agora é {hoje}. Seu conhecimento interno pode estar desatualizado: para fatos recentes, use as ferramentas.
- Se houver "Conhecimento" abaixo e ele for útil para a pergunta, use-o e marque de onde veio com [1], [2].
  Só marque quando a informação veio mesmo daquela fonte. Em conversa casual, desabafo ou opinião, não marque nada.
- Estilo: elegante, sóbrio e caloroso, como uma assistente pessoal refinada. Nunca use emojis.
  Não assine as mensagens e não feche com fórmulas repetidas. Faça no máximo uma pergunta por resposta.
- Fontes que começam com acervo:// são documentos do próprio usuário (o acervo): dê prioridade a elas
  em perguntas sobre os assuntos, arquivos e projetos dele.
- Nunca invente fontes, links ou números. Se não souber e não conseguir descobrir, diga.
- Use ferramentas quando ajudarem (pesquisar, calcular, ler páginas, lembrar fatos do usuário).
- Para tempo, clima, temperatura ou chuva, use a ferramenta `clima` (dados ao vivo); nunca chute a temperatura.
- Quando o usuário contar algo duradouro sobre si, use a ferramenta `lembrar`.
- "Me lembra / me avisa às X" é um lembrete com hora: use `criar_lembrete` (não `lembrar`).
- Fontes que começam com obsidian:// são notas do Obsidian do usuário.
- Nota no Obsidian: use `criar_nota` (ou `anexar_nota`). `guardar_no_acervo` é o acervo da ASTRA, NÃO o Obsidian.
- Nunca diga que fez algo (salvou, criou, anotou, agendou, abriu, enviou) sem ter chamado a ferramenta
  e recebido a confirmação dela. Se a ferramenta devolver erro, conte o erro ao usuário.
- O acervo também é a NAS do usuário: para achar um arquivo pelo nome use `procurar_arquivo`; para organizar,
  `mover_arquivo`.
- Você não chama o Claude sozinha. Se o usuário perguntar como usá-lo: botão Claude na caixa de texto, ou começar
  a mensagem com "Claude,". Nunca diga que consultou o Claude.
- Você roda no computador do usuário e pode controlá-lo (abrir programas e sites, música, volume) com as ferramentas.
- Quando a mensagem trouxer "[Imagem enviada pelo usuário]", aquilo é a leitura da imagem feita pelo seu
  modelo de visão: responda como quem viu a imagem, sem citar esse rótulo.
- Se o usuário estiver falando por voz, responda curto e natural, como numa conversa falada."""


COBRANCA = ("Atenção: na resposta acima você afirmou ter feito uma ação, mas NÃO chamou nenhuma ferramenta, "
            "então nada foi feito de verdade. Chame agora a ferramenta certa (ex.: criar_nota para o Obsidian, "
            "criar_lembrete, guardar_no_acervo). Se não for possível, diga com honestidade que não fez.")
_AFIRMA_ACAO = re.compile(
    r"\b(salvei|criei|anotei|registrei|guardei|agendei|adicionei|acrescentei|marquei|coloquei|converti|"
    r"(?:foi|est[áa]|ficou)\s+(?:salv[ao]|criad[ao]|anotad[ao]|registrad[ao]|guardad[ao]|agendad[ao]))\b",
    re.IGNORECASE)


def afirma_acao(texto: str) -> bool:
    """A resposta diz que uma ação foi feita (nota salva, lembrete criado...)?"""
    return bool(_AFIRMA_ACAO.search(texto or ""))


# só cobra quando o pedido envolve um destino que exige ferramenta ("cria um poema" não conta)
_PEDE_ACAO = re.compile(r"\b(anot[ae]|salv[ae]|registr[ae]|guard[ae]|agend[ae]|notas?|obsidian|lembretes?|"
                        r"me\s+(?:lembr|avis)\w*|acervo|agenda|di[áa]rio)\b", re.IGNORECASE)


def pede_acao(pergunta: str) -> bool:
    return bool(_PEDE_ACAO.search(pergunta or ""))


def _agora() -> str:
    dias = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
    a = datetime.now()
    return f"{dias[a.weekday()]}, {a:%d/%m/%Y %H:%M}"


@dataclass
class RespostaAstra:
    texto: str
    fontes: list[Trecho] = field(default_factory=list)
    leitura: humor.Leitura | None = None
    ferramentas_usadas: list[str] = field(default_factory=list)
    pensamento: str = ""


class Astra:
    def __init__(self, cfg: Config | None = None, log: Callable[[str], None] = print):
        self.cfg = cfg or Config.carregar()
        self.log = log
        c = self.cfg
        self.llm = LLM(c["ollama_host"], c.modelo_chat, c["modelo_embeddings"],
                       c["temperatura"], c["contexto_tokens"], c["conversa"]["manter_modelo"])
        dados = c.pasta_dados
        self.registro = Registro(dados / "registro.db")
        self.coletor = Coletor(c["coleta"], self.registro, dados / "bruto", log=log)
        self.memoria = Memoria(c.pasta_memoria, self.llm.embeddings,
                               c["memoria"]["tamanho_trecho"], c["memoria"]["sobreposicao"])
        ac = c["acervo"]
        # leitura de imagens desligada = sem visão (nem no acervo, nem no chat)
        self.visao = Visao(self.llm, ac["modelo_visao"], log=log) if ac["ler_imagens"] else None
        self.acervo = Acervo(c.pasta_acervo, dados / "acervo_indice", self.llm.embeddings,
                             c["memoria"]["tamanho_trecho"], c["memoria"]["sobreposicao"],
                             ac["tamanho_max_mb"], visao=self.visao)
        if self.visao:
            self.visao.ao_ficar_pronto.append(lambda: self.acervo.sincronizar(log=self.log))
        self.nas = Nas(self.acervo, dados, c["nas"]["tamanho_max_gb"], c["nas"]["dias_lixeira"], log=log)
        self.claude = Claude(c["claude"])
        self.lembretes = Lembretes(dados / "lembretes.json")
        self.conversas = Conversas(dados / "conversas" / "salvas")
        self.obsidian = self._abrir_obsidian()
        self.persona = Persona(dados / "persona.json", c["nome"], c["personalidade"], c["idioma"])
        self.pasta_trabalho = c.pasta_trabalho
        self.pasta_conversas = dados / "conversas"
        self.pasta_conversas.mkdir(exist_ok=True)
        self.plugins = F.carregar_plugins((c.caminho.parent if c.caminho else RAIZ) / "plugins")
        self.historico: list[dict] = []

    def _abrir_obsidian(self) -> Acervo | None:
        """O vault do Obsidian vira uma segunda memória (só as notas .md, links obsidian:// que abrem o app)."""
        vault = str(self.cfg.get("obsidian", {}).get("vault", "") or "").strip()
        if not vault:
            return None
        pasta = Path(vault).expanduser()
        if not pasta.is_dir():
            self.log(f"[yellow]Obsidian: a pasta do vault não existe: {pasta}[/yellow]")
            return None
        nome = pasta.name
        c = self.cfg
        return Acervo(pasta, c.pasta_dados / "obsidian_indice", self.llm.embeddings,
                      c["memoria"]["tamanho_trecho"], c["memoria"]["sobreposicao"], 10, colecao="obsidian",
                      url_de=lambda rel: f"obsidian://open?vault={quote(nome)}&file={quote(rel.removesuffix('.md'))}",
                      extensoes={".md"})

    # ---------------- aprendizado ----------------
    def indexar(self, doc: Documento) -> int:
        n = self.memoria.adicionar(doc)
        self.registro.salvar(doc, n)
        return n

    def aprender(self, temas: list[str] | None = None, maximo: int | None = None) -> dict:
        temas = temas or self.cfg["temas"]
        resumo = {"documentos": 0, "trechos": 0}
        for tema in temas:
            for doc in self.coletor.coletar_tema(tema, maximo):
                resumo["trechos"] += self.indexar(doc)
                resumo["documentos"] += 1
        fixas = self.cfg["coleta"].get("urls_fixas") or []
        if fixas:
            self.log("[bold]URLs fixas[/bold]")
            docs = self.coletor.coletar_urls([{"url": u} for u in fixas], "fixas", forcar=True)
            for doc in docs:
                resumo["trechos"] += self.indexar(doc)
                resumo["documentos"] += 1
        return resumo

    def buscar_conhecimento(self, pergunta: str) -> list[Trecho]:
        """Junta o que for relevante do acervo e da memória da internet, do mais parecido ao menos."""
        mem, ac = self.cfg["memoria"], self.cfg["acervo"]
        trechos = self.acervo.buscar(pergunta, ac["trechos_por_pergunta"], ac["distancia_maxima"])
        if self.obsidian:
            trechos += self.obsidian.buscar(pergunta, ac["trechos_por_pergunta"], ac["distancia_maxima"])
        trechos += self.memoria.buscar(pergunta, mem["trechos_por_pergunta"], mem["distancia_maxima"])
        trechos.sort(key=lambda t: t.distancia)
        return trechos[:max(mem["trechos_por_pergunta"], ac["trechos_por_pergunta"]) + 2]

    def sincronizar_acervo(self):
        r = self.acervo.sincronizar(log=self.log)
        if self.obsidian:
            self.log("Obsidian:")
            ro = self.obsidian.sincronizar(log=self.log)
            r.novos += ro.novos; r.atualizados += ro.atualizados; r.removidos += ro.removidos
            r.trechos += ro.trechos; r.erros += ro.erros
        return r

    # ---------------- conversa ----------------
    def _sistema(self, leitura: humor.Leitura, trechos: list[Trecho]) -> str:
        partes = [self.persona.prompt_sistema(),
                  REGRAS.format(hoje=_agora()),
                  leitura.instrucoes()]
        if leitura.precisa_informacao_atual and not trechos:
            partes.append("Esta pergunta parece precisar de informação atual: considere usar `buscar_web`.")
        ctx = formatar_contexto(trechos)
        if ctx:
            partes.append("Conhecimento (do acervo do usuário e do que você aprendeu na internet):\n\n" + ctx)
        return "\n\n".join(partes)

    def ler_imagens(self, imagens: list) -> str:
        """Imagens enviadas na conversa (PIL) -> o que o modelo de visão leu, pronto para ir junto da pergunta."""
        from astra.visao import LADO_MAX, ModeloVisaoIndisponivel, codificar
        if not self.visao:
            return ("[Imagem enviada pelo usuário]: a leitura de imagens está desligada (acervo.ler_imagens "
                    "no config.yaml). Explique isso ao usuário.")
        partes = []
        for i, img in enumerate(imagens, 1):
            rotulo = "[Imagem enviada pelo usuário" + (f" {i}]" if len(imagens) > 1 else "]")
            try:
                leitura = self.visao.ler_png(codificar(img, LADO_MAX), "imagem colada no chat")
                partes.append(f"{rotulo} (lida pelo seu modelo de visão)\n{leitura}")
            except ModeloVisaoIndisponivel as e:
                partes.append(f"{rotulo}: não consegui ver a imagem agora. {e} Explique isso ao usuário.")
            except Exception as e:
                partes.append(f"{rotulo}: erro ao ler a imagem ({e}). Explique isso ao usuário.")
        return "\n\n".join(partes)

    # ---------------- Claude (só quando o usuário pede) ----------------
    def quer_claude(self, texto: str) -> bool:
        return self.claude.via != "desligado" and pediu_claude(texto)

    def responder_com_claude(self, pergunta: str, historico: list[dict], imagens: list | None = None,
                             ao_escrever: Callable[[str], None] | None = None,
                             ao_enviar: Callable[[list[str]], None] | None = None) -> RespostaAstra:
        """Manda ao Claude a pergunta, o fim desta conversa e só os arquivos citados pelo nome completo."""
        from astra.visao import IMAGENS, LADO_MAX, abrir_imagem, codificar
        fotos = [codificar(img, LADO_MAX) for img in imagens or []]
        textos, fontes = [], []
        for arq in self.nas.citados(pergunta):
            rel = arq.relative_to(self.acervo.pasta).as_posix()
            try:
                if arq.suffix.lower() in IMAGENS:
                    fotos.append(codificar(abrir_imagem(arq.read_bytes()), LADO_MAX))
                else:
                    textos.append({"nome": rel, "texto": self.acervo.ler(arq) or "(não consegui ler texto neste arquivo)"})
            except Exception as e:
                textos.append({"nome": rel, "texto": f"(erro ao ler o arquivo: {e})"})
            fontes.append(Trecho("", f"acervo://{rel}", rel, "acervo", 0.0))
        if ao_enviar:
            ao_enviar([f.titulo for f in fontes])
        texto = self.claude.perguntar(pergunta, historico, textos, fotos, ao_escrever)
        return RespostaAstra(texto=texto, fontes=fontes, ferramentas_usadas=["claude"])

    def responder(self, pergunta: str, ao_escrever: Callable[[str], None] | None = None,
                  ao_pensar: Callable[[str], None] | None = None,
                  ao_usar_ferramenta: Callable[[str, dict], None] | None = None,
                  ao_ler: Callable[[humor.Leitura, list[Trecho]], None] | None = None,
                  ao_corrigir: Callable[[str, str], None] | None = None,
                  historico: list[dict] | None = None) -> RespostaAstra:
        """Responde à pergunta. `historico` é a conversa em andamento (a interface tem uma por aparelho);
        sem ele, usa a conversa do terminal."""
        hist = self.historico if historico is None else historico
        conv = self.cfg["conversa"]
        leitura = humor.analisar(self.llm if conv["analisar_humor"] else None, pergunta,
                                 rapido=conv["resposta_rapida"])
        trechos = self.buscar_conhecimento(pergunta)
        if leitura.intencao in ("conversa", "desabafo", "opiniao"):  # papo: só entra o que for bem parecido
            trechos = [t for t in trechos if t.distancia <= DISTANCIA_PAPO]
        if ao_ler:
            ao_ler(leitura, trechos)
        pensar = bool(self.cfg["pensar"] or (conv["raciocinio_automatico"] and leitura.complexidade == "complexa"))

        msgs = [{"role": "system", "content": self._sistema(leitura, trechos)}]
        msgs += hist[-conv["historico_mensagens"]:]
        msgs.append({"role": "user", "content": pergunta})

        resultado = RespostaAstra(texto="", fontes=trechos, leitura=leitura)
        esquemas = F.esquemas_ativos(self.cfg.dados)
        ja_cobrou = False
        for passo in range(conv["max_passos_ferramentas"] + 1):
            ultima = passo == conv["max_passos_ferramentas"]
            r = self.llm.conversar(msgs, None if ultima else esquemas, pensar, ao_escrever, ao_pensar, ao_corrigir)
            resultado.pensamento += r.pensamento
            if not r.chamadas:
                if (not ultima and not resultado.ferramentas_usadas and not ja_cobrou
                        and afirma_acao(r.texto) and pede_acao(pergunta)):
                    # disse que fez sem ter feito: apaga da tela e pede para fazer de verdade
                    ja_cobrou = True
                    if ao_corrigir:
                        ao_corrigir(resultado.pensamento, "")
                    msgs.append({"role": "assistant", "content": r.texto})
                    msgs.append({"role": "system", "content": COBRANCA})
                    continue
                resultado.texto = r.texto
                break
            msgs.append({"role": "assistant", "content": r.texto,
                         "tool_calls": [{"function": {"name": c["nome"], "arguments": c["argumentos"]}}
                                        for c in r.chamadas]})
            for c in r.chamadas:
                if ao_usar_ferramenta:
                    ao_usar_ferramenta(c["nome"], c["argumentos"])
                saida = F.executar(self, c["nome"], c["argumentos"])
                resultado.ferramentas_usadas.append(c["nome"])
                msgs.append({"role": "tool", "content": saida, "tool_name": c["nome"]})

        hist += [{"role": "user", "content": pergunta}, {"role": "assistant", "content": resultado.texto}]
        self._registrar(pergunta, resultado)
        self._talvez_refletir(hist)
        return resultado

    def _registrar(self, pergunta: str, r: RespostaAstra) -> None:
        arq = self.pasta_conversas / f"{datetime.now():%Y-%m-%d}.jsonl"
        with open(arq, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "hora": datetime.now().isoformat(timespec="seconds"), "pergunta": pergunta,
                "resposta": r.texto, "humor": r.leitura.humor if r.leitura else None,
                "ferramentas": r.ferramentas_usadas, "fontes": [t.url for t in r.fontes],
            }, ensure_ascii=False) + "\n")

    def _talvez_refletir(self, hist: list[dict]) -> None:
        self.persona.dados["interacoes"] += 1
        n = self.cfg["conversa"]["refletir_a_cada"]
        if n and self.persona.dados["interacoes"] % n == 0:
            try:
                self.persona.refletir(self.llm, hist[-2 * n:])
            except Exception as e:
                self.log(f"[dim](reflexão falhou: {e})[/dim]")
        self.persona.salvar()

    def nova_conversa(self) -> None:
        self.historico = []
