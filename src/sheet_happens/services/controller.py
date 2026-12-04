from __future__ import annotations

from fastmcp import Client

from sheet_happens.core.errors import UserError


class Controller:
    """Toda operação de planilha e impressão passa pelo cliente MCP real em memória."""

    def __init__(self, server, service, printing, model):
        self.server, self.service, self.printing, self.model = server, service, printing, model

    async def call(self, tool: str, args: dict | None = None) -> dict:
        async with Client(self.server, timeout=240) as client:
            result = await client.call_tool(tool, args or {})
            data = result.data
            if not isinstance(data, dict):
                raise UserError("O programa recebeu uma resposta inesperada. Peça ajuda a quem instalou.")
            if "erro" in data:
                raise UserError(data["erro"])
            return data

    async def interpret(self, text: str) -> dict:
        listing = await self.call("listar_apartamentos")
        interpreted = self.model.interpret(text, listing)
        if interpreted.pergunta:
            raise UserError(interpreted.pergunta)
        if interpreted.acoes:
            return {"tipo": "plano", "plano": await self.call("preparar_pedido", {
                "acoes": [a.model_dump() for a in interpreted.acoes]})}
        if interpreted.visualizar_pdf:
            return {"tipo": "pdf", "pdf": await self.call("gerar_pdf")}
        return {"tipo": "consulta", "consulta": listing}

    async def confirm(self, token: str, reset: bool) -> dict:
        self.service.authorize_from_ui(token, month_reset_checked=reset)
        return await self.call("confirmar_pedido", {"token": token})

    async def print_from_ui(self, path: str) -> dict:
        self.printing.authorize_from_ui(path)
        return await self.call("imprimir", {"caminho_pdf": path})
