"""Composição visual da janela; as operações permanecem no controlador da interface."""
from __future__ import annotations

import tkinter as tk

import customtkinter as ctk
from PIL import Image

from sheet_happens.paths import assets_dir
from sheet_happens.ui import theme as t


class AppLayout:
    def build_ui(self):
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("green")
        self.root.title("sheet-happens · Atualizar Aluguéis" + (" — Demonstração" if self.demo else ""))
        width = min(1120, self.root.winfo_screenwidth() - 60)
        height = min(850, self.root.winfo_screenheight() - 85)
        self.root.geometry(f"{max(760, width)}x{max(640, height)}")
        self.root.minsize(760, 640)
        self.root.configure(**({"fg_color": t.BG} if isinstance(self.root, ctk.CTk) else {"bg": t.BG}))
        icon_file = assets_dir() / "sheet-happens.ico"
        if icon_file.is_file():
            self.root.iconbitmap(str(icon_file))
        self.icons = {name: t.icon(name) for name in ("apartments", "printer", "undo")}
        self.icons["arrow"] = t.icon("arrow", t.WHITE)
        self.icons["check"] = t.icon("check", t.WHITE)
        self.shell = ctk.CTkFrame(self.root, fg_color="transparent")
        self.shell.pack(fill="both", expand=True, padx=28, pady=22)
        self.shell.columnconfigure(0, weight=1)
        self.shell.rowconfigure(3, weight=1)
        self._build_header()
        self._build_summary()
        self._build_workspace()
        self._build_footer()
        self._compact = False
        self.root.bind("<Configure>", self._layout_changed, add="+")
        self._update_placeholder()

    def _build_header(self):
        header = ctk.CTkFrame(self.shell, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        header.columnconfigure(1, weight=1)
        logo_file = assets_dir() / "sheet-happens.png"
        if logo_file.is_file():
            with Image.open(logo_file) as image:
                self.logo = ctk.CTkImage(light_image=image.copy(), size=(36, 36))
            ctk.CTkLabel(header, text="", image=self.logo, width=36).grid(row=0, column=0, padx=(0, 10))
        t.label(header, "sheet-happens", size=17, bold=True).grid(row=0, column=1, sticky="w")
        self.period_var = tk.StringVar(value="Conectando à planilha…")
        ctk.CTkLabel(header, textvariable=self.period_var, text_color=t.GREEN, fg_color=t.MINT,
                     font=("Segoe UI", 13, "bold"), corner_radius=9, height=32, width=185).grid(row=0, column=2)
        intro = ctk.CTkFrame(self.shell, fg_color="transparent")
        intro.grid(row=1, column=0, sticky="ew", pady=(0, 18))
        intro.columnconfigure(0, weight=1)
        t.label(intro, "Controle de aluguéis", size=29, bold=True).grid(row=0, column=0, sticky="w")
        self.intro_subtitle = t.label(intro, "Sua planilha em dia, uma mensagem de cada vez.", size=14, color=t.MUTED)
        self.intro_subtitle.grid(row=1, column=0, sticky="w", pady=(3, 0))
        if self.demo:
            ctk.CTkLabel(intro, text="DEMONSTRAÇÃO", text_color=t.AMBER, fg_color=t.AMBER_BG,
                         font=("Segoe UI", 11, "bold"), corner_radius=8, width=125, height=28).grid(row=0, column=1)

    def _build_summary(self):
        self.summary_bar = ctk.CTkFrame(self.shell, fg_color="transparent")
        self.summary_bar.grid(row=2, column=0, sticky="ew", pady=(0, 18))
        self.summary_bar.columnconfigure((0, 1, 2), weight=1, uniform="summary")
        self.total_var, self.paid_var, self.open_var = (tk.StringVar(value="—") for _ in range(3))
        for col, (caption, variable, color) in enumerate((("Imóveis cadastrados", self.total_var, t.INK),
                                                         ("Pagos no mês", self.paid_var, t.GREEN),
                                                         ("Em aberto", self.open_var, t.AMBER))):
            card = ctk.CTkFrame(self.summary_bar, fg_color=t.WHITE, border_color=t.LINE, border_width=1, corner_radius=12)
            card.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 6, 0 if col == 2 else 6))
            t.label(card, textvariable=variable, size=26, bold=True, color=color).pack(anchor="w", padx=20, pady=(10, 0))
            t.label(card, caption, size=12, color=t.MUTED).pack(anchor="w", padx=20, pady=(0, 12))

    def _build_workspace(self):
        workspace = ctk.CTkFrame(self.shell, fg_color="transparent")
        workspace.grid(row=3, column=0, sticky="nsew")
        workspace.rowconfigure(0, weight=1)
        workspace.columnconfigure(0, weight=4, uniform="workspace")
        workspace.columnconfigure(1, weight=6, uniform="workspace")
        self.request_card = ctk.CTkFrame(workspace, fg_color=t.WHITE, border_color=t.LINE, border_width=1, corner_radius=16)
        self.request_card.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        self.request_card.columnconfigure(0, weight=1)
        self.request_card.rowconfigure(1, weight=1, minsize=80)
        heading = ctk.CTkFrame(self.request_card, fg_color="transparent")
        heading.grid(row=0, column=0, sticky="ew", padx=22, pady=(20, 0))
        t.label(heading, "ATUALIZAR PLANILHA", size=10, bold=True, color=t.GREEN).pack(anchor="w")
        t.label(heading, "Escreva seu pedido", size=21, bold=True).pack(anchor="w", pady=(3, 3))
        config = getattr(self.controller.model, "config", None)
        self.request_hint = ("Escreva naturalmente, do seu jeito." if config and config.gemini_test_mode else
                             "Use aspas nos nomes e observações." if config else "Experimente com dados fictícios.")
        t.label(heading, self.request_hint, size=12, color=t.MUTED, wraplength=300, justify="left").pack(anchor="w")
        self.input_frame = ctk.CTkFrame(self.request_card, fg_color=t.FIELD, border_width=1, border_color=t.LINE, corner_radius=11)
        self.input_frame.grid(row=1, column=0, sticky="nsew", padx=22, pady=(18, 10))
        self.input_frame.rowconfigure(0, weight=1)
        self.input_frame.columnconfigure(0, weight=1)
        self.input = tk.Text(self.input_frame, height=5, width=1, font=("Segoe UI", 14), wrap="word",
                             relief="flat", borderwidth=0, highlightthickness=0, bg=t.FIELD, fg=t.INK,
                             insertbackground=t.GREEN, selectbackground=t.MINT, selectforeground=t.INK,
                             undo=True, spacing1=2, spacing3=3)
        self.input.grid(row=0, column=0, sticky="nsew", padx=(14, 0), pady=14)
        scroll = ctk.CTkScrollbar(self.input_frame, command=self.input.yview, width=10, fg_color=t.FIELD,
                                  button_color="#CAD8CE", button_hover_color="#9BB3A2")
        scroll.grid(row=0, column=1, sticky="ns", padx=(3, 5), pady=14)
        self.input.configure(yscrollcommand=scroll.set)
        self.placeholder = tk.Label(self.input_frame, text="Ex.: O 102 pagou dia 10.\n\nOu conte o que você quer mudar…",
                                    font=("Segoe UI", 12), fg="#829187", bg=t.FIELD, anchor="nw", justify="left", wraplength=250)
        self.placeholder.bind("<Button-1>", lambda event: self.input.focus_set())
        self.input_frame.bind("<Configure>", lambda event: self.placeholder.configure(wraplength=max(120, event.width - 42)))
        self.input.bind("<FocusIn>", self._input_focus)
        self.input.bind("<FocusOut>", self._input_blur)
        self.input.bind("<Tab>", lambda event: self._move_focus(1))
        self.input.bind("<Shift-Tab>", lambda event: self._move_focus(-1))
        t.label(self.request_card, "Você confere tudo antes de salvar.", size=12, color=t.MUTED,
                wraplength=300, justify="left").grid(row=2, column=0, sticky="w", padx=22, pady=(0, 14))
        self.send_button = t.button(self.request_card, "Conferir pedido", self.send, primary=True, image=self.icons["arrow"])
        self.send_button.configure(compound="right")
        self.send_button.grid(row=3, column=0, sticky="ew", padx=22)
        t.label(self.request_card, "Ctrl + Enter para conferir", size=11, color=t.MUTED,
                anchor="center").grid(row=4, column=0, pady=(6, 18))
        self._build_result(workspace)

    def _build_result(self, workspace):
        card = ctk.CTkFrame(workspace, fg_color=t.WHITE, border_color=t.LINE, border_width=1, corner_radius=16)
        card.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        card.columnconfigure(0, weight=1)
        card.rowconfigure(1, weight=1)
        heading = ctk.CTkFrame(card, fg_color="transparent")
        heading.grid(row=0, column=0, sticky="ew", padx=22, pady=(20, 10))
        heading.columnconfigure(0, weight=1)
        self.result_title = t.label(heading, "Seus apartamentos", size=21, bold=True)
        self.result_title.grid(row=0, column=0, sticky="w")
        self.result_badge = ctk.CTkLabel(heading, text="Consultando", font=("Segoe UI", 11, "bold"),
                                        text_color=t.GREEN, fg_color=t.MINT, corner_radius=7, width=90, height=26)
        self.result_badge.grid(row=0, column=1, padx=(8, 0))
        self.result_subtitle = t.label(heading, "Carregando os dados da planilha…", size=12, color=t.MUTED)
        self.result_subtitle.grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))
        body = ctk.CTkFrame(card, fg_color="transparent")
        body.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 14))
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)
        self.result_frame = ctk.CTkFrame(body, fg_color="transparent")
        self.result_frame.grid(row=0, column=0, sticky="nsew")
        self.result_frame.rowconfigure(0, weight=1)
        self.result_frame.columnconfigure(0, weight=1)
        self.result = tk.Text(self.result_frame, width=1, height=3, font=("Segoe UI", 13), wrap="word", state="disabled",
                              bg=t.WHITE, fg=t.INK, relief="flat", highlightthickness=0, padx=6, pady=8,
                              selectbackground=t.MINT, selectforeground=t.INK, spacing1=3, spacing3=5)
        self.result.grid(row=0, column=0, sticky="nsew")
        self.result.tag_configure("heading", font=("Segoe UI Semibold", 13), foreground=t.GREEN)
        scrollbar = ctk.CTkScrollbar(self.result_frame, command=self.result.yview, width=10,
                                     button_color="#CAD8CE", button_hover_color="#9BB3A2")
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.result.configure(yscrollcommand=scrollbar.set)
        self.list_view = ctk.CTkScrollableFrame(body, fg_color=t.WHITE, corner_radius=0,
                                               scrollbar_button_color="#CAD8CE", scrollbar_button_hover_color="#9BB3A2")
        self.list_view.columnconfigure(0, weight=1)
        self.confirm_frame = ctk.CTkFrame(card, fg_color=t.MINT, corner_radius=11)
        self.confirm_frame.columnconfigure(0, weight=1)
        self.reset_checked = tk.BooleanVar(value=False)
        self.reset_box = ctk.CTkCheckBox(self.confirm_frame, text="Confirmo apagar os pagamentos\nlistados e virar o mês",
                                        font=("Segoe UI", 13), text_color=t.INK, fg_color=t.GREEN, hover_color=t.HOVER,
                                        border_color="#91A999", border_width=2, checkbox_width=20, checkbox_height=20,
                                        variable=self.reset_checked, command=self._button_states)
        self.confirm_buttons = ctk.CTkFrame(self.confirm_frame, fg_color="transparent")
        self.confirm_buttons.grid(row=1, column=0, sticky="ew", padx=14, pady=14)
        self.confirm_buttons.columnconfigure(0, weight=1)
        self.confirm_button = t.button(self.confirm_buttons, "Confirmar e salvar", self.confirm, primary=True, image=self.icons["check"])
        self.confirm_button.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.cancel_button = t.button(self.confirm_buttons, "Cancelar", self.cancel, width=95)
        self.cancel_button.grid(row=0, column=1)

    def _build_footer(self):
        status_bar = ctk.CTkFrame(self.shell, fg_color="transparent")
        status_bar.grid(row=4, column=0, sticky="ew", pady=(10, 10))
        status_bar.columnconfigure(0, weight=1)
        self.status = tk.StringVar(value="Consultando a planilha…")
        t.label(status_bar, textvariable=self.status, size=12, color=t.MUTED).grid(row=0, column=0, sticky="w")
        self.progress = ctk.CTkProgressBar(status_bar, mode="indeterminate", height=3, width=110,
                                          fg_color=t.LINE, progress_color=t.GREEN, indeterminate_speed=1.2)
        footer = ctk.CTkFrame(self.shell, fg_color="transparent")
        footer.grid(row=5, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)
        self.list_button = t.button(footer, "Ver apartamentos", self.show_list, image=self.icons["apartments"], width=175)
        self.list_button.grid(row=0, column=0, sticky="w")
        self.pdf_button = t.button(footer, "Prévia para imprimir", self.generate_pdf, image=self.icons["printer"], width=190)
        self.pdf_button.grid(row=0, column=1, padx=(10, 10))
        self.undo_button = t.button(footer, "Desfazer última alteração", self.undo, image=self.icons["undo"], width=215)
        self.undo_button.grid(row=0, column=2)
        self.controls = [self.send_button, self.list_button, self.pdf_button, self.undo_button, self.cancel_button]

    def _layout_changed(self, event):
        if event.widget != self.root or self.closed:
            return
        compact = self.root.winfo_height() < 750
        if compact != self._compact:
            self._compact = compact
            if compact:
                self.summary_bar.grid_remove()
                self.intro_subtitle.grid_remove()
            else:
                self.summary_bar.grid()
                self.intro_subtitle.grid()

    def _input_focus(self, event=None):
        self.input_frame.configure(border_color=t.GREEN)
        self.placeholder.place_forget()

    def _input_blur(self, event=None):
        self.input_frame.configure(border_color=t.LINE)
        self._update_placeholder()

    def _update_placeholder(self):
        if not self.input.get("1.0", "end").strip() and self.root.focus_get() != self.input:
            self.placeholder.place(x=14, y=14)
        else:
            self.placeholder.place_forget()

    def _move_focus(self, direction):
        (self.input.tk_focusNext() if direction == 1 else self.input.tk_focusPrev()).focus_set()
        return "break"

    def _result_heading(self, title, subtitle, badge, *, warning=False, error=False):
        self.result_title.configure(text=title)
        self.result_subtitle.configure(text=subtitle)
        self.result_badge.configure(text=badge, text_color=t.RED if error else t.AMBER if warning else t.GREEN,
                                     fg_color=t.RED_BG if error else t.AMBER_BG if warning else t.MINT)

    def _overview(self, listing):
        self.period_var.set(listing["aba"])
        total = len(listing["apartamentos"])
        paid = sum(bool(a["pago"]) for a in listing["apartamentos"])
        self.total_var.set(str(total))
        self.paid_var.set(str(paid))
        self.open_var.set(str(total - paid))

    def _apartment_rows(self, listing):
        self.result_frame.grid_remove()
        for child in self.list_view.winfo_children():
            child.destroy()
        self.list_view.grid(row=0, column=0, sticky="nsew")
        for i, apt in enumerate(listing["apartamentos"]):
            row = ctk.CTkFrame(self.list_view, fg_color="transparent", corner_radius=0)
            row.grid(row=i * 2, column=0, sticky="ew", pady=10)
            row.columnconfigure(1, weight=1)
            ctk.CTkLabel(row, text=apt["apartamento"], width=54, height=40, corner_radius=9,
                         font=("Segoe UI", 13, "bold"), fg_color=t.MINT, text_color=t.GREEN).grid(row=0, column=0, padx=(0, 12))
            details = ctk.CTkFrame(row, fg_color="transparent")
            details.grid(row=0, column=1, sticky="ew")
            details.columnconfigure(0, weight=1)
            name = t.label(details, apt["inquilino"] or "Sem inquilino", size=14, bold=True, width=1, wraplength=220, justify="left")
            name.grid(row=0, column=0, sticky="ew")
            details.bind("<Configure>", lambda event, name=name: name.configure(wraplength=max(85, event.width)))
            t.label(details, f'Vencimento: {apt["vencimento"] or "não informado"}', size=11, color=t.MUTED).grid(row=1, column=0, sticky="w")
            paid = bool(apt["pago"])
            payment = str(apt["pagamento"]).splitlines()
            status = "Pago" + ("\n" + payment[-1] if len(payment) > 1 else "") if paid else "Em aberto"
            ctk.CTkLabel(row, text=status, width=90, height=36, corner_radius=8, font=("Segoe UI", 11),
                         fg_color=t.MINT if paid else t.AMBER_BG, text_color=t.GREEN if paid else t.AMBER).grid(row=0, column=2, padx=(10, 0))
            if i < len(listing["apartamentos"]) - 1:
                ctk.CTkFrame(self.list_view, fg_color=t.LINE, height=1).grid(row=i * 2 + 1, column=0, sticky="ew")
