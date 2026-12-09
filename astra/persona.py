"""Personalidade persistente da ASTRA e o que ela sabe sobre o usuário.

Fica salvo em data/persona.json. A ASTRA:
  * tem uma personalidade base (do config.yaml) que você pode editar;
  * pode "absorver" uma personalidade de um texto (descrição de personagem, conversas...);
  * aprende fatos e preferências do usuário durante as conversas (ferramenta `lembrar`
    e reflexão automática a cada N mensagens).
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from astra.llm import LLM

ESQUEMA_PERSONA = {
    "type": "object",
    "properties": {
        "tracos": {"type": "array", "items": {"type": "string"}},
        "estilo_fala": {"type": "string"},
        "expressoes_tipicas": {"type": "array", "items": {"type": "string"}},
        "valores": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["tracos", "estilo_fala"],
}

ESQUEMA_REFLEXAO = {
    "type": "object",
    "properties": {
        "fatos_novos": {"type": "array", "items": {"type": "string"}},
        "preferencias_estilo": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["fatos_novos", "preferencias_estilo"],
}


class Persona:
    def __init__(self, caminho: Path, nome: str, personalidade_base: str, idioma: str):
        self.caminho = caminho
        self.dados = {
            "nome": nome,
            "personalidade_base": personalidade_base.strip(),
            "idioma": idioma,
            "tracos_absorvidos": [],
            "estilo_fala": "",
            "expressoes_tipicas": [],
            "valores": [],
            "usuario": {"fatos": [], "preferencias": []},
            "interacoes": 0,
        }
        if caminho.exists():
            salvo = json.loads(caminho.read_text(encoding="utf-8"))
            self.dados.update({k: v for k, v in salvo.items() if k not in ("nome", "personalidade_base", "idioma")})

    def salvar(self) -> None:
        self.caminho.write_text(json.dumps(self.dados, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------- usuário ----------
    def lembrar(self, fato: str) -> str:
        fato = fato.strip()
        fatos = self.dados["usuario"]["fatos"]
        # os fatos são salvos com " (anotado em ...)" no fim: compara sem essa parte
        ja_sabe = {f.split(" (anotado em ")[0].strip().lower() for f in fatos}
        if fato and fato.lower() not in ja_sabe:
            fatos.append(f"{fato} (anotado em {datetime.now():%d/%m/%Y})")
            self.dados["usuario"]["fatos"] = fatos[-60:]
            self.salvar()
        return "Anotado."

    def esquecer(self, trecho: str) -> int:
        antes = len(self.dados["usuario"]["fatos"])
        self.dados["usuario"]["fatos"] = [f for f in self.dados["usuario"]["fatos"]
                                          if trecho.lower() not in f.lower()]
        self.salvar()
        return antes - len(self.dados["usuario"]["fatos"])

    # ---------- absorver personalidade ----------
    def absorver(self, llm: "LLM", texto: str) -> dict:
        """Extrai traços de personalidade de um texto e incorpora à ASTRA."""
        r = llm.json(
            "Analise o texto e descreva a PERSONALIDADE de quem fala/é descrito: traços, "
            "estilo de fala, expressões típicas e valores. Responda em português, em JSON.",
            texto[:12000], ESQUEMA_PERSONA)
        self.dados["tracos_absorvidos"] = list(dict.fromkeys(
            self.dados["tracos_absorvidos"] + r.get("tracos", [])))[-25:]
        if r.get("estilo_fala"):
            self.dados["estilo_fala"] = r["estilo_fala"]
        self.dados["expressoes_tipicas"] = list(dict.fromkeys(
            self.dados["expressoes_tipicas"] + r.get("expressoes_tipicas", [])))[-20:]
        self.dados["valores"] = list(dict.fromkeys(self.dados["valores"] + r.get("valores", [])))[-15:]
        self.salvar()
        return r

    def resetar_personalidade(self) -> None:
        for k in ("tracos_absorvidos", "expressoes_tipicas", "valores"):
            self.dados[k] = []
        self.dados["estilo_fala"] = ""
        self.salvar()

    # ---------- reflexão sobre a conversa ----------
    def refletir(self, llm: "LLM", conversa: list[dict]) -> dict:
        """Lê as últimas mensagens e guarda fatos/preferências duradouras do usuário."""
        texto = "\n".join(f"{m['role']}: {m['content']}" for m in conversa
                          if m["role"] in ("user", "assistant") and m.get("content"))[-8000:]
        if not texto:
            return {}
        r = llm.json(
            "Leia a conversa e extraia SOMENTE informações duradouras sobre o USUÁRIO "
            "(nome, profissão, projetos, gostos, objetivos) e preferências de como ele gosta "
            "de ser respondido. Ignore coisas passageiras. Listas vazias se não houver nada. "
            f"Já sabemos: {self.dados['usuario']}",
            texto, ESQUEMA_REFLEXAO)
        for f in r.get("fatos_novos", []):
            self.lembrar(f)
        prefs = self.dados["usuario"]["preferencias"]
        for p in r.get("preferencias_estilo", []):
            if p not in prefs:
                prefs.append(p)
        self.dados["usuario"]["preferencias"] = prefs[-20:]
        self.salvar()
        return r

    # ---------- prompt ----------
    def prompt_sistema(self) -> str:
        d = self.dados
        linhas = [d["personalidade_base"], f"Responda sempre em {d['idioma']}, salvo pedido contrário."]
        if d["tracos_absorvidos"]:
            linhas.append("Traços da sua personalidade: " + "; ".join(d["tracos_absorvidos"]) + ".")
        if d["estilo_fala"]:
            linhas.append("Seu jeito de falar: " + d["estilo_fala"])
        if d["expressoes_tipicas"]:
            linhas.append("Expressões que você usa de vez em quando (sem exagero): "
                          + ", ".join(d["expressoes_tipicas"]) + ".")
        if d["valores"]:
            linhas.append("Seus valores: " + "; ".join(d["valores"]) + ".")
        u = d["usuario"]
        if u["fatos"]:
            linhas.append("O que você sabe sobre o usuário:\n- " + "\n- ".join(u["fatos"][-30:]))
        if u["preferencias"]:
            linhas.append("Como o usuário prefere as respostas:\n- " + "\n- ".join(u["preferencias"]))
        return "\n\n".join(linhas)
