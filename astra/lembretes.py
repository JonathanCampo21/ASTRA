"""Lembretes: "me lembra às 18h de ligar pro cliente".

Ficam em data/lembretes.json. O servidor confere a cada poucos segundos e, na hora, avisa todos os
aparelhos conectados (notificação na tela e, se a voz estiver ligada, ela fala).
"""
from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path

DIAS_SEMANA = {"segunda": 0, "terça": 1, "terca": 1, "quarta": 2, "quinta": 3, "sexta": 4, "sábado": 5,
               "sabado": 5, "domingo": 6}


def _hora(texto: str) -> tuple[int, int] | None:
    """'18h', '18h30', '18:30', 'às 9', '9 da manhã', '8 da noite', 'meio-dia'."""
    t = texto.lower()
    if "meio-dia" in t or "meio dia" in t:
        return 12, 0
    if "meia-noite" in t or "meia noite" in t:
        return 0, 0
    m = (re.search(r"(\d{1,2})\s*[:h]\s*(\d{2})", t) or re.search(r"(\d{1,2})\s*h\b", t)
         or re.search(r"\bàs?\s+(\d{1,2})\b", t) or re.search(r"\b(\d{1,2})\s+(?:da|de)\s+(?:manhã|manha|tarde|noite)", t))
    if not m:
        return None
    h = int(m.group(1))
    mi = int(m.group(2)) if m.lastindex and m.lastindex >= 2 and m.group(2) else 0
    if ("tarde" in t or "noite" in t) and h < 12:
        h += 12
    if h > 23 or mi > 59:
        return None
    return h, mi


def interpretar_quando(texto: str, agora: datetime | None = None) -> datetime:
    """Transforma o 'quando' em data e hora. Entende:
    ISO (2026-12-09T18:00), 'em 20 minutos', 'daqui a 2 horas', 'em 1h30', '18h', 'amanhã às 9h',
    'hoje às 18:30', '25/12 às 10h', 'sexta às 14h'. Sem data, a hora é hoje (ou amanhã, se já passou)."""
    agora = (agora or datetime.now()).replace(second=0, microsecond=0)
    t = texto.strip().lower()
    if not t:
        raise ValueError("vazio")
    # ISO
    try:
        return datetime.fromisoformat(t.replace("z", "")).replace(tzinfo=None)
    except ValueError:
        pass
    # relativo: "em 20 minutos", "daqui a 2 horas e 15 minutos", "em 1h30", "em 30 min"
    relativo = re.search(r"\d+\s*(?:hora|h(?![a-zá-ú])|min|seg|s\b)|meia hora|uma hora", t)
    if re.match(r"^(em|daqui|dentro de)\b", t) and relativo:
        horas = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:hora|h(?![a-zá-ú]))", t)
        minutos = re.search(r"(\d+)\s*(?:min|minuto)", t) or re.search(r"\d+\s*h\s*(\d{1,2})\b", t)
        segundos = re.search(r"(\d+)\s*(?:s\b|seg)", t)
        if "meia hora" in t:
            delta = timedelta(minutes=30)
        else:
            delta = timedelta(hours=float(horas.group(1).replace(",", ".")) if horas else 0,
                              minutes=int(minutos.group(1)) if minutos else 0,
                              seconds=int(segundos.group(1)) if segundos else 0)
            if "uma hora" in t and not horas:
                delta += timedelta(hours=1)
        if delta.total_seconds() <= 0:
            raise ValueError(f"não entendi o tempo em '{texto}'")
        return agora + delta
    hora = _hora(t)
    dia: datetime | None = None
    m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", t)
    if m:
        ano = int(m.group(3)) if m.group(3) else agora.year
        ano += 2000 if ano < 100 else 0
        dia = agora.replace(year=ano, month=int(m.group(2)), day=int(m.group(1)))
        if not m.group(3) and dia.date() < agora.date():
            dia = dia.replace(year=ano + 1)
    elif "depois de amanhã" in t or "depois de amanha" in t:
        dia = agora + timedelta(days=2)
    elif "amanhã" in t or "amanha" in t:
        dia = agora + timedelta(days=1)
    elif "hoje" in t:
        dia = agora
    else:
        for nome, n in DIAS_SEMANA.items():
            if re.search(rf"\b{nome}", t):
                faltam = (n - agora.weekday()) % 7 or 7
                dia = agora + timedelta(days=faltam)
                break
    if dia is None and hora is None:
        raise ValueError(f"não entendi quando é '{texto}'")
    h, mi = hora if hora else (9, 0)  # só a data: 9h da manhã
    quando = (dia or agora).replace(hour=h, minute=mi)
    if dia is None and quando <= agora:  # só a hora e ela já passou hoje: amanhã
        quando += timedelta(days=1)
    return quando


def descrever(quando: datetime, agora: datetime | None = None) -> str:
    agora = agora or datetime.now()
    if quando.date() == agora.date():
        dia = "hoje"
    elif quando.date() == (agora + timedelta(days=1)).date():
        dia = "amanhã"
    else:
        dia = quando.strftime("%d/%m/%Y")
    return f"{dia} às {quando:%H:%M}"


class Lembretes:
    def __init__(self, arquivo: Path):
        self.arquivo = arquivo
        self._trava = threading.Lock()
        self.itens: list[dict] = []
        if arquivo.exists():
            try:
                self.itens = json.loads(arquivo.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                self.itens = []

    def _salvar(self) -> None:
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        self.arquivo.write_text(json.dumps(self.itens, ensure_ascii=False, indent=1), encoding="utf-8")

    def criar(self, texto: str, quando: datetime) -> dict:
        item = {"id": uuid.uuid4().hex[:8], "texto": texto.strip(), "quando": quando.isoformat(timespec="minutes"),
                "criado": datetime.now().isoformat(timespec="seconds"), "avisado": False}
        with self._trava:
            self.itens.append(item)
            self._salvar()
        return item

    def pendentes(self) -> list[dict]:
        with self._trava:
            return sorted((i for i in self.itens if not i["avisado"]), key=lambda i: i["quando"])

    def cancelar(self, qual: str) -> dict | None:
        """Cancela pelo id ou por um pedaço do texto."""
        qual = qual.strip().lower()
        with self._trava:
            for i in self.itens:
                if not i["avisado"] and (i["id"] == qual or (qual and qual in i["texto"].lower())):
                    self.itens.remove(i)
                    self._salvar()
                    return i
        return None

    def vencidos(self, agora: datetime | None = None) -> list[dict]:
        agora = agora or datetime.now()
        with self._trava:
            return [i for i in self.itens if not i["avisado"] and datetime.fromisoformat(i["quando"]) <= agora]

    def marcar_avisado(self, ids: list[str]) -> None:
        with self._trava:
            for i in self.itens:
                if i["id"] in ids:
                    i["avisado"] = True
            # guarda só os últimos 200 já avisados
            avisados = [i for i in self.itens if i["avisado"]]
            if len(avisados) > 200:
                velhos = {i["id"] for i in sorted(avisados, key=lambda i: i["quando"])[:-200]}
                self.itens = [i for i in self.itens if i["id"] not in velhos]
            self._salvar()
