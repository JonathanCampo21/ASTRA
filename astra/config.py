"""Carrega o config.yaml e resolve caminhos e modelo."""
from __future__ import annotations

import copy
from pathlib import Path
import re
from typing import Any

import yaml

from astra.models import Perfil, resolver_perfil
from astra.textos import decodificar

RAIZ = Path(__file__).resolve().parent.parent

PADROES: dict[str, Any] = {
    "perfil": "auto",
    "modelo_chat": "",
    "modelo_embeddings": "bge-m3",
    "ollama_host": "http://localhost:11434",
    "temperatura": 0.4,
    "contexto_tokens": 8192,
    "pensar": False,
    "nome": "ASTRA",
    "idioma": "português do Brasil",
    "personalidade": "Você é ASTRA, uma IA pessoal local.",
    "temas": [],
    "conversa": {
        "analisar_humor": True,
        "raciocinio_automatico": True,
        "mostrar_raciocinio": False,
        "refletir_a_cada": 8,
        "max_passos_ferramentas": 6,
        "historico_mensagens": 20,
        "resposta_rapida": True,      # mensagem simples não passa pela leitura de humor do modelo
        "manter_modelo": "30m",       # quanto tempo o modelo fica carregado depois da última pergunta
    },
    "local": {"cidade": ""},  # cidade padrão para a ferramenta de clima
    "obsidian": {"vault": "", "pasta": "ASTRA", "nota_diaria": "Diário/{data}.md"},
    "pc": {"controle": True},  # abrir programas e sites, música, volume, bloquear a tela (Windows)
    # voz natural (vozes neurais da Microsoft, precisa de internet); "navegador" = voz do próprio aparelho
    "voz": {"motor": "natural", "nome": "pt-BR-ThalitaMultilingualNeural", "velocidade": "+0%", "tom": "+0Hz"},
    "ferramentas": {"pasta_trabalho": "workspace", "permitir_codigo": False, "desligadas": []},
    "coleta": {
        "resultados_por_tema": 8,
        "incluir_noticias": True,
        "regiao": "br-pt",
        "respeitar_robots_txt": True,
        "pausa_entre_requisicoes": 1.5,
        "timeout": 20,
        "tamanho_minimo_texto": 400,
        "dominios_bloqueados": [],
        "urls_fixas": [],
    },
    "auto": {"intervalo_horas": 6},
    "memoria": {
        "pasta": "data/memoria",
        "tamanho_trecho": 1200,
        "sobreposicao": 200,
        "trechos_por_pergunta": 5,
        "distancia_maxima": 0.65,
    },
    "acervo": {
        "pasta": "acervo",
        "sincronizar_ao_iniciar": True,
        "trechos_por_pergunta": 4,
        "distancia_maxima": 0.6,
        "tamanho_max_mb": 30,
        "ler_imagens": True,
        "modelo_visao": "qwen2.5vl:7b",
    },
    # NAS: guarda qualquer arquivo na pasta do acervo (o limite do acervo vale só para o que ela lê)
    "nas": {"tamanho_max_gb": 10, "dias_lixeira": 30},
    # Claude (internet): só quando o usuário pede. via: auto | programa (Claude Code) | api | desligado
    "claude": {"via": "auto", "modelo": "", "esforco": "medium", "programa": ""},
    "servidor": {"host": "127.0.0.1", "porta": 8800, "senha": "", "abrir_navegador": True},
    "finetune": {
        "pares_por_trecho": 2,
        "max_trechos": 400,
        "epocas": 1,
        "taxa_aprendizado": 2e-4,
        "lora_r": 16,
        "nome_modelo_ollama": "astra-ft",
    },
}


def _mesclar(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _mesclar(out[k], v)
        else:
            out[k] = v
    return out


_CAMINHO_ENTRE_ASPAS = re.compile(r'^(\s*[\w.-]+:\s*)"((?:[A-Za-z]:)?\\[^"]*|[A-Za-z]:\\[^"]*)"(\s*(?:#.*)?)$')


def _caminhos_windows(texto: str) -> str:
    """O "Copiar como caminho" do Windows põe aspas duplas, e dentro delas a barra invertida vira
    código de escape no YAML (quebra o arquivo). Troca por aspas simples, onde ela vale como está."""
    linhas = []
    for linha in texto.splitlines():
        m = _CAMINHO_ENTRE_ASPAS.match(linha)
        if m and "\\\\" not in m.group(2):  # já escapado ("C:\\\\Users") está certo: não mexe
            linha = f"{m.group(1)}'{m.group(2).replace(chr(39), chr(39) * 2)}'{m.group(3)}"
        linhas.append(linha)
    return "\n".join(linhas)


class Config:
    def __init__(self, dados: dict, caminho: Path | None = None):
        self.dados = _mesclar(PADROES, dados)
        self.caminho = caminho
        self._perfil: Perfil | None = None

    @classmethod
    def carregar(cls, caminho: str | Path | None = None) -> "Config":
        p = Path(caminho) if caminho else RAIZ / "config.yaml"
        dados = {}
        if p.exists():
            dados = yaml.safe_load(_caminhos_windows(decodificar(p.read_bytes()))) or {}
        return cls(dados, p)

    def get(self, chave: str, padrao: Any = None) -> Any:
        return self.dados.get(chave, padrao)

    def __getitem__(self, chave: str) -> Any:
        return self.dados[chave]

    @property
    def perfil(self) -> Perfil:
        if self._perfil is None:
            self._perfil = resolver_perfil(self.dados["perfil"])
        return self._perfil

    @property
    def modelo_chat(self) -> str:
        return self.dados["modelo_chat"] or self.perfil.modelo_chat

    @property
    def pasta_dados(self) -> Path:
        base = self.caminho.parent if self.caminho else RAIZ
        p = base / "data"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def _base(self) -> Path:
        return self.caminho.parent if self.caminho else RAIZ

    @property
    def pasta_trabalho(self) -> Path:
        p = Path(self.dados["ferramentas"]["pasta_trabalho"])
        p = p if p.is_absolute() else self._base() / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def pasta_memoria(self) -> Path:
        base = self.caminho.parent if self.caminho else RAIZ
        p = Path(self.dados["memoria"]["pasta"])
        p = p if p.is_absolute() else base / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def pasta_acervo(self) -> Path:
        p = Path(self.dados["acervo"]["pasta"]).expanduser()
        p = p if p.is_absolute() else self._base() / p
        p.mkdir(parents=True, exist_ok=True)
        return p
