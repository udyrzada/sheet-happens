"""Demonstração isolada: somente dados inventados, sem Google e sem impressão."""
from __future__ import annotations

import io
import re

from sheet_happens.core.actions import Interpretation
from sheet_happens.core.domain import Snapshot, plain
from sheet_happens.core.errors import UserError


def example_snapshot() -> Snapshot:
    cells = {"B1": "Data início contrato", "C1": "APT.", "D1": "INQUILINO",
             "E1": "VALOR DO ALUGUEL", "F1": "VENCIMENTO", "G1": "LAVANDERIA ($100,00)",
             "H1": "PAG. MÊS\nNOVEMBRO\nDE 2026", "I1": "AVISO DE SAÍDA / ENTRADA"}
    merges, wraps = [], {}
    for i, number in enumerate((101, 102, 201, 202, 203, 204, 301, 302), 1):
        row = i * 2
        cells.update({f"A{row}": i, f"B{row}": 46000, f"C{row}": number,
                      f"D{row}": f"PESSOA FICTÍCIA {i}", f"E{row}": "R$ 1500,00 / Caução R$ 750,00",
                      f"F{row}": "DIA 05", f"G{row}": "NÃO", f"C{row + 1}": "Obs:"})
        wraps[f"D{row}"] = "WRAP"
        merges.append({"startRowIndex": row, "endRowIndex": row + 1,
                       "startColumnIndex": 3, "endColumnIndex": 7 if number == 201 else 9})
    cells.update({"A18": "BELLA", "D18": "ESPAÇO FICTÍCIO", "F18": "DIA 10",
                  "H4": "PAGO\n03/11/2026", "H10": "PAGO\n08/11/2026"})
    wraps["D18"] = "WRAP"
    return Snapshot("demonstracao-ficticia", 1, "Novembro 2026", cells, merges, wraps)


class DemoSheets:
    def __init__(self, snapshot: Snapshot | None = None):
        self.snapshot = snapshot or example_snapshot()
        self.writes = []

    def read(self) -> Snapshot:
        return self.snapshot.clone()

    def write(self, sheet_id, current_title, values, new_title, wraps):
        self.writes.append({"sheet_id": sheet_id, "title": current_title, "values": dict(values),
                            "new_title": new_title, "wraps": dict(wraps)})
        self.snapshot.cells.update(values)
        self.snapshot.wraps.update(wraps)
        self.snapshot.title = new_title

    def export_pdf(self, snapshot: Snapshot) -> bytes:
        from PIL import Image, ImageDraw, ImageFont

        page = Image.new("RGB", (1684, 1190), "white")
        draw = ImageDraw.Draw(page)
        try:
            font = ImageFont.truetype("arial.ttf", 20)
            title_font = ImageFont.truetype("arial.ttf", 34)
        except OSError:
            font = ImageFont.load_default(size=20)
            title_font = ImageFont.load_default(size=34)
        draw.text((60, 45), f"DEMONSTRAÇÃO — {snapshot.title}", font=title_font, fill="#153d32")
        draw.text((60, 100), "Dados fictícios. Nenhuma alteração em planilhas reais.", font=font, fill="#444444")
        x = [60, 220, 650, 850, 1120, 1615]
        for i, text in enumerate(("IMÓVEL", "INQUILINO", "VENCIMENTO", "PAGAMENTO", "OBSERVAÇÃO")):
            draw.text((x[i] + 10, 170), text, font=font, fill="#153d32")
        for i, apt in enumerate(snapshot.apartments()):
            y = 220 + i * 95
            values = [apt.number, str(snapshot.value(f"D{apt.row}")), str(snapshot.value(f"F{apt.row}")),
                      str(snapshot.value(f"H{apt.row}")),
                      str(snapshot.value(f"D{apt.observation_row}")) if apt.observation_row else ""]
            draw.line((60, y - 10, 1620, y - 10), fill="#b8c7c2", width=2)
            for col, text in enumerate(values):
                draw.text((x[col] + 10, y), text[:60], font=font, fill="#202d28")
        output = io.BytesIO()
        page.save(output, "PDF", resolution=144)
        return output.getvalue()


class DemoModel:
    def interpret(self, text: str, listing: dict) -> Interpretation:
        normalized = plain(text)
        if normalized in {"listar", "quem pagou", "listar apartamentos"}:
            return Interpretation(consultar=True)
        if normalized in {"imprimir", "pdf", "ver pdf"}:
            return Interpretation(visualizar_pdf=True)
        if "proximo mes" in normalized:
            month, year = listing["mes"], listing["ano"]
            return Interpretation(acoes=[{"ferramenta": "virar_mes", "argumentos": {
                "mes": month % 12 + 1, "ano": year + (month == 12)}}])
        actions = []
        for part in re.split(r"\s+e\s+(?=(?:o\s+)?\d)", text.strip(), flags=re.I):
            payment = re.fullmatch(r"(?:o\s+|apto\s+)?(\d+)\s+pagou\s+(?:dia\s+)?(\d+(?:/\d+/\d+)?)\.?", part, re.I)
            tenant = re.fullmatch(r"(?:o\s+|apto\s+)?(\d+)\s+agora\s+é\s+(?:da|do)\s+(.+)", part, re.I)
            if payment:
                actions.append({"ferramenta": "registrar_pagamento", "argumentos": {
                    "apartamento": payment[1], "data": payment[2]}})
            elif tenant:
                actions.append({"ferramenta": "trocar_inquilino", "argumentos": {
                    "apartamento": tenant[1], "nome": tenant[2]}})
            else:
                raise UserError('Na demonstração, tente: "o 102 pagou dia 10 e o 203 agora é da Ana Exemplo", '
                                '"próximo mês", "listar" ou "ver PDF". Pedidos livres usam o modelo instalado.')
        return Interpretation(acoes=actions)
