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
# Prefere versões testadas (3.12/3.13). O "py" sozinho pegaria a mais nova instalada (ex.: 3.14).
$pyexe = $py.Source
$pyver = @()
if ($py.Name -eq "py.exe") {
    $ErrorActionPreference = "Continue"  # "py -3.12" reclama no stderr quando a versão não existe
    foreach ($v in "3.12", "3.13", "3.11", "3.10") {
        & py "-$v" -c "import sys" 2>$null
        if ($LASTEXITCODE -eq 0) { $pyver = @("-$v"); break }
    }
    if (-not $pyver) {
        Write-Host "Aviso: não achei o Python 3.12. Vou usar o mais novo instalado, mas algumas peças podem falhar." -ForegroundColor Yellow
        Write-Host "Recomendado: winget install -e --id Python.Python.3.12" -ForegroundColor Yellow
    }
    $ErrorActionPreference = "Stop"
}
Write-Host ("Usando: " + (& $pyexe @pyver --version))

Write-Host "==> Verificando Ollama" -ForegroundColor Cyan
# O Ollama pode já estar instalado e rodando mesmo sem aparecer no PATH deste PowerShell
# (ex.: janela aberta antes da instalação). Por isso olha também a pasta padrão e a API.
$ollamaOk = [bool](Get-Command ollama -ErrorAction SilentlyContinue)
if (-not $ollamaOk) { $ollamaOk = Test-Path (Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe") }
if (-not $ollamaOk) {
    try { Invoke-RestMethod "http://localhost:11434/api/version" -TimeoutSec 3 | Out-Null; $ollamaOk = $true } catch {}
}
if (-not $ollamaOk) {
    Write-Host "Instalando Ollama via winget..." -ForegroundColor Yellow
    winget install -e --id Ollama.Ollama --accept-source-agreements --accept-package-agreements
    Write-Host "Ollama instalado. Abra o app Ollama (menu Iniciar), feche este PowerShell, abra outro e rode este script de novo." -ForegroundColor Yellow
    exit 1
}

Write-Host "Ollama OK"
Write-Host "==> Criando ambiente virtual .venv" -ForegroundColor Cyan
& $pyexe @pyver -m venv .venv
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
