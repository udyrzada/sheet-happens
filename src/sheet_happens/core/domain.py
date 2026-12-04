from __future__ import annotations

import copy
import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sheet_happens.core.errors import AmbiguousApartment, UserError

MONTHS = ("", "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto",
          "Setembro", "Outubro", "Novembro", "Dezembro")
ORDINALS = {"primeiro": 1, "segundo": 2, "terceiro": 3, "quarto": 4, "quinto": 5,
            "sexto": 6, "setimo": 7, "oitavo": 8, "nono": 9, "decimo": 10}
FIELDS = {"valor_aluguel": "E", "vencimento": "F", "lavanderia": "G", "aviso": "I", "observacao": "D"}


def plain(value: Any) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(value).lower())
                   if unicodedata.category(c) != "Mn").strip()


def month_number(value: str | int) -> int:
    normalized = plain(value)
    if normalized.isdigit() and 1 <= int(normalized) <= 12:
        return int(normalized)
    for i, name in enumerate(MONTHS[1:], 1):
        if normalized == plain(name):
            return i
    raise UserError("Informe um mês de janeiro a dezembro.")


def parse_period(header: Any) -> tuple[int, int]:
    text = plain(header)
    found = [i for i in range(1, 13) if re.search(rf"\b{plain(MONTHS[i])}\b", text)]
    years = re.findall(r"\b(20\d{2}|21\d{2})\b", text)
    if len(found) != 1 or len(years) != 1:
        raise UserError("Não consegui identificar o mês e o ano em H1. Peça para conferir o cabeçalho.")
    return found[0], int(years[0])


def parse_date(value: str | int, month: int, year: int, *, full: bool = False) -> date:
    text = plain(value)
    if text.startswith("dia "):
        text = text[4:].strip()
    try:
        if text.isdigit() and not full:
            return date(year, month, int(text))
        if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", text):
            d, m, y = (int(x) for x in text.split("/"))
            return date(y, m, d)
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return date.fromisoformat(text)
    except ValueError as exc:
        raise UserError(f'A data "{value}" não existe. Confira o dia, o mês e o ano.') from exc
    raise UserError("Informe uma data como 10/11/2026" + ("." if full else " ou apenas o dia, como 10."))


def serial_date(value: date) -> int:
    return (value - date(1899, 12, 30)).days


@dataclass
class Apartment:
    number: str
    counter: str
    row: int
    observation_row: int | None


