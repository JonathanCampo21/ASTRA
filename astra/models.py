"""Perfis de modelo por quantidade de VRAM e detecção de GPU."""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class Perfil:
    nome: str
    vram_min_gb: float
    modelo_chat: str          # tag do Ollama
    modelo_finetune: str      # modelo base no Hugging Face (Unsloth, 4-bit)
    descricao: str


# Ordem crescente de VRAM. Tags conferidas em https://ollama.com/library
PERFIS: dict[str, Perfil] = {
    "cpu": Perfil("cpu", 0, "qwen3:1.7b", "unsloth/Qwen3-1.7B",
                  "Sem GPU: modelo pequeno, roda na CPU (precisa ~4 GB de RAM livre)."),
    "4gb": Perfil("4gb", 4, "qwen3:4b-instruct-2507-q4_K_M", "unsloth/Qwen3-4B",
                  "GPUs de entrada (GTX 1650, RTX 3050 4GB)."),
    "6gb": Perfil("6gb", 6, "qwen3:4b-instruct-2507-q4_K_M", "unsloth/Qwen3-4B",
                  "RTX 2060, RTX 3050 6GB. Folga para contexto maior."),
    "8gb": Perfil("8gb", 8, "qwen3:8b", "unsloth/Qwen3-8B",
                  "RTX 3060 Ti, 3070, 4060. Bom equilíbrio."),
    "12gb": Perfil("12gb", 12, "qwen3:14b", "unsloth/Qwen3-14B",
                   "RTX 3060 12GB, 4070. Respostas bem melhores."),
    "16gb": Perfil("16gb", 16, "qwen3:14b", "unsloth/Qwen3-14B",
                   "RTX 4060 Ti 16GB, 4080. 14B com contexto longo."),
    "24gb": Perfil("24gb", 24, "qwen3:30b", "unsloth/Qwen3-14B",
                   "RTX 3090/4090. Modelo MoE de 30B (fine-tuning usa o 14B)."),
}

# 4b: a versão "instruct-2507" responde direto; o "qwen3:4b" atual pensa sempre (mais lento).
# Alternativas que também funcionam: llama3.1:8b, mistral:7b, gemma3:4b/12b/27b


def detectar_vram_gb() -> float | None:
    """Retorna a VRAM total da maior GPU NVIDIA, em GB, ou None se não houver."""
    if not shutil.which("nvidia-smi"):
        return None
    try:
        saida = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, check=True,
        ).stdout
        valores = [float(l.strip()) for l in saida.splitlines() if l.strip()]
        return max(valores) / 1024 if valores else None
    except (subprocess.SubprocessError, ValueError, OSError):
        return None


def perfil_por_vram(vram_gb: float | None) -> Perfil:
    if not vram_gb or vram_gb < 3.5:
        return PERFIS["cpu"]
    escolhido = PERFIS["cpu"]
    for p in PERFIS.values():
        # pequena margem: uma placa de "8 GB" reporta ~7.9 GB
        if vram_gb + 0.5 >= p.vram_min_gb:
            escolhido = p
    return escolhido


def resolver_perfil(nome: str) -> Perfil:
    nome = (nome or "auto").lower().strip()
    if nome == "auto":
        return perfil_por_vram(detectar_vram_gb())
    if nome not in PERFIS:
        raise ValueError(f"Perfil '{nome}' desconhecido. Use: auto, {', '.join(PERFIS)}")
    return PERFIS[nome]
