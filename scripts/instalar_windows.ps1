# Instalação da ASTRA no Windows 10/11 (PowerShell)
# Execute:  powershell -ExecutionPolicy Bypass -File scripts\instalar_windows.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

Write-Host "==> Verificando Python 3.10+" -ForegroundColor Cyan
$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command python -ErrorAction SilentlyContinue }
if (-not $py) {
    Write-Host "Python não encontrado. Instalando via winget..." -ForegroundColor Yellow
    winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
    Write-Host "Feche e abra o PowerShell de novo e rode este script outra vez." -ForegroundColor Yellow
    exit 1
}
$pyexe = $py.Source

Write-Host "==> Verificando Ollama" -ForegroundColor Cyan
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "Instalando Ollama via winget..." -ForegroundColor Yellow
    winget install -e --id Ollama.Ollama --accept-source-agreements --accept-package-agreements
    Write-Host "Ollama instalado. Abra o app Ollama (menu Iniciar) e rode este script de novo." -ForegroundColor Yellow
    exit 1
}

Write-Host "==> Criando ambiente virtual .venv" -ForegroundColor Cyan
& $pyexe -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt

& .\.venv\Scripts\python.exe -m astra doctor
$r = Read-Host "Baixar agora os modelos do perfil escolhido? [S/n]"
if ($r -notmatch "^[Nn]") { & .\.venv\Scripts\python.exe -m astra instalar }

Write-Host ""
Write-Host "Pronto! Para usar:" -ForegroundColor Green
Write-Host "  Dois cliques em 'Abrir ASTRA.bat'   (interface visual no navegador)"
Write-Host "  .\astra.bat aprender     (estuda os temas do config.yaml)"
Write-Host "  .\astra.bat chat         (conversa)"
