<div align="center">
  <img src="src/sheet_happens/assets/sheet-happens.png" alt="Ícone do sheet-happens" width="80">
  <h1>sheet-happens</h1>
  <p><strong>Sua planilha em dia, uma mensagem de cada vez.</strong></p>
  <p>Controle de aluguéis em português, com Gemini, Google Sheets e conferência antes de salvar.</p>
  <p>
    <img src="https://img.shields.io/badge/Windows-x64-1f624a" alt="Windows x64">
    <img src="https://img.shields.io/badge/Python-3.11%2B-3776ab?logo=python&logoColor=white" alt="Python 3.11 ou superior">
    <img src="https://img.shields.io/badge/Gemini-API-8e75b2" alt="Gemini API">
    <img src="https://img.shields.io/badge/MCP-FastMCP-1f624a" alt="Ferramentas FastMCP">
  </p>
  <p>
    <a href="#experimente-sem-credenciais">Experimentar</a> ·
    <a href="docs/configuracao.md">Configurar a planilha</a> ·
    <a href="#gerar-o-executável-windows">Gerar o executável</a> ·
    <a href="docs/desenvolvimento.md">Desenvolvimento</a>
  </p>
</div>

---

Escreva o que mudou no aluguel, confira o plano e confirme. O **sheet-happens**
atualiza sua planilha no Google Sheets, mantém um histórico para desfazer a última
alteração e gera uma prévia em PDF para impressão.

![Interface do sheet-happens: painel de imóveis, pagamentos e campo para pedidos](docs/images/interface.png)

<p align="center"><sub>Interface em modo demonstração. Todos os dados da imagem são fictícios.</sub></p>

## O que você pode fazer

| Recurso | No dia a dia |
| --- | --- |
| Pedidos em português | Registre pagamentos, troque inquilinos e atualize valores, datas e observações. |
| Visão do mês | Consulte os imóveis, os pagamentos recebidos e o que está em aberto. |
| Conferência antes de salvar | Revise o plano e clique em **Confirmar e salvar** para gravar. |
| Virada de mês | Atualize o período e confirme a limpeza dos pagamentos. |
| Histórico local | Prepare e confira a restauração da última alteração. |
| PDF e impressão | Veja a prévia e imprima pela impressora padrão do Windows. |

O aplicativo usa **Gemini via API**, sem precisar executar um modelo no computador.
A interface é feita com CustomTkinter; as operações da planilha passam por ferramentas MCP.

## Experimente sem credenciais

Use **Windows x64 e Python 3.11 ou superior**. No PowerShell:

```powershell
git clone https://github.com/udyrzada/sheet-happens.git
cd sheet-happens

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[dev]'
.\.venv\Scripts\python.exe -m sheet_happens --demo
```

Se já clonou o projeto, comece pelo comando que cria o ambiente `.venv`, na raiz
do repositório.

A demonstração funciona sem conta Google ou chave Gemini. Usa uma planilha em
memória e reconhece estes exemplos:

```text
o 102 pagou dia 10 e o 203 agora é da Ana Exemplo
próximo mês
listar
ver PDF
```

As alterações da demonstração são temporárias. Ela não acessa a planilha real nem
envia documentos à impressora. Para interpretar outros pedidos, configure o uso real.

## Conecte sua planilha e o Gemini

Você vai precisar de acesso à internet, uma planilha no layout esperado, uma conta
de serviço do Google e uma chave da API Gemini.

1. Ative as APIs **Google Sheets** e **Google Drive** no projeto do Google Cloud.
2. Compartilhe a planilha como **Editor** com a conta de serviço.
3. Prepare o `config.json`, o JSON da conta de serviço e a chave Gemini em
   `%LOCALAPPDATA%\sheet-happens`.
4. Defina o modelo e habilite `gemini_enabled` na configuração privada.
5. Inicie a aplicação:

   ```powershell
   .\.venv\Scripts\python.exe -m sheet_happens
   ```

**[Siga o guia de configuração completo →](docs/configuracao.md)**

O guia explica cada campo do [modelo público de configuração](config/config.exemplo.json),
os modos protegido e livre do Gemini, o layout das colunas e a preparação da impressão.
O programa foi feito para esse layout de aluguéis; confira a estrutura antes de conectar sua planilha.

## Use em quatro passos

