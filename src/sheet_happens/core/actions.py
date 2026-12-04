from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from sheet_happens.core.errors import UserError


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ApartmentArgs(StrictModel):
    apartamento: str


class PaymentArgs(ApartmentArgs):
    data: str = Field(
        description="Dia numerico, dd/mm/aaaa ou aaaa-mm-dd. Nunca invente uma data de pagamento.",
        pattern=r"^(?:\d{1,2}|\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{2}-\d{2}|[Dd][Ii][Aa] \d{1,2})$",
    )


class TenantArgs(ApartmentArgs):
    nome: str
    data_inicio: str | None = None


class FieldArgs(ApartmentArgs):
    campo: Literal["valor_aluguel", "vencimento", "lavanderia", "aviso", "observacao"]
    valor: str


class MonthArgs(StrictModel):
    mes: str | int
    ano: int = Field(strict=True, ge=2000, le=2199)


class PaymentAction(StrictModel):
    ferramenta: Literal["registrar_pagamento"]
    argumentos: PaymentArgs


class ClearAction(StrictModel):
    ferramenta: Literal["limpar_pagamento"]
    argumentos: ApartmentArgs


class TenantAction(StrictModel):
    ferramenta: Literal["trocar_inquilino"]
    argumentos: TenantArgs


class FieldAction(StrictModel):
    ferramenta: Literal["atualizar_dado_apartamento"]
    argumentos: FieldArgs


class MonthAction(StrictModel):
    ferramenta: Literal["virar_mes"]
    argumentos: MonthArgs


Action = Annotated[PaymentAction | ClearAction | TenantAction | FieldAction | MonthAction,
                   Field(discriminator="ferramenta")]


class Interpretation(StrictModel):
    acoes: list[Action] = Field(default_factory=list, max_length=30)
    pergunta: str | None = None
    consultar: bool = False
    visualizar_pdf: bool = False


class ModelPlan(StrictModel):
    """Formato do modelo: cada ferramenta tem um campo obrigatório, mesmo quando vazio.

    Evita que uma resposta apenas com flags opcionais seja aceita como um plano.
    Os argumentos continuam sendo os mesmos validados pelo servidor MCP.
    """

    trocar_inquilino: list[TenantArgs] = Field(max_length=30)
    atualizar_dado_apartamento: list[FieldArgs] = Field(max_length=30)
    virar_mes: MonthArgs | None
    registrar_pagamento: list[PaymentArgs] = Field(max_length=30)
    limpar_pagamento: list[ApartmentArgs] = Field(max_length=30)
    pergunta: str | None
    consultar: bool
    visualizar_pdf: bool

    def interpretation(self) -> Interpretation:
        actions = []
        # A competência nova precisa vigorar antes de interpretar dias de pagamento.
        if self.virar_mes:
            actions.append({"ferramenta": "virar_mes", "argumentos": self.virar_mes.model_dump()})
        tenants = {item.apartamento for item in self.trocar_inquilino}
        payments = {item.apartamento for item in self.registrar_pagamento}
        for tool in ("trocar_inquilino", "atualizar_dado_apartamento", "limpar_pagamento", "registrar_pagamento"):
            for arguments in getattr(self, tool):
                if tool == "limpar_pagamento":
                    if self.virar_mes or arguments.apartamento in tenants - payments:
                        continue  # A virada e a troca já limpam os pagamentos.
                    if arguments.apartamento in payments:
                        raise UserError(f"Você quer registrar ou apagar o pagamento do imóvel {arguments.apartamento}?")
                actions.append({"ferramenta": tool, "argumentos": arguments.model_dump()})
        if self.pergunta and actions:
            return Interpretation(pergunta=self.pergunta)
        return Interpretation(acoes=actions, pergunta=self.pergunta,
                              consultar=self.consultar, visualizar_pdf=self.visualizar_pdf)


def validate_actions(raw: list[dict]) -> list[dict]:
    try:
        parsed = Interpretation(acoes=raw)
        if not parsed.acoes:
            raise UserError("O pedido não contém alterações. Escreva o que deseja mudar.")
        return [a.model_dump() for a in parsed.acoes]
    except ValidationError as exc:
        raise UserError("Não consegui entender todos os detalhes. Escreva o apartamento e o que deseja alterar.") from exc
