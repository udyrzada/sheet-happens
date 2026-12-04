import asyncio
import gc
import time
import tkinter as tk

import pytest

from sheet_happens.__main__ import make_controller
from sheet_happens.ui import App


def drain(root, app, *, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        root.update()
        if not app.busy and app.events.empty():
            return
        time.sleep(0.03)
    raise AssertionError("A interface não concluiu a operação")


@pytest.fixture(scope="module")
def tk_parent():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk indisponível neste ambiente: {exc}")
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture(autouse=True)
def collect_tk_objects_on_ui_thread(tk_parent):
    yield
    # Janelas destruídas têm ciclos Python; seus objetos Tk devem ser liberados nesta thread.
    gc.collect()


def test_tk_confirm_cancel_undo_month_checkbox_and_pdf(tmp_path, tk_parent):
    root = tk.Toplevel(tk_parent)
    root.withdraw()
    controller = make_controller(demo_dir=tmp_path)
    app = App(root, controller, demo=True)
    try:
        drain(root, app)
        assert "Novembro 2026" in app.result.get("1.0", "end")
        assert (app.total_var.get(), app.paid_var.get(), app.open_var.get()) == ("9", "2", "7")
        app.input.insert("1.0", "o 102 pagou dia 10 e o 203 agora é da Ana Exemplo")
        root.update()
        app.send()
        drain(root, app)
        assert app.pending
        assert controller.service.gateway.writes == []
        app.confirm()
        drain(root, app)
        assert app.preview_window.winfo_exists()
        assert app.pdf_path
        assert app.preview_print.cget("state") == "disabled"  # Demo jamais imprime.
        assert controller.service.gateway.snapshot.value("H4") == "PAGO\n10/11/2026"
        assert (app.paid_var.get(), app.open_var.get()) == ("1", "8")
        app.undo()
        drain(root, app)
        app.confirm()
        drain(root, app)
        assert controller.service.gateway.snapshot.value("H4") == "PAGO\n03/11/2026"
        assert (app.paid_var.get(), app.open_var.get()) == ("2", "7")
        app.input.delete("1.0", "end")
        app.input.insert("1.0", "próximo mês")
        root.update()
        app.send()
        drain(root, app)
        assert app.pending["apaga_pagamentos_do_mes"]
        assert app.confirm_button.cget("state") == "disabled"
        app.reset_checked.set(True)
        app._button_states()
        assert app.confirm_button.cget("state") == "normal"
        app.cancel()
        assert not app.pending
        assert controller.service.gateway.snapshot.title == "Novembro 2026"
    finally:
        app.busy = False
        app.close()


def test_ui_edit_invalidates_pending_confirmation(tmp_path, tk_parent):
    root = tk.Toplevel(tk_parent)
    root.withdraw()
    controller = make_controller(demo_dir=tmp_path)
    app = App(root, controller, demo=True)
    try:
        drain(root, app)
        plan = asyncio.run(controller.interpret("o 102 pagou dia 10"))["plano"]
        app._show_plan(plan)
        app.input.insert("1.0", "outro pedido")
        root.update()
        assert app.pending is None
        assert controller.service.gateway.writes == []
    finally:
        app.close()


@pytest.mark.parametrize("width", [760, 930])
def test_confirmation_and_bottom_controls_fit_at_minimum_height(tmp_path, tk_parent, width):
    root = tk.Toplevel(tk_parent)
    controller = make_controller(demo_dir=tmp_path)
    app = App(root, controller, demo=True)
    try:
        drain(root, app)
        root.geometry(f"{width}x640")
        root.deiconify()
        plan = asyncio.run(controller.interpret("próximo mês"))["plano"]
        app._show_plan(plan)
        root.update()
        assert app.confirm_button.winfo_ismapped()
        assert app.undo_button.winfo_ismapped()
        assert app.confirm_button.winfo_rootx() + app.confirm_button.winfo_width() <= root.winfo_rootx() + root.winfo_width()
        assert app.undo_button.winfo_rooty() + app.undo_button.winfo_height() <= root.winfo_rooty() + root.winfo_height()
    finally:
        app.close()


def test_placeholder_is_not_a_request_and_keyboard_can_prepare_without_saving(tmp_path, tk_parent):
    root = tk.Toplevel(tk_parent)
    app = App(root, make_controller(demo_dir=tmp_path), demo=True)
    try:
        drain(root, app)
        assert not app.input.get("1.0", "end").strip()
        assert app.send_button.cget("state") == "disabled"
        app.input.insert("1.0", "o 102 pagou dia 10")
        root.deiconify()
        root.update()
        app.input.focus_force()
        root.update()
        app.input.event_generate("<Control-Return>")
        drain(root, app)
        assert app.pending
        assert app.input.get("1.0", "end") == "o 102 pagou dia 10\n"
        app.cancel(clear=False)
        app.send_button.focus_force()
        root.update()
        app.send_button.event_generate("<space>")
        drain(root, app)
        assert app.pending
        assert app.controller.service.gateway.writes == []
    finally:
        app.close()