1. **Escreva:** descreva a mudança e clique em **Conferir pedido** ou use `Ctrl + Enter`.
2. **Confira:** revise os imóveis, os nomes, os valores e as datas no plano apresentado.
3. **Confirme:** clique em **Confirmar e salvar**, ou em **Cancelar** para corrigir o pedido.
4. **Imprima, se quiser:** abra a prévia do PDF, confira o documento e clique em **Imprimir**.

Com o Gemini configurado, você pode escrever pedidos como estes, usando dados fictícios:

```text
O 102 pagou dia 10.

Troque o inquilino do 203 para "Ana Exemplo".

Altere o aluguel do 101 para 1500, caução 750 e vencimento dia 15.
```

Na virada de mês, há uma confirmação adicional para limpar os pagamentos.
**Desfazer última alteração** também prepara um plano para você conferir e confirmar.

## Gerar o executável Windows

Com o ambiente de desenvolvimento instalado, execute **na raiz do projeto**:

```powershell
.\.venv\Scripts\python.exe tools\build\build.py
```

O pacote será criado aqui:

```text
dist/
└── AtualizarAlugueis/
    ├── AtualizarAlugueis.exe
    ├── _internal/
    ├── instalar.ps1
    ├── criar-atalho.ps1
    └── ...
```

O build executa os testes, prepara o SumatraPDF portátil e valida o executável com
dados fictícios. **Copie a pasta `AtualizarAlugueis` inteira** para o computador de
destino, mantendo `_internal/` junto do `.exe`. O computador de destino não precisa de Python.

Veja [como compilar](docs/desenvolvimento.md#gerar-o-executável-windows) e
[como instalar o pacote e criar o atalho](docs/desenvolvimento.md#instalar-o-pacote).

## Como funciona

```mermaid
flowchart LR
    A["Pedido em português"] --> B["Gemini"]
    B --> C["Plano via MCP"]
    C --> D["Sua conferência e confirmação"]
    D --> E["Google Sheets"]
    E --> F["Prévia PDF e impressão"]
```

O cliente e o servidor FastMCP funcionam no mesmo processo. O modelo propõe ações;
as ferramentas validam o plano e a interface solicita a confirmação antes da gravação.
Imprimir exige um clique separado após a prévia do documento.

## Para desenvolver

Depois de instalar o ambiente com `pip install -e '.[dev]'`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check src tests tools
.\.venv\Scripts\python.exe -m pip check
```

Os testes usam dados fictícios, HTTP simulado e uma planilha em memória. Cobrem
interpretação, MCP, confirmação, concorrência, falhas parciais, desfazer, privacidade,
PDF e interface. Não escrevem na planilha real nem enviam papel à impressora.

```text
config/                    modelo público de configuração
docs/                      guias e captura da interface
src/sheet_happens/
  core/                    regras, ações e estruturas dos aluguéis
  services/                pedidos, histórico e impressão
  integrations/            Gemini, Google Sheets, MCP e privacidade
  ui/                      janela, tema e prévia PDF
  assets/                  ícones incluídos no pacote Python
tests/                     testes por área e auxiliares compartilhados
tools/
  build/                   PyInstaller, ícone e SumatraPDF
  windows/                 instalador e criação de atalho
pyproject.toml             dependências e metadados
requirements.lock.txt      versões do ambiente de referência
```

O [guia de desenvolvimento](docs/desenvolvimento.md) detalha a arquitetura, as
verificações e o empacotamento Windows.

## Dados e arquivos locais

Credenciais, configuração de uso real, histórico e PDFs ficam na pasta privada
`%LOCALAPPDATA%\sheet-happens`. No modo livre, o pedido original, incluindo nomes
digitados, é enviado ao Gemini. Os modos de interpretação estão descritos no
[guia de configuração](docs/configuracao.md#3-modos-de-interpretação).

O `.gitignore` exclui chaves, dados pessoais, caches, ambientes e as pastas geradas
`build/`, `dist/` e `vendor/`. O guia pessoal `docs/local/GUIA_DO_PAI.pdf` também fica
fora do versionamento e é opcional no build.

<details>
<summary><strong>O Gemini entendeu algo errado. Como corrigir?</strong></summary>

Clique em **Cancelar**, ajuste o pedido e gere um novo plano. Se a mudança já foi
salva, use **Desfazer última alteração**, confira a restauração e confirme.

</details>

<details>
<summary><strong>A planilha foi salva, mas a geração do PDF falhou.</strong></summary>

Gere uma nova prévia do PDF sem repetir o pedido de alteração. O histórico local
permite conferir e desfazer a última gravação, se necessário.

</details>
