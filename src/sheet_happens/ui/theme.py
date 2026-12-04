"""Cores e pequenos ícones vetoriais da interface, sem arquivos externos."""
from __future__ import annotations

import tkinter as tk

import customtkinter as ctk
from PIL import Image, ImageDraw

BG = "#F3F6F3"
WHITE = "#FFFFFF"
INK = "#20372D"
MUTED = "#687B70"
LINE = "#DEE7DF"
GREEN = "#24634C"
HOVER = "#194D3A"
MINT = "#EAF3EC"
FIELD = "#F8FAF8"
AMBER = "#93611A"
AMBER_BG = "#FFF4DF"
RED = "#A6453D"
RED_BG = "#FCEEEB"


def icon(name: str, color: str = GREEN, size: int = 19) -> ctk.CTkImage:
    scale = 4
    image = Image.new("RGBA", (24 * scale, 24 * scale))
    draw = ImageDraw.Draw(image)

    def line(points):
        draw.line([(x * scale, y * scale) for x, y in points], fill=color, width=2 * scale, joint="curve")

    def box(bounds):
        draw.rounded_rectangle(tuple(v * scale for v in bounds), radius=scale, outline=color, width=2 * scale)

    if name == "arrow":
        line([(4, 12), (20, 12)])
        line([(14, 6), (20, 12), (14, 18)])
    elif name == "check":
        line([(5, 12), (10, 17), (20, 6)])
    elif name == "apartments":
        box((5, 3, 19, 21))
        for x in (9, 15):
            for y in (7, 11, 15):
                line([(x - 1, y), (x + 1, y)])
        line([(10, 21), (10, 18), (14, 18), (14, 21)])
    elif name == "printer":
        box((4, 8, 20, 17))
        line([(7, 8), (7, 3), (17, 3), (17, 8)])
        box((7, 14, 17, 21))
        line([(16, 11), (17, 11)])
    elif name == "undo":
        draw.arc((5 * scale, 5 * scale, 21 * scale, 21 * scale), 210, 495, fill=color, width=2 * scale)
        line([(4, 4), (4, 11), (11, 11)])
    return ctk.CTkImage(light_image=image, dark_image=image, size=(size, size))


def label(parent, text="", *, size=14, bold=False, color=INK, anchor="w", **kwargs):
    return ctk.CTkLabel(parent, text=text, font=("Segoe UI", size, "bold" if bold else "normal"),
                        text_color=color, anchor=anchor, **kwargs)


def button(parent, text, command, *, primary=False, image=None, width=160):
    widget = ctk.CTkButton(parent, text=text, command=command, image=image, width=width, height=44,
                           corner_radius=10, border_width=1, font=("Segoe UI", 14, "bold" if primary else "normal"),
                           fg_color=GREEN if primary else WHITE, hover_color=HOVER if primary else MINT,
                           border_color=GREEN if primary else LINE,
                           text_color=WHITE if primary else INK, text_color_disabled=MUTED)
    tk.Frame.configure(widget, takefocus=1)

    def activate(event):
        widget.invoke()
        return "break"

    handlers = {
        "<Return>": activate,
        "<space>": activate,
        "<FocusIn>": lambda event: widget.configure(border_color=GREEN, border_width=2),
        "<FocusOut>": lambda event: widget.configure(border_color=GREEN if primary else LINE, border_width=1),
    }
    for sequence, callback in handlers.items():
        tk.Frame.bind(widget, sequence, callback, add="+")
        widget.bind(sequence, callback)
    return widget
