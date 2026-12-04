"""Dados e ações compartilhados pelos testes, sempre com pessoas fictícias."""
import json
from pathlib import Path

from sheet_happens.config import Config
from sheet_happens.integrations.gemini import LanguageModel


def action(tool, **args):
    return {"ferramenta": tool, "argumentos": args}


def confirm(service, plan):
    service.authorize_from_ui(plan["token"], month_reset_checked=plan["apaga_pagamentos_do_mes"])
    return service.commit(plan["token"])


def response(**changes):
    payload = {"trocar_inquilino": [], "atualizar_dado_apartamento": [], "virar_mes": None,
               "registrar_pagamento": [], "limpar_pagamento": [], "pergunta": None,
               "consultar": False, "visualizar_pdf": False}
    payload.update(changes)
    return json.dumps(payload, ensure_ascii=False)


def model(tmp_path):
    return LanguageModel(Config("id", Path("key.json"), tmp_path))


def listing():
    return {"mes": 12, "ano": 2026, "apartamentos": [
        {"apartamento": "102", "contador": "2", "inquilino": "PESSOA FICTÍCIA NÃO ENVIAR"}]}
