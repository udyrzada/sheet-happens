from __future__ import annotations

import asyncio
import queue
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from tkinter import messagebox

import customtkinter as ctk
from PIL import ImageTk

from sheet_happens.core.errors import UserError
from sheet_happens.logging_setup import log_failure
from sheet_happens.ui import theme as t
from sheet_happens.ui.layout import AppLayout
from sheet_happens.ui.preview import render_pdf


def listing_text(listing: dict) -> str:
    lines = [f'Aba: {listing["aba"]}', ""]
    if listing["recuperacao_pendente"]:
        lines += ["Uma gravação anterior foi interrompida. Use Desfazer para recuperar os valores.", ""]
    for apt in listing["apartamentos"]:
        status = str(apt["pagamento"]).replace("\n", " — ") or "Ainda não pagou"
        lines.append(f'{apt["apartamento"]} · {apt["inquilino"]}\n{status} · Vencimento: {apt["vencimento"]}\n')
    return "\n".join(lines)


class App(AppLayout):
    def __init__(self, root: tk.Tk, controller, *, demo: bool = False):
        self.root, self.controller, self.demo = root, controller, demo
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sheet_happens")
        self.events = queue.Queue()
        self.pending, self.pdf_path, self.preview_window = None, None, None
        self.saved_notice = False
        self.busy = False
        self.closed = False
        self.build_ui()
        self.input.bind("<<Modified>>", self._edited)
        self.input.bind("<Control-Return>", self._send_shortcut)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self._poll_id = self.root.after(100, self._poll)
        self.show_list()

    def _send_shortcut(self, event=None):
        self.send()
        return "break"

    def _text(self, value: str):
        self.list_view.grid_remove()
        self.result_frame.grid()
        self.result.configure(state="normal")
        self.result.delete("1.0", "end")
        self.result.insert("1.0", value)
        for number, line in enumerate(value.splitlines(), 1):
            if line.startswith(("Imóvel ", "Mudar para ", "APAGAR ", "Desfazer ")):
                self.result.tag_add("heading", f"{number}.0", f"{number}.end")
        self.result.configure(state="disabled")

    def _button_states(self):
        self.input.configure(state="disabled" if self.busy else "normal")
        for button in self.controls:
            button.configure(state="disabled" if self.busy else "normal")
            tk.Frame.configure(button, takefocus=int(not self.busy))
        send_enabled = not self.busy and bool(self.input.get("1.0", "end").strip())
        self.send_button.configure(state="normal" if send_enabled else "disabled",
                                    fg_color=t.GREEN if send_enabled else "#E3EBE5")
        tk.Frame.configure(self.send_button, takefocus=int(send_enabled))
        self.reset_box.configure(state="disabled" if self.busy else "normal")
        enabled = bool(self.pending) and not self.busy
        if enabled and self.pending["apaga_pagamentos_do_mes"]:
            enabled = self.reset_checked.get()
        self.confirm_button.configure(state="normal" if enabled else "disabled", fg_color=t.GREEN if enabled else "#D7E4D9")
        tk.Frame.configure(self.confirm_button, takefocus=int(enabled))
        if hasattr(self, "preview_print") and self.preview_print.winfo_exists():
            can_print = bool(self.pdf_path and not self.busy and not self.demo)
            self.preview_print.configure(state="normal" if can_print else "disabled", fg_color=t.GREEN if can_print else "#D7E4D9")
            tk.Frame.configure(self.preview_print, takefocus=int(can_print))

    def _run(self, operation, on_success, status="Aguarde…"):
        if self.busy:
            return
        self.busy = True
        self.status.set(status)
        self.progress.grid(row=0, column=1, padx=(20, 0))
        self.progress.start()
        self._button_states()

        def worker():
            try:
                value = operation()
                if asyncio.iscoroutine(value):
                    value = asyncio.run(value)
                self.events.put((on_success, value, None))
            except Exception as exc:
                log_failure(exc)
                self.events.put((on_success, None, exc))

        self.executor.submit(worker)

    def _poll(self):
        if self.closed:
            return
        try:
            callback, value, error = self.events.get_nowait()
            self.busy = False
            self.progress.stop()
            self.progress.grid_remove()
            self.status.set("Pronto")
            if error:
                self.cancel(clear=False)
                message = str(error) if isinstance(error, UserError) else "Não foi possível concluir. Peça ajuda a quem instalou."
                if self.saved_notice:
                    message = "As alterações já foram salvas.\n\n" + message + "\n\nUse Prévia para imprimir para tentar de novo."
                self._result_heading("Confira a mensagem", "Você pode ajustar o pedido e tentar novamente.", "Atenção", error=True)
                self._text(message)
                self.status.set("Confira a mensagem abaixo")
            else:
                callback(value)
            self._button_states()
        except queue.Empty:
            pass
        self._poll_id = self.root.after(100, self._poll)

    def _edited(self, event=None):
        if self.input.edit_modified():
            if self.pending and not self.busy:
                self.cancel(clear=False)
                self._result_heading("Pedido alterado", "Prepare outra prévia para conferir as mudanças.", "Revisar", warning=True)
                self._text("Seu pedido mudou. Clique em Conferir pedido para preparar uma nova prévia.")
                self.status.set("Pedido alterado. Confira novamente antes de salvar.")
            self.input.edit_modified(False)
            self._update_placeholder()
            self._button_states()

    def _invalidate_pdf(self):
        self.pdf_path = None
        if self.preview_window and self.preview_window.winfo_exists():
            self.preview_window.destroy()
        self.preview_window = None

    def cancel(self, *, clear=True):
        self.pending = None
        self.reset_checked.set(False)
        self.confirm_frame.grid_remove()
        if clear:
            self._result_heading("Pedido cancelado", "Você pode escrever outro pedido quando quiser.", "Cancelado")
            self._text("Pedido cancelado. Nenhuma alteração foi gravada.")
        self._button_states()

    def send(self):
        if self.busy:
            return
        text = self.input.get("1.0", "end").strip()
        if not text:
            self._result_heading("Escreva seu pedido", "Informe o imóvel e o que deseja atualizar.", "Seu pedido")
            self._text("Escreva o apartamento e o que deseja mudar.")
            self.input.focus_set()
            return
        self.cancel(clear=False)
        self.saved_notice = False
        self._invalidate_pdf()
        self._result_heading("Conferindo pedido", "Preparando uma prévia das alterações…", "Aguarde")
        self._text("Estamos organizando as mudanças para você conferir.")
        self._run(lambda: self.controller.interpret(text), self._interpreted, "Entendendo seu pedido…")

    def _interpreted(self, result):
        if result["tipo"] == "plano":
            self._show_plan(result["plano"])
        elif result["tipo"] == "pdf":
            self._render(result["pdf"])
        else:
            self._show_listing(result["consulta"])

    def _show_plan(self, plan):
        self.pending = plan
        self.reset_checked.set(False)
        self._result_heading("Confira as alterações", "Nada foi salvo ainda. Revise os dados abaixo.", "Não salvo", warning=True)
        self._text(plan["resumo"])
        self.confirm_button.configure(text="Confirmar desfazer" if plan.get("desfazer") else "Confirmar e salvar")
        if plan["apaga_pagamentos_do_mes"]:
            self.reset_box.grid(row=0, column=0, sticky="w", padx=14, pady=(14, 0))
        else:
            self.reset_box.grid_remove()
        self.confirm_frame.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 16))
        self.status.set("Confira as alterações")
        self._button_states()

    def confirm(self):
        if not self.pending or self.busy:
            return
        token, reset = self.pending["token"], self.reset_checked.get()
        self._invalidate_pdf()
        self._run(lambda: self.controller.confirm(token, reset), self._saved, "Salvando e conferindo…")

    def _saved(self, result):
        self.cancel(clear=False)
        self.saved_notice = True
        self._result_heading("Alterações salvas", "Os dados foram gravados e conferidos na planilha.", "Salvo")
        self._text(result["mensagem"] + "\n\n" + result["resumo"])
        self.status.set("Salvo. Gerando prévia…")
        self.generate_pdf(saved_message=result["mensagem"])

    def show_list(self):
        self.saved_notice = False
        self.cancel(clear=False)
        self._run(lambda: self.controller.call("listar_apartamentos"),
                  self._show_listing, "Consultando a planilha…")

    def _show_listing(self, listing):
        self._overview(listing)
        self._result_heading("Seus apartamentos", f'{len(listing["apartamentos"])} imóveis · acompanhe os pagamentos do mês.', "Atualizado")
        self._text(listing_text(listing))
        if listing["recuperacao_pendente"]:
            self._result_heading("Recuperação pendente", "Use Desfazer última alteração para recuperar os dados.", "Atenção", error=True)
        else:
            self._apartment_rows(listing)

    def undo(self):
        self.saved_notice = False
        self.cancel(clear=False)
        self._invalidate_pdf()
        self._run(lambda: self.controller.call("preparar_desfazer"), self._show_plan, "Preparando para desfazer…")

    def generate_pdf(self, *, saved_message=None):
        self.cancel(clear=False)
        self._invalidate_pdf()
        if saved_message:
            self._text(saved_message + "\n\nGerando a prévia. Se falhar, a alteração continua salva; "
                       "clique em Prévia para imprimir para tentar novamente.")
        async def generate():
            listing = await self.controller.call("listar_apartamentos")
            result = await self.controller.call("gerar_pdf")
            return {**result, "consulta": listing}

        self._run(generate, self._render, "Gerando PDF…")

    def _render(self, result):
        if "consulta" in result:
            self._overview(result["consulta"])
        path = result["caminho_pdf"]
        width = min(1020, self.root.winfo_screenwidth() - 110)
        self._run(lambda: (path, render_pdf(path, width)), self._show_pdf, "Abrindo a prévia…")

    def _show_pdf(self, payload):
        path, images = payload
        self._invalidate_pdf()
        self.pdf_path = path
        window = ctk.CTkToplevel(self.root)
        self.preview_window = window
        window.title("Confira antes de imprimir")
        window.configure(fg_color=t.BG)
        window.geometry(f"{min(1100, self.root.winfo_screenwidth() - 60)}x"
                        f"{min(800, self.root.winfo_screenheight() - 90)}")
        window.minsize(700, 500)
        toolbar = ctk.CTkFrame(window, fg_color=t.WHITE, corner_radius=0)
        toolbar.pack(fill="x")
        heading = ctk.CTkFrame(toolbar, fg_color="transparent")
        heading.pack(side="left", padx=24, pady=16)
        t.label(heading, "Prévia de impressão", size=20, bold=True).pack(anchor="w")
        pages = f"{len(images)} página" + ("s" if len(images) != 1 else "")
        t.label(heading, f"{pages} · A4 paisagem", size=12, color=t.MUTED).pack(anchor="w")
        self.preview_print = t.button(toolbar, "Imprimir", self.print_pdf, primary=True,
                                      image=t.icon("printer", t.WHITE), width=145)
        self.preview_print.pack(side="right", padx=(10, 24), pady=16)
        t.button(toolbar, "Fechar prévia", self._invalidate_pdf, width=135).pack(side="right", pady=16)
        footer = ctk.CTkFrame(window, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=24, pady=12)
        notice = ("Demonstração: a impressão está desativada." if self.demo else
                  "Confira os dados. A impressão começa somente ao clicar em Imprimir.")
        t.label(footer, notice, size=12, color=t.MUTED).pack(anchor="w")
        document_frame = ctk.CTkFrame(window, fg_color="#E5EBE6", corner_radius=0)
        document_frame.pack(fill="both", expand=True)
        document_frame.rowconfigure(0, weight=1)
        document_frame.columnconfigure(0, weight=1)
        canvas = tk.Canvas(document_frame, bg="#E5EBE6", highlightthickness=0)
        scroll = ctk.CTkScrollbar(document_frame, orientation="vertical", command=canvas.yview,
                                  button_color="#B6C6BA", button_hover_color="#92AA99")
        horizontal = ctk.CTkScrollbar(document_frame, orientation="horizontal", command=canvas.xview,
                                      button_color="#B6C6BA", button_hover_color="#92AA99")
        canvas.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        window.images = [ImageTk.PhotoImage(img, master=window) for img in images]
        items = [(canvas.create_rectangle(0, 0, 1, 1, fill="#C9D4CB", outline=""),
                  canvas.create_image(0, 0, image=img, anchor="nw"), img) for img in window.images]
        document_width = max(img.width() for img in window.images)

        def arrange(event=None):
            viewport = max(canvas.winfo_width(), document_width + 48)
            y = 24
            for shadow, item, img in items:
                x = (viewport - img.width()) / 2
                canvas.coords(shadow, x - 1, y - 1, x + img.width() + 2, y + img.height() + 3)
                canvas.coords(item, x, y)
                y += img.height() + 24
            canvas.configure(scrollregion=(0, 0, viewport, y))

        canvas.bind("<Configure>", arrange)
        canvas.bind("<MouseWheel>", lambda event: canvas.yview_scroll(-int(event.delta / 120), "units"))
        window.protocol("WM_DELETE_WINDOW", self._invalidate_pdf)
        arrange()
        self._result_heading("Documento pronto", "A prévia está aberta para você conferir.", "PDF pronto")
        self._text("Confira os dados na janela do documento e clique em Imprimir."
                   + ("\n\nNa demonstração, a impressão fica desativada." if self.demo else ""))
        self.status.set("PDF pronto para conferir")
        self._button_states()

    def print_pdf(self):
        if not self.pdf_path or self.busy or self.demo:
            return
        self._run(lambda: self.controller.print_from_ui(self.pdf_path),
                  lambda value: self._text(value["mensagem"]), "Enviando à impressora…")

    def close(self):
        if self.busy:
            messagebox.showinfo("Aguarde", "Aguarde a operação terminar antes de fechar.", parent=self.root)
            return
        self.closed = True
        self.root.after_cancel(self._poll_id)
        self.progress.stop()
        self.executor.shutdown(wait=True, cancel_futures=True)
        self.root.destroy()
