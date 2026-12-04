from __future__ import annotations

from typing import Literal

from fastmcp import FastMCP

from sheet_happens.core.errors import UserError
from sheet_happens.logging_setup import log_failure
from sheet_happens.services.printing import Printing
from sheet_happens.services.service import RentalService


def create_server(service: RentalService, printing: Printing) -> FastMCP:
    server = FastMCP("sheet-happens", instructions="Operações de aluguel. Escritas exigem confirmação humana local.",
                     mask_error_details=True)

    def safely(call, *args):
        try:
            return call(*args)
        except UserError as exc:
            log_failure(exc)
            return {"erro": str(exc)}
        except Exception as exc:
            log_failure(exc)
            return {"erro": "Não foi possível concluir a operação. Tente novamente ou peça ajuda a quem instalou."}

    def stage(name: str, args: dict):
        return safely(service.prepare, [{"ferramenta": name, "argumentos": args}])

    @server.tool
    def listar_apartamentos() -> dict:
        """Lista imóveis, inquilinos, vencimentos e pagamentos; não altera a planilha."""
        return safely(service.listing)

    @server.tool
    def registrar_pagamento(apartamento: str, data: str) -> dict:
        """Prepara PAGO + data em H. Só o dia usa mês/ano de H1. Exige confirmação na janela."""
        return stage("registrar_pagamento", {"apartamento": apartamento, "data": data})

    @server.tool
    def limpar_pagamento(apartamento: str) -> dict:
        """Prepara apagar o pagamento de um imóvel. Exige confirmação na janela."""
        return stage("limpar_pagamento", {"apartamento": apartamento})

    @server.tool
    def trocar_inquilino(apartamento: str, nome: str, data_inicio: str | None = None) -> dict:
        """Prepara novo nome em maiúsculas, início opcional e limpeza do pagamento. Exige confirmação."""
        return stage("trocar_inquilino", {"apartamento": apartamento, "nome": nome, "data_inicio": data_inicio})

    @server.tool
    def atualizar_dado_apartamento(apartamento: str,
                                   campo: Literal["valor_aluguel", "vencimento", "lavanderia", "aviso", "observacao"],
                                   valor: str) -> dict:
        """Prepara alteração de um campo permitido. Observações só na âncora da mesclagem."""
        return stage("atualizar_dado_apartamento", {"apartamento": apartamento, "campo": campo, "valor": valor})

    @server.tool
    def virar_mes(mes: str | int, ano: int) -> dict:
        """Prepara cabeçalho, nome da aba e limpeza de todos os pagamentos. Lista o que será apagado."""
        return stage("virar_mes", {"mes": mes, "ano": ano})

    @server.tool
    def preparar_pedido(acoes: list[dict]) -> dict:
        """Valida e prepara várias ações específicas juntas, sem nenhuma escrita remota."""
        return safely(service.prepare, acoes)

    @server.tool
    def confirmar_pedido(token: str) -> dict:
        """Grava plano previamente autorizado pelo botão local; o modelo não pode autorizar."""
        return safely(service.commit, token)

    @server.tool
    def preparar_desfazer() -> dict:
        """Prepara restaurar valores anteriores do histórico local, com confirmação na janela."""
        return safely(service.prepare_undo)

    @server.tool
    def gerar_pdf() -> dict:
        """Exporta somente a aba de trabalho, A4 paisagem, ajustada à largura. Retorna caminho local."""
        return safely(printing.generate)

    @server.tool
    def imprimir(caminho_pdf: str) -> dict:
        """Imprime PDF gerado e autorizado pelo clique local em Imprimir, via SumatraPDF portátil."""
        return safely(printing.print_pdf, caminho_pdf)

    return server
