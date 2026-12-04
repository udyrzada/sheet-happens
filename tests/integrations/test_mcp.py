import pytest
from fastmcp import Client

from sheet_happens.core.actions import ModelPlan
from sheet_happens.core.errors import UserError
from sheet_happens.demo import DemoModel
from sheet_happens.integrations.mcp_server import create_server
from sheet_happens.services.controller import Controller
from sheet_happens.services.printing import Printing


async def test_real_mcp_tool_discovery_and_guard(service, gateway, tmp_path):
    printing = Printing(gateway, tmp_path / "pdfs", demo=True)
    server = create_server(service, printing)
    async with Client(server) as client:
        names = {t.name for t in await client.list_tools()}
        assert {"listar_apartamentos", "registrar_pagamento", "limpar_pagamento", "trocar_inquilino",
                "atualizar_dado_apartamento", "virar_mes", "gerar_pdf", "imprimir"} <= names
        assert not any("authorize" in name or "autorizar" in name for name in names)
        plan = (await client.call_tool("registrar_pagamento", {"apartamento": "102", "data": "10"})).data
        assert gateway.writes == []
        blocked = (await client.call_tool("confirmar_pedido", {"token": plan["token"]})).data
        assert "Confirmar" in blocked["erro"]
        service.authorize_from_ui(plan["token"])
        result = (await client.call_tool("confirmar_pedido", {"token": plan["token"]})).data
        assert "salvas" in result["mensagem"]
        assert gateway.snapshot.value("H4") == "PAGO\n10/11/2026"


async def test_controller_multiple_actions_and_pdf(service, gateway, tmp_path):
    printing = Printing(gateway, tmp_path / "pdfs", demo=True)
    controller = Controller(create_server(service, printing), service, printing, DemoModel())
    result = await controller.interpret("o 102 pagou dia 10 e o 203 agora é da Ana Exemplo")
    plan = result["plano"]
    assert gateway.writes == []
    await controller.confirm(plan["token"], False)
    assert gateway.snapshot.value("D10") == "ANA EXEMPLO"
    pdf = await controller.call("gerar_pdf")
    # Caminho absoluto é aceito pelo protocolo; a própria ferramenta controla a autorização.
    with pytest.raises(UserError, match="botão Imprimir"):
        await controller.call("imprimir", {"caminho_pdf": pdf["caminho_pdf"]})


def test_demo_next_month_crosses_year():
    result = DemoModel().interpret("próximo mês", {"mes": 12, "ano": 2026})
    assert result.acoes[0].argumentos.ano == 2027
    assert result.acoes[0].argumentos.mes == 1


async def test_model_plan_month_change_and_payment_use_new_period(service, gateway, tmp_path):
    gateway.snapshot.title = "Dezembro 2026"
    gateway.snapshot.cells["H1"] = "PAG. MÊS\nDEZEMBRO\nDE 2026"
    interpretation = ModelPlan(trocar_inquilino=[], atualizar_dado_apartamento=[], virar_mes={"mes": 1, "ano": 2027},
                               registrar_pagamento=[{"apartamento": "102", "data": "10"}],
                               limpar_pagamento=[], pergunta=None, consultar=False, visualizar_pdf=False).interpretation()
    printing = Printing(gateway, tmp_path / "pdfs", demo=True)
    controller = Controller(create_server(service, printing), service, printing, DemoModel())
    plan = await controller.call("preparar_pedido", {"acoes": [a.model_dump() for a in interpretation.acoes]})
    assert not gateway.writes
    assert "03/11/2026" in plan["resumo"]  # O pagamento anterior aparece antes da limpeza.
    await controller.confirm(plan["token"], True)
    assert gateway.snapshot.value("H4") == "PAGO\n10/01/2027"
    assert gateway.snapshot.title == "Janeiro 2027"
