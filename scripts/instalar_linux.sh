#!/usr/bin/env bash
# Instalação da ASTRA no Linux (Ubuntu/Debian/Fedora/Arch...) ou WSL2.
set -e
cd "$(dirname "$0")/.."

echo "==> Verificando Python 3.10+"
command -v python3 >/dev/null || { echo "Instale o Python 3.10+ (ex.: sudo apt install python3 python3-venv)"; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' || { echo "Python 3.10+ necessário"; exit 1; }

echo "==> Verificando Ollama"
if ! command -v ollama >/dev/null; then
  echo "Instalando Ollama (script oficial de https://ollama.com)..."
  curl -fsSL https://ollama.com/install.sh | sh
fi

echo "==> Criando ambiente virtual .venv"
python3 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

echo "==> Iniciando Ollama (se não estiver rodando)"
if ! curl -s http://localhost:11434/api/version >/dev/null; then
  (ollama serve >/dev/null 2>&1 &) ; sleep 3
fi

python -m astra doctor
echo
read -r -p "Baixar agora os modelos do perfil escolhido? [S/n] " r
if [[ ! "$r" =~ ^[Nn] ]]; then python -m astra instalar; fi

echo
echo "Pronto! Para usar:"
echo "  source .venv/bin/activate"
echo "  python -m astra servidor     # interface visual no navegador"
echo "  python -m astra aprender     # estuda os temas do config.yaml"
echo "  python -m astra chat         # conversa"
