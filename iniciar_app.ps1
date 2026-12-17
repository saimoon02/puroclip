Set-Location -Path $PSScriptRoot
Write-Host "Iniciando PuroClip en http://127.0.0.1:8000 ..." -ForegroundColor Green
python run.py --open
if ($LASTEXITCODE -ne 0) {
    Write-Host "Error al iniciar PuroClip (codigo $LASTEXITCODE)." -ForegroundColor Red
    Read-Host "Presiona Enter para salir"
}
