# Configuração e planilha

[Voltar ao README](../README.md) · [Desenvolvimento e distribuição](desenvolvimento.md)

Os comandos deste guia devem ser executados na raiz do repositório, após a instalação
do ambiente descrita no README. Para um pacote Windows já compilado, use o
instalador descrito no [guia de distribuição](desenvolvimento.md#instalar-o-pacote).

São necessários acesso à internet, uma planilha com o layout descrito neste guia,
uma conta de serviço do Google e uma chave da API Gemini.

## 1. Acesso ao Google Sheets

1. Crie um projeto e uma conta de serviço no [Google Cloud Console](https://console.cloud.google.com/).
2. Ative **Google Sheets API** e **Google Drive API**.
3. Baixe o JSON da conta de serviço e guarde-o fora do repositório.
4. Compartilhe a planilha como **Editor** com o `client_email` dessa conta.

## 2. Configuração privada

Os arquivos da instalação ficam em `%LOCALAPPDATA%\sheet-happens`. Prepare a pasta
e copie o exemplo sem sobrescrever uma configuração existente:

```powershell
$configDir = Join-Path $env:LOCALAPPDATA 'sheet-happens'
$configFile = Join-Path $configDir 'config.json'
New-Item -ItemType Directory -Path $configDir -Force | Out-Null
if (-not (Test-Path -LiteralPath $configFile)) {
    Copy-Item -LiteralPath .\config\config.exemplo.json -Destination $configFile
}
```

Guarde nessa pasta o JSON da conta de serviço como `conta-servico.json` e a chave
do [Google AI Studio](https://aistudio.google.com/) em `gemini-chave.txt`, contendo
somente a chave. Edite o `config.json` privado:

| Campo | Configuração |
| --- | --- |
| `spreadsheet_id` | ID entre `/d/` e `/edit` no endereço da planilha |
| `sheet_id` | Número depois de `gid=`; `null` seleciona a primeira aba |
| `service_account_file` | Caminho do JSON da conta de serviço |
| `gemini_api_key_file` | Caminho do arquivo com a chave Gemini |
| `gemini_model` | Identificador de um modelo disponível na sua conta |
| `gemini_enabled` | Defina como `true` após preparar a chave |
| `gemini_test_mode` | `false` para o modo protegido ou `true` para o modo livre |
| `sumatra_path` | Opcional: caminho de um SumatraPDF portátil já instalado |

Caminhos relativos são resolvidos a partir da pasta do `config.json`. Para usar
outro arquivo de configuração, passe `--config CAMINHO` ou defina a variável
`SHEET_HAPPENS_CONFIG`.

O uso do Gemini está sujeito aos [preços](https://ai.google.dev/gemini-api/docs/pricing)
e [limites](https://ai.google.dev/gemini-api/docs/rate-limits) do modelo escolhido.
O programa não troca automaticamente de modelo nem habilita faturamento.

## 3. Modos de interpretação

| Modo | Comportamento |
| --- | --- |
| Protegido — `gemini_test_mode: false` | Mascara valores antes do envio e usa um vocabulário de comandos limitado. Use aspas em nomes e textos livres. |
| Livre — `gemini_test_mode: true` | Envia o pedido original ao Gemini, inclusive nomes digitados, com um prompt curto e sem exigir aspas. |

Nos dois modos, a lista de nomes já existentes na planilha não é enviada ao modelo.
As ações são validadas localmente e dependem da confirmação na interface. Reinicie
o programa após mudar a configuração.

## 4. Iniciar o aplicativo

```powershell
.\.venv\Scripts\python.exe -m sheet_happens
```

Para imprimir ao executar diretamente do código-fonte, prepare o leitor portátil
ou configure `sumatra_path`:

```powershell
.\.venv\Scripts\python.exe tools\build\baixar_sumatra.py
```

A geração do executável já prepara esse componente automaticamente.

## Layout da planilha

O aplicativo foi feito para uma estrutura específica de colunas; ele não é um
editor genérico de qualquer planilha.

| Coluna | Conteúdo |
| --- | --- |
| A | Contador para referências ordinais |
| B | Data de início do contrato |
| C | Identificador do apartamento; a linha seguinte pode conter `Obs:` |
| D | Inquilino; texto da observação na linha `Obs:` |
| E | Aluguel e caução no mesmo campo |
| F | Vencimento |
| G | Lavanderia |
| H | Pagamento |
| I | Aviso de saída ou entrada |

O cabeçalho usa `APT.` em C1, `INQUILINO` em D1 e mês por extenso com ano em H1,
por exemplo `PAG. MÊS NOVEMBRO DE 2026`. As linhas são localizadas pelo identificador
do imóvel. Observações mescladas são escritas na célula de origem da mesclagem.
A referência especial `BELLA` é reconhecida em A quando C está vazia.
