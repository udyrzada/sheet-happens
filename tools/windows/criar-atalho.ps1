param([string]$PastaPrograma = $PSScriptRoot)
$ErrorActionPreference = 'Stop'
$exe = Join-Path ([IO.Path]::GetFullPath($PastaPrograma)) 'AtualizarAlugueis.exe'
if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'Não encontrei AtualizarAlugueis.exe nessa pasta.' }
$desktop = [Environment]::GetFolderPath('Desktop')
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut((Join-Path $desktop 'Atualizar Aluguéis.lnk'))
$shortcut.TargetPath = $exe
$shortcut.WorkingDirectory = Split-Path -Parent $exe
$shortcut.IconLocation = "$exe,0"
$shortcut.Description = 'Conferir, atualizar e imprimir a planilha de aluguéis'
$shortcut.Save()
Write-Host 'Atalho Atualizar Aluguéis criado na área de trabalho.'