@dataclass
class Snapshot:
    spreadsheet_id: str
    sheet_id: int
    title: str
    cells: dict[str, Any]
    merges: list[dict] = field(default_factory=list)
    wraps: dict[str, str | None] = field(default_factory=dict)
    formulas: set[str] = field(default_factory=set)
    other_titles: list[str] = field(default_factory=list)

    def clone(self) -> Snapshot:
        return copy.deepcopy(self)

    def value(self, cell: str) -> Any:
        return self.cells.get(cell, "")

    @property
    def period(self) -> tuple[int, int]:
        return parse_period(self.value("H1"))

    def apartments(self) -> list[Apartment]:
        if "apt" not in plain(self.value("C1")) or "inquilino" not in plain(self.value("D1")):
            raise UserError("Esta aba não tem os cabeçalhos de apartamentos esperados. Confira a aba configurada.")
        _ = self.period  # Valida o cabeçalho antes de localizar imóveis.
        max_row = max((int(re.search(r"\d+", c)[0]) for c in self.cells), default=1)
        found, seen = [], set()
        for row in range(2, max_row + 1):
            v = self.value(f"C{row}")
            text = str(int(v)) if isinstance(v, (int, float)) and float(v).is_integer() else str(v).strip()
            is_bella = plain(self.value(f"A{row}")) == "bella" and not text
            if not (text.isdigit() or is_bella):
                continue
            number = "BELLA" if is_bella else text
            if number in seen:
                raise UserError(f"O imóvel {number} aparece duas vezes. Confira a coluna C antes de continuar.")
            seen.add(number)
            obs = row + 1 if plain(self.value(f"C{row + 1}")).rstrip(":").strip() == "obs" else None
            raw_counter = self.value(f"A{row}")
            counter = (str(int(raw_counter)) if isinstance(raw_counter, (int, float))
                       and float(raw_counter).is_integer() else str(raw_counter))
            found.append(Apartment(number, counter, row, obs))
        if not found:
            raise UserError("Não encontrei apartamentos nesta aba.")
        return found

    def resolve(self, reference: str | int) -> Apartment:
        apartments = self.apartments()
        text = plain(reference)
        text = re.sub(r"^(?:apartamento|apto\.?|apt\.?)\s*", "", text)
        exact = [a for a in apartments if plain(a.number) == text]
        if exact:
            return exact[0]
        ordinal = re.sub(r"^(?:o|a)\s+", "", text)
        counter = ORDINALS.get(ordinal)
        if counter is None and re.fullmatch(r"\d+[ºª°]", ordinal):
            counter = int(ordinal[:-1])
        if counter is not None:
            match = [a for a in apartments if plain(a.counter) == str(counter)]
            if len(match) == 1:
                return match[0]
        if text.isdigit():
            options = list(dict.fromkeys(a.number for a in apartments
                                        if a.number.startswith(text) or a.counter == text))
            if options:
                raise AmbiguousApartment(str(reference), options)
        raise UserError(f'Não encontrei o apartamento "{reference}". Disponíveis: '
                        + ", ".join(a.number for a in apartments) + ".")

    def anchor(self, cell: str) -> str:
        m = re.fullmatch(r"([A-I])(\d+)", cell)
        if not m:
            raise UserError("Endereço de célula inválido.")
        col, row = ord(m[1]) - 65, int(m[2]) - 1
        for merge in self.merges:
            if (merge["startRowIndex"] <= row < merge["endRowIndex"] and
                    merge["startColumnIndex"] <= col < merge["endColumnIndex"]):
                return f'{chr(65 + merge["startColumnIndex"])}{merge["startRowIndex"] + 1}'
        return cell

    def put(self, cell: str, value: Any) -> None:
        if self.anchor(cell) != cell:
            raise UserError("A célula está mesclada com outro campo. Peça para conferir a estrutura da aba.")
        if cell in self.formulas:
            raise UserError(f"O campo {cell} contém uma fórmula. Peça para conferir a planilha antes de alterar.")
        self.cells[cell] = value

    def structure(self) -> list[list]:
        return [[a.number, a.counter, a.row, a.observation_row] for a in self.apartments()]

    def fingerprint(self) -> str:
        payload = {"id": self.spreadsheet_id, "sheet": self.sheet_id, "title": self.title,
                   "cells": {k: v for k, v in self.cells.items() if v != ""}, "merges": self.merges,
                   "wraps": self.wraps, "formulas": sorted(self.formulas), "other_titles": self.other_titles}
        return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def apply_action(snapshot: Snapshot, tool: str, args: dict) -> str:
    """Valida e simula em memória. Nenhum acesso remoto aqui."""
    month, year = snapshot.period
    if tool == "virar_mes":
        m = month_number(args["mes"])
        y = args["ano"]
        if isinstance(y, bool) or not isinstance(y, int) or not 2000 <= y <= 2199:
            raise UserError("Informe o ano com quatro números, entre 2000 e 2199.")
        new_title = f"{MONTHS[m]} {y}"
        if new_title == snapshot.title and (month, year) == (m, y):
            raise UserError("A planilha já está nesse mês. Os pagamentos foram preservados.")
        if new_title in snapshot.other_titles:
            raise UserError(f'Já existe uma aba chamada "{new_title}". Nenhum pagamento será apagado.')
        payments = []
        for apt in snapshot.apartments():
            current = snapshot.value(f"H{apt.row}")
            if current != "":
                payments.append(f"{apt.number}: {str(current).replace(chr(10), ' — ')}")
            snapshot.put(f"H{apt.row}", "")
        snapshot.put("H1", f"PAG. MÊS\n{MONTHS[m].upper()}\nDE {y}")
        snapshot.title = new_title
        return (f"Mudar para {new_title} e renomear a aba.\n"
                + ("APAGAR estes pagamentos:\n" + "\n".join(payments) if payments else "Nenhum pagamento preenchido para apagar."))
    apt = snapshot.resolve(args["apartamento"])
    row, label = apt.row, f"Imóvel {apt.number}"
    if tool == "registrar_pagamento":
        dt = parse_date(args["data"], month, year)
        snapshot.put(f"H{row}", "PAGO\n" + dt.strftime("%d/%m/%Y"))
        return f"{label}: registrar pagamento em {dt:%d/%m/%Y}."
    if tool == "limpar_pagamento":
        previous = str(snapshot.value(f"H{row}")).replace("\n", " — ") or "vazio"
        snapshot.put(f"H{row}", "")
        return f"{label}: apagar pagamento atual ({previous})."
    if tool == "trocar_inquilino":
        name = " ".join(args["nome"].split()).upper()
        if not name or len(name) > 200:
            raise UserError("Informe o nome do novo inquilino, com até 200 caracteres.")
        snapshot.put(f"D{row}", name)
        # Alteração de formato estritamente limitada ao wrap do nome solicitado.
        snapshot.wraps[f"D{row}"] = "WRAP"
        snapshot.put(f"H{row}", "")
        start = ""
        if args.get("data_inicio"):
            dt = parse_date(args["data_inicio"], month, year, full=True)
            snapshot.put(f"B{row}", serial_date(dt))
            start = f" Início do contrato: {dt:%d/%m/%Y}."
        return f"{label}: inquilino passa a ser {name}; apagar pagamento anterior.{start}"
    if tool == "atualizar_dado_apartamento":
        field_name = args["campo"]
        if field_name not in FIELDS:
            raise UserError("Escolha aluguel, vencimento, lavanderia, aviso ou observação.")
        value = args["valor"]
        if not isinstance(value, str) or len(value) > 4000:
            raise UserError("O texto desse campo deve ter até 4.000 caracteres.")
        target_row = row
        if field_name == "observacao":
            if apt.observation_row is None:
                raise UserError(f"{label} não tem linha de observação. Nenhuma alteração foi feita.")
            target_row = apt.observation_row
        snapshot.put(f"{FIELDS[field_name]}{target_row}", value)
        return f"{label}: {field_name.replace('_', ' ')} → {value or '(vazio)'}."
    raise UserError("Este tipo de alteração não é permitido.")
