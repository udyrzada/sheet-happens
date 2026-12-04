param(
    [Parameter(Mandatory=$true)][string]$Credenciais,
    [string]$PastaPrograma = $PSScriptRoot,
    [Parameter(Mandatory=$true)][string]$SpreadsheetId,
    [Nullable[int]]$SheetId = $null
)
$ErrorActionPreference = 'Stop'
$sourceKey = (Resolve-Path -LiteralPath $Credenciais).Path
$program = [IO.Path]::GetFullPath($PastaPrograma)
if (-not (Test-Path -LiteralPath (Join-Path $program 'AtualizarAlugueis.exe'))) {
    throw 'Escolha a pasta completa que contém AtualizarAlugueis.exe.'
}
$account = Get-Content -LiteralPath $sourceKey -Raw -Encoding UTF8 | ConvertFrom-Json
if ($account.type -ne 'service_account' -or -not $account.client_email) { throw 'Este JSON não é uma conta de serviço.' }
$localConfig = Join-Path $env:LOCALAPPDATA 'sheet-happens'
New-Item -ItemType Directory -Path $localConfig -Force | Out-Null
$configPath = Join-Path $localConfig 'config.json'
if (Test-Path -LiteralPath $configPath) {
    throw 'Já existe uma configuração. Confira o arquivo existente para não substituir credenciais por engano.'
}
$keyPath = Join-Path $localConfig 'conta-servico.json'
if ([IO.Path]::GetFullPath($sourceKey) -ne [IO.Path]::GetFullPath($keyPath)) {
    Copy-Item -LiteralPath $sourceKey -Destination $keyPath
}
$example = Get-Content -LiteralPath (Join-Path $program 'config.exemplo.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$example.spreadsheet_id = $SpreadsheetId
$example.sheet_id = $SheetId
$example.service_account_file = 'conta-servico.json'
$example | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $configPath -Encoding UTF8
# Restringe os arquivos privados ao usuário atual e à conta SYSTEM.
$identity = [Security.Principal.WindowsIdentity]::GetCurrent().Name
& icacls.exe $localConfig /inheritance:r /grant:r "${identity}:(OI)(CI)F" 'SYSTEM:(OI)(CI)F' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Não consegui restringir as permissões da pasta de configuração.' }
& (Join-Path $program 'criar-atalho.ps1') -PastaPrograma $program
Write-Host ('Compartilhe a planilha como Editor com: ' + $account.client_email)
Write-Host 'Configuração pronta. Configure a chave do Gemini e confira a impressora padrão antes do primeiro uso.'
