from __future__ import annotations

import argparse
import asyncio
import json
import logging
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk

from sheet_happens.config import Config, app_dir
from sheet_happens.core.errors import UserError
from sheet_happens.demo import DemoModel, DemoSheets
from sheet_happens.integrations.gemini import LanguageModel
from sheet_happens.integrations.google_sheets import GoogleSheets
from sheet_happens.integrations.mcp_server import create_server
from sheet_happens.logging_setup import configure_logging, log_failure
from sheet_happens.services.controller import Controller
from sheet_happens.services.history import History
from sheet_happens.services.printing import Printing
from sheet_happens.services.service import RentalService
from sheet_happens.ui.app import App


def make_controller(config: Config | None = None, *, demo_dir: Path | None = None) -> Controller:
    if demo_dir:
        gateway, data_dir, model = DemoSheets(), demo_dir, DemoModel()
        history_limit, sumatra = 50, None
    else:
        config = config or Config.load()
        gateway, data_dir, model = GoogleSheets(config), config.data_dir, LanguageModel(config)
        history_limit, sumatra = config.history_limit, config.sumatra_path
    service = RentalService(gateway, History(data_dir / "historico.sqlite3", history_limit))
    printing = Printing(gateway, data_dir / "pdfs", sumatra, demo=bool(demo_dir))
    return Controller(create_server(service, printing), service, printing, model)


async def smoke_test(controller: Controller, *, with_gemini: bool = False) -> dict:
    from sheet_happens.ui.preview import render_pdf

    request = await controller.interpret("o 102 pagou dia 10 e o 203 agora é da Ana Exemplo")
    plan = request["plano"]
    blocked = False
    try:
        await controller.call("confirmar_pedido", {"token": plan["token"]})
    except UserError:
        blocked = True
    assert blocked
    await controller.confirm(plan["token"], False)
    listing = await controller.call("listar_apartamentos")
    assert next(a for a in listing["apartamentos"] if a["apartamento"] == "203")["inquilino"] == "ANA EXEMPLO"
    pdf = await controller.call("gerar_pdf")
    pages = render_pdf(pdf["caminho_pdf"])
    assert pages
    undo = await controller.call("preparar_desfazer")
    await controller.confirm(undo["token"], False)
    result = {"ok": True, "mcp": True, "confirmacao_obrigatoria": blocked, "pdf_paginas": len(pages),
              "desfazer": True, "dados": "fictícios", "impressao_fisica": False}
    if with_gemini:
        original = controller.service.gateway.read().fingerprint()
        request = await controller.interpret(
            "Mudar o inquilino do apartamento 101 para Ana Exemplo, com o valor do aluguel em 1500 e "
            "calção em 750, vencimento no dia 15, lavanderia sim 2x. Atualize a coluna de pagamento para "
            "informar que é no mês de dezembro e remova a data de todos os pagamentos")
        assert controller.service.gateway.read().fingerprint() == original
        plan = request["plano"]
        assert plan["apaga_pagamentos_do_mes"]
        await controller.confirm(plan["token"], True)
        updated = controller.service.gateway.read()
        assert updated.title == "Dezembro 2026" and updated.value("D2") == "ANA EXEMPLO"
        assert "1500" in updated.value("E2") and "750" in updated.value("E2")
        assert "15" in updated.value("F2") and "2X" in str(updated.value("G2")).upper()
        assert all(updated.value(f"H{a.row}") == "" for a in updated.apartments())
        undo = await controller.call("preparar_desfazer")
        await controller.confirm(undo["token"], False)
        assert controller.service.gateway.read().fingerprint() == original
        result["gemini_real"] = True
        result["pedido_composto_completo"] = True
    return result


def main():
    parser = argparse.ArgumentParser(description="Atualizar Aluguéis")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--demo", action="store_true", help="Somente dados fictícios")
    parser.add_argument("--smoke-test", type=Path, metavar="RESULTADO_JSON")
    parser.add_argument("--with-gemini", action="store_true", help="Valida a API Gemini com dados fictícios")
    parser.add_argument("--server", action="store_true", help="Servidor MCP stdio; somente para uso técnico")
    args = parser.parse_args()
    if args.with_gemini and not args.smoke_test:
        parser.error("A validação do Gemini exige --smoke-test")
    temp = tempfile.TemporaryDirectory(prefix="sheet-happens-demo-") if args.demo or args.smoke_test else None
    config = None
    data_dir = Path(temp.name) if temp else app_dir()
    configure_logging(data_dir)
    try:
        if not temp:
            config = Config.load(args.config)
        controller = make_controller(config, demo_dir=Path(temp.name) if temp else None)
        if args.smoke_test:
            if args.with_gemini:
                local_config = Config.load(args.config)
                controller.model = LanguageModel(local_config)
            result = asyncio.run(smoke_test(controller, with_gemini=args.with_gemini))
            args.smoke_test.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        elif args.server:
            controller.server.run(transport="stdio", show_banner=False)
        else:
            root = ctk.CTk()
            App(root, controller, demo=args.demo)
            root.mainloop()
    except Exception as exc:
        log_failure(exc)
        if args.smoke_test:
            args.smoke_test.write_text(json.dumps({"ok": False, "erro": type(exc).__name__}), encoding="utf-8")
            raise
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Atualizar Aluguéis", str(exc) if isinstance(exc, UserError)
                             else "O programa não conseguiu iniciar. Peça ajuda a quem instalou.", parent=root)
        root.destroy()
    finally:
        if temp:
            logging.shutdown()
            temp.cleanup()


if __name__ == "__main__":
    main()
