# Desenvolvimento e distribuição

[Voltar ao README](../README.md) · [Configuração e planilha](configuracao.md)

Execute os comandos deste guia na raiz do repositório, em Windows x64.

## Ambiente de desenvolvimento

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[dev]'
.\.venv\Scripts\python.exe -m sheet_happens --demo
```

O projeto requer Python 3.11 ou superior. O ambiente de referência usa Windows x64
e Python 3.14; `requirements.lock.txt` registra suas versões. `pyproject.toml`
define as dependências e o ponto de entrada `sheet-happens`.

A demonstração usa uma planilha em memória e um interpretador de exemplos, sem
acessar Google, Gemini ou a impressora. Para pedidos livres, siga a
[configuração de uso real](configuracao.md) e execute sem `--demo`.

## Organização do código

Todos os módulos da aplicação ficam em `src/sheet_happens/`:

| Pasta ou módulo | Responsabilidade |
| --- | --- |
| `core/actions.py` | Estrutura e validação das ações propostas |
| `core/domain.py` | Leitura do layout, identificação dos imóveis e aplicação das mudanças |
| `core/errors.py` | Erros apresentados ao usuário |
| `services/controller.py` | Coordenação entre interface, modelo e cliente MCP |
| `services/service.py` | Preparação dos planos, confirmação, gravação e desfazer |
| `services/history.py` | Histórico local em SQLite |
| `services/printing.py` | Geração, autorização e envio do PDF à impressora |
| `integrations/gemini.py` | Chamadas ao Gemini e interpretação da resposta |
| `integrations/privacy.py` | Preparação do texto no modo protegido |
| `integrations/google_sheets.py` | Autenticação, leitura, escrita e exportação do Google Sheets |
| `integrations/mcp_server.py` | Ferramentas oferecidas pelo servidor FastMCP |
| `ui/` | Janela, composição visual, tema e renderização da prévia PDF |
| `assets/` | Ícones PNG e ICO distribuídos com o pacote Python |
| `config.py` e `paths.py` | Configuração privada e localização dos recursos |
| `demo.py` | Planilha e interpretador de demonstração, com dados fictícios |
| `logging_setup.py` | Logs de diagnóstico |
| `__main__.py` | Inicialização da interface, demonstração e servidor MCP |

Os recursos visuais ficam no pacote para funcionar tanto na instalação Python
quanto no executável. `paths.py` centraliza sua localização; o SumatraPDF fica em
`vendor/` no desenvolvimento e dentro do pacote compilado na distribuição.

As ferramentas de preparação do pacote ficam em `tools/build/`. Os scripts
PowerShell de instalação e atalho ficam em `tools/windows/`; mantenha o BOM UTF-8
e as quebras de linha CRLF desses scripts para o Windows PowerShell 5.1.

## Testes e qualidade

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check src tests tools
.\.venv\Scripts\python.exe -m pip check
```

Os testes acompanham as áreas da aplicação em `tests/services/`,
`tests/integrations/` e `tests/ui/`. Fixtures compartilhadas ficam em
`tests/conftest.py`; fábricas de dados e ações auxiliares ficam em `tests/helpers.py`.

A suíte usa dados fictícios, HTTP simulado e uma planilha em memória. Cobre
interpretação, MCP, confirmação, concorrência, falhas parciais, desfazer, privacidade,
PDF, teclado e interface. Não escreve na planilha real nem imprime. Os testes de
interface abrem janelas brevemente e precisam de uma sessão gráfica.

Para validar também o fluxo completo de demonstração pela linha de comando:

```powershell
.\.venv\Scripts\python.exe -m sheet_happens --smoke-test "$env:TEMP\sheet-happens-smoke.json"
```

Sem `--with-gemini`, esse comando não chama a API. O arquivo de resultado é
produzido no diretório temporário indicado.

## Gerar o executável Windows

```powershell
.\.venv\Scripts\python.exe tools\build\build.py
```

O script executa os testes, prepara o ícone, baixa o SumatraPDF com verificação de
SHA256 e usa `tools/build/sheet-happens.spec` para gerar
`dist/AtualizarAlugueis/` com PyInstaller. `tools/build/entrypoint.py` é o ponto de
entrada do executável; o comando Python continua sendo `python -m sheet_happens`.

O pacote inclui bibliotecas, fontes, documentação, scripts de instalação e licenças.
O executável é validado com dados fictícios e o resultado fica em
`VALIDACAO_EXECUTAVEL.json`. O build também inclui o código-fonte correspondente
do SumatraPDF na pasta `licencas/`.

O modelo `config/config.exemplo.json` é copiado para a raiz do pacote como
`config.exemplo.json`. Os scripts de `tools/windows/` são copiados para junto do
executável, preservando o funcionamento da instalação.

O guia pessoal é opcional: se `docs/local/GUIA_DO_PAI.pdf` existir, será copiado para
a raiz do pacote como `GUIA_DO_PAI.pdf`. A pasta `docs/local/` é ignorada pelo Git e
sua ausência não impede o build. Somente os guias públicos e `docs/images/` são
copiados como documentação; outros arquivos locais não são incluídos.

## Instalar o pacote

Copie a pasta `dist/AtualizarAlugueis/` inteira para o computador de destino,
mantendo `_internal/` junto do executável. Esse computador não precisa de Python.
Dentro da pasta que contém `AtualizarAlugueis.exe`, execute:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\instalar.ps1 -Credenciais 'C:\Segredos\conta-servico.json' -SpreadsheetId 'SEU_ID_DA_PLANILHA'
```

Use `-SheetId` para selecionar uma aba específica. O instalador prepara
`%LOCALAPPDATA%\sheet-happens` e o atalho, sem sobrescrever uma configuração
existente. Depois, guarde `gemini-chave.txt` nessa pasta e ajuste o `config.json`
privado, incluindo `gemini_enabled: true`. Veja os campos no
[guia de configuração](configuracao.md#2-configuração-privada).

Para recriar somente o atalho, execute `criar-atalho.ps1` na pasta do pacote.
O código-fonte dos scripts está em `tools/windows/`; ele não deve ser executado
como se essa pasta já contivesse a aplicação compilada.

## Arquivos locais e publicação

| Local | Conteúdo | Versionado |
| --- | --- | --- |
| `config/config.exemplo.json` | Modelo público sem credenciais | Sim |
| `docs/images/` | Captura com dados fictícios | Sim |
| `src/sheet_happens/assets/` | Ícones da aplicação | Sim |
| `docs/local/` | Guia pessoal e outros documentos locais | Não |
| `.venv/` e caches | Ambiente e arquivos temporários | Não |
| `vendor/` | SumatraPDF baixado e fontes correspondentes | Não |
| `build/` e `dist/` | Arquivos intermediários e pacote Windows | Não |
| `%LOCALAPPDATA%\sheet-happens` | Configuração, chaves, histórico e PDFs de uso real | Fora do repositório |

As regras de `build/`, `dist/` e `vendor/` no `.gitignore` se aplicam à raiz do
repositório. `tools/build/` contém código-fonte e deve ser versionada.
