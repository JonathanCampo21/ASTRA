"""Leitura do humor e da intenção de quem pergunta, para adaptar tom e profundidade."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from astra.llm import LLM

HUMORES = ["alegre", "neutro", "curioso", "brincalhao", "triste", "ansioso", "irritado", "cansado"]

ESQUEMA = {
    "type": "object",
    "properties": {
        "humor": {"type": "string", "enum": HUMORES},
        "intensidade": {"type": "number"},
        "intencao": {"type": "string",
                     "enum": ["pergunta_factual", "tarefa", "conversa", "desabafo", "opiniao", "criativo"]},
        "complexidade": {"type": "string", "enum": ["simples", "media", "complexa"]},
        "precisa_informacao_atual": {"type": "boolean"},
    },
    "required": ["humor", "intensidade", "intencao", "complexidade", "precisa_informacao_atual"],
}

TOM = {
    "alegre": "A pessoa está animada: acompanhe a energia, seja leve e positiva.",
    "neutro": "Tom natural e objetivo.",
    "curioso": "A pessoa está curiosa: explique com gosto, dê exemplos e um detalhe interessante a mais.",
    "brincalhao": "A pessoa está brincando: pode ter humor e leveza, sem perder a utilidade.",
    "triste": "A pessoa parece triste: seja acolhedora e gentil, valide o sentimento antes de qualquer conselho. "
              "Se houver sinal de risco à vida, recomende com cuidado o CVV (ligue 188, 24h, gratuito).",
    "ansioso": "A pessoa parece ansiosa: seja calma, clara e organizada, em passos curtos.",
    "irritado": "A pessoa parece irritada: seja direta, sem rodeios nem piadas, reconheça o problema e resolva.",
    "cansado": "A pessoa parece cansada: seja breve e vá direto ao ponto.",
}

PROFUNDIDADE = {
    "simples": "Responda de forma curta.",
    "media": "Responda com o detalhe necessário, sem enrolar.",
    "complexa": "Pense passo a passo antes de responder: divida o problema, considere alternativas, "
                "verifique a conclusão. Depois apresente a resposta de forma organizada.",
}


@dataclass
class Leitura:
    humor: str = "neutro"
    intensidade: float = 0.3
    intencao: str = "conversa"
    complexidade: str = "media"
    precisa_informacao_atual: bool = False

    def instrucoes(self) -> str:
        return (f"[Leitura da mensagem: humor={self.humor} ({self.intensidade:.1f}), "
                f"intenção={self.intencao}, complexidade={self.complexidade}]\n"
                f"{TOM.get(self.humor, TOM['neutro'])} {PROFUNDIDADE.get(self.complexidade, '')}")


# heurística rápida (usada se o modelo falhar ou se a análise estiver desligada)
_PADROES = {
    "irritado": r"\b(droga|merda|porra|raiva|odeio|não funciona|nao funciona|de novo\?|pqp|aff+)\b|!!+",
    "triste": r"\b(triste|chorando|sozinh[oa]|deprimid[oa]|desanimad[oa]|perdi|saudade)\b|:\(",
    "ansioso": r"\b(ansios[oa]|preocupad[oa]|nervos[oa]|urgente|medo|socorro)\b",
    "alegre": r"\b(consegui|feliz|demais|incrível|incrivel|top|massa)\b|:\)|😄|😁",
    "brincalhao": r"\b(kkk+|haha+|rsrs+|hehe+)\b|😂|🤣",
    "cansado": r"\b(cansad[oa]|exaust[oa]|sono)\b",
    "curioso": r"\b(por que|porque|como funciona|curioso|curiosidade)\b",
}
_ATUAL = r"\b(hoje|agora|últim[oa]s?|ultim[oa]s?|recente|notícia|noticia|20\d\d|preço|preco|cotação|cotacao)\b"
_COMPLEXA = r"\b(compare|comparar|explique|analise|planej|passo a passo|calcule|prove|estratégia|estrategia|código|codigo)\b"


def heuristica(texto: str) -> Leitura:
    t = texto.lower()
    humor = next((h for h, p in _PADROES.items() if re.search(p, t)), "neutro")
    compl = "complexa" if (re.search(_COMPLEXA, t) or len(t) > 400) else ("simples" if len(t) < 40 else "media")
    intencao = "pergunta_factual" if "?" in t else "conversa"
    return Leitura(humor, 0.5 if humor != "neutro" else 0.2, intencao, compl, bool(re.search(_ATUAL, t)))


_PAPO = r"^\W*(oi+|ol[áa]|e a[íi]|opa|bom dia|boa tarde|boa noite|obrigad[oa]|valeu|vlw|blz|beleza|tchau|tudo bem|kk+|haha+)\b"
TAMANHO_RAPIDO = 160


def rapida(texto: str) -> Leitura | None:
    """Mensagem curta, sem sinal de emoção nem de assunto complexo: dá para responder sem gastar uma
    chamada do modelo só para classificar. Na dúvida devolve None, e o modelo faz a leitura completa."""
    r = heuristica(texto)
    if len(texto) > TAMANHO_RAPIDO or r.complexidade == "complexa" or r.humor in ("triste", "ansioso", "irritado", "cansado"):
        return None
    papo = re.search(_PAPO, texto.lower()) and len(texto) < 40
    r.intencao = "conversa" if papo else "pergunta_factual"
    return r


def analisar(llm: "LLM | None", texto: str, rapido: bool = False) -> Leitura:
    if llm is None:
        return heuristica(texto)
    if rapido and (r := rapida(texto)):
        return r
    try:
        r = llm.json(
            "Você classifica a mensagem de um usuário: humor/emoção de quem escreve, intensidade (0 a 1), "
            "intenção, complexidade da resposta necessária e se precisa de informação atual da internet. "
            "Responda só o JSON.", texto[:2000], ESQUEMA)
        return Leitura(
            humor=r.get("humor", "neutro") if r.get("humor") in HUMORES else "neutro",
            intensidade=float(r.get("intensidade", 0.3)),
            intencao=r.get("intencao", "conversa"),
            complexidade=r.get("complexidade", "media"),
            precisa_informacao_atual=bool(r.get("precisa_informacao_atual", False)),
        )
    except Exception:
        return heuristica(texto)
