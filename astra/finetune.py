"""Fine-tuning QLoRA com Unsloth e instalação do resultado no Ollama.

Requisitos: GPU NVIDIA (>= 6 GB recomendado), Linux ou WSL2 no Windows,
`pip install -r requirements-finetune.txt` e PyTorch com CUDA.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Callable


def treinar(cfg, log: Callable[[str], None] = print) -> None:
    try:
        from unsloth import FastLanguageModel  # importar antes de trl/transformers
    except ImportError:
        log("[red]Unsloth não instalado.[/red] Rode: pip install -r requirements-finetune.txt "
            "(no Windows, dentro do WSL2). Veja a seção Fine-tuning do README.")
        return
    import torch
    from datasets import load_dataset
    from trl import SFTConfig, SFTTrainer

    if not torch.cuda.is_available():
        log("[red]Nenhuma GPU CUDA encontrada. O fine-tuning precisa de uma GPU NVIDIA.[/red]")
        return

    ft = cfg["finetune"]
    dados = cfg.pasta_dados / "finetune" / "dataset.jsonl"
    if not dados.exists():
        log("[red]Dataset não encontrado.[/red] Rode antes: python -m astra dataset")
        return
    saida = cfg.pasta_dados / "finetune" / "saida"
    base = cfg.perfil.modelo_finetune
    log(f"[cyan]Base: {base} (4-bit) • dataset: {dados}[/cyan]")

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=base, max_seq_length=2048, load_in_4bit=True)
    model = FastLanguageModel.get_peft_model(
        model, r=ft["lora_r"], lora_alpha=ft["lora_r"], lora_dropout=0, bias="none",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        use_gradient_checkpointing="unsloth", random_state=42)

    ds = load_dataset("json", data_files=str(dados), split="train")
    ds = ds.map(lambda ex: {"text": tokenizer.apply_chat_template(ex["messages"], tokenize=False)},
                remove_columns=ds.column_names)

    trainer = SFTTrainer(
        model=model, processing_class=tokenizer, train_dataset=ds,
        args=SFTConfig(
            output_dir=str(saida / "checkpoints"), dataset_text_field="text", max_length=2048,
            per_device_train_batch_size=2, gradient_accumulation_steps=4, warmup_steps=5,
            num_train_epochs=ft["epocas"], learning_rate=ft["taxa_aprendizado"],
            logging_steps=5, optim="adamw_8bit", weight_decay=0.01, lr_scheduler_type="linear",
            seed=42, report_to="none"))
    trainer.train()

    model.save_pretrained(str(saida / "lora"))
    tokenizer.save_pretrained(str(saida / "lora"))
    log("[green]LoRA salvo.[/green] Exportando GGUF (q4_k_m)...")
    pasta_gguf = saida / "gguf"
    model.save_pretrained_gguf(str(pasta_gguf), tokenizer, quantization_method="q4_k_m")
    instalar_no_ollama(cfg, pasta_gguf, log)


def instalar_no_ollama(cfg, pasta_gguf: Path, log: Callable[[str], None] = print) -> None:
    ggufs = sorted(pasta_gguf.rglob("*.gguf"), key=lambda p: p.stat().st_size)
    if not ggufs:
        log("[red]Nenhum .gguf encontrado.[/red]")
        return
    gguf = ggufs[0]
    modelfile = pasta_gguf / "Modelfile"
    if not modelfile.exists():
        sistema = json.dumps(cfg["personalidade"].strip(), ensure_ascii=False)
        modelfile.write_text(f"FROM {gguf.resolve()}\nPARAMETER temperature {cfg['temperatura']}\n"
                             f"SYSTEM {sistema}\n", encoding="utf-8")
    nome = cfg["finetune"]["nome_modelo_ollama"]
    if not shutil.which("ollama"):
        log(f"Ollama não está no PATH. Rode manualmente: ollama create {nome} -f {modelfile}")
        return
    subprocess.run(["ollama", "create", nome, "-f", str(modelfile)], check=True)
    log(f"[green]Modelo '{nome}' instalado no Ollama![/green] Para usar, ponha no config.yaml: "
        f"modelo_chat: \"{nome}\"")
