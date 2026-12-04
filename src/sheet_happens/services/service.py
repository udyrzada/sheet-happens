from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass
from datetime import date, timedelta

from sheet_happens.core.actions import validate_actions
from sheet_happens.core.domain import Snapshot, apply_action
from sheet_happens.core.errors import UserError
from sheet_happens.services.history import History


@dataclass
class Plan:
    token: str
    before: Snapshot
    after: Snapshot
    summaries: list[str]
    resets_month: bool = False
    undo_id: int | None = None
    created: float = 0
    authorized: bool = False

    def payload(self) -> dict:
        cells = {c: {"before": self.before.value(c), "after": self.after.value(c)}
                 for c in self.before.cells.keys() | self.after.cells.keys()
                 if self.before.value(c) != self.after.value(c)}
        wraps = {c: {"before": self.before.wraps.get(c), "after": self.after.wraps.get(c)}
                 for c in self.before.wraps.keys() | self.after.wraps.keys()
                 if self.before.wraps.get(c) != self.after.wraps.get(c)}
        return {"cells": cells, "wraps": wraps, "before_title": self.before.title,
                "after_title": self.after.title, "structure": self.before.structure(),
                "merges": self.before.merges, "summaries": self.summaries}

    def public(self) -> dict:
        return {"token": self.token, "resumo": "\n\n".join(self.summaries),
                "apaga_pagamentos_do_mes": self.resets_month,
                "celulas_alteradas": len(self.payload()["cells"]), "desfazer": self.undo_id is not None}


class RentalService:
    def __init__(self, gateway, history: History):
        self.gateway, self.history = gateway, history
        self._plans: dict[str, Plan] = {}
        self._lock = threading.RLock()

    def listing(self) -> dict:
        with self._lock:
            s = self.gateway.read()
            m, y = s.period
            latest = self.history.latest(s.spreadsheet_id, s.sheet_id)
            return {"aba": s.title, "mes": m, "ano": y,
                    "recuperacao_pendente": bool(latest and latest["status"] != "applied"),
                    "apartamentos": [{"apartamento": a.number, "contador": a.counter,
                                      "inquilino": s.value(f"D{a.row}"), "vencimento": s.value(f"F{a.row}"),
                                      "pagamento": s.value(f"H{a.row}"),
                                      "pago": str(s.value(f"H{a.row}")).upper().startswith("PAGO")}
                                     for a in s.apartments()]}

    def _store(self, plan: Plan) -> dict:
        self._plans = {k: v for k, v in self._plans.items() if time.monotonic() - v.created < 600}
        self._plans[plan.token] = plan
        return plan.public()

    def prepare(self, actions: list[dict]) -> dict:
        actions = validate_actions(actions)
        with self._lock:
            before = self.gateway.read()
            latest = self.history.latest(before.spreadsheet_id, before.sheet_id)
            if latest and latest["status"] != "applied":
                raise UserError("Uma alteração anterior foi interrompida. Use Desfazer para recuperar os valores "
                                "antes de fazer outro pedido.")
            after, summaries = before.clone(), []
            for action in actions:
                summaries.append(apply_action(after, action["ferramenta"], action["argumentos"]))
            plan = Plan(secrets.token_urlsafe(32), before, after, summaries,
                        any(a["ferramenta"] == "virar_mes" for a in actions), created=time.monotonic())
            payload = plan.payload()
            if not payload["cells"] and not payload["wraps"] and before.title == after.title:
                raise UserError("Esses dados já estão na planilha. Não há nada para alterar.")
            return self._store(plan)

    def authorize_from_ui(self, token: str, *, month_reset_checked: bool = False) -> None:
        """Não é ferramenta MCP. Só o controlador do botão Confirmar chama este método."""
        with self._lock:
            plan = self._get(token)
            if plan.resets_month and not month_reset_checked:
                raise UserError("Marque a confirmação de apagar os pagamentos listados para virar o mês.")
            plan.authorized = True

    def _get(self, token: str) -> Plan:
        plan = self._plans.get(token)
        if plan is None or time.monotonic() - plan.created > 600:
            self._plans.pop(token, None)
            raise UserError("Esta confirmação venceu. Envie o pedido novamente para conferir os dados atuais.")
        return plan

    def commit(self, token: str) -> dict:
        with self._lock:
            plan = self._get(token)
            if not plan.authorized:
                raise UserError("É necessário clicar em Confirmar na janela antes de gravar.")
            # Token de uso único, inclusive em falhas: evita repetir uma escrita incerta.
            del self._plans[token]
            current = self.gateway.read()
            if current.fingerprint() != plan.before.fingerprint():
                raise UserError("A planilha mudou desde a prévia. Envie o pedido novamente e confira as mudanças.")
            payload = plan.payload()
            if plan.undo_id:
                entry_id = plan.undo_id
                self.history.status(entry_id, "undo_pending")
            else:
                entry_id = self.history.start(current.spreadsheet_id, current.sheet_id, payload)
            try:
                self.gateway.write(current.sheet_id, current.title,
                                   {c: change["after"] for c, change in payload["cells"].items()},
                                   plan.after.title, {c: change["after"] for c, change in payload["wraps"].items()})
                verified = self.gateway.read()
                if (verified.title != plan.after.title or
                        any(verified.value(c) != x["after"] for c, x in payload["cells"].items()) or
                        any(verified.wraps.get(c) != x["after"] for c, x in payload["wraps"].items())):
                    raise UserError("Não foi possível conferir todos os valores gravados.")
            except Exception as exc:
                self.history.status(entry_id, "uncertain")
                raise UserError("A gravação foi interrompida e pode ter sido aplicada em parte. "
                                "Use Desfazer para recuperar os valores anteriores antes de tentar novamente.") from exc
            self.history.status(entry_id, "undone" if plan.undo_id else "applied")
            self._plans.clear()  # Qualquer outra prévia ficou obsoleta.
            return {"mensagem": "Alteração desfeita." if plan.undo_id else "Alterações salvas e conferidas.",
                    "resumo": "\n".join(plan.summaries)}

    def prepare_undo(self) -> dict:
        with self._lock:
            current = self.gateway.read()
            entry = self.history.latest(current.spreadsheet_id, current.sheet_id)
            if not entry:
                raise UserError("Não há alteração salva neste computador para desfazer nesta aba.")
            p = entry["payload"]
            if current.structure() != p["structure"] or current.merges != p["merges"]:
                raise UserError("As linhas ou mesclagens da planilha mudaram. Peça ajuda para desfazer com segurança.")
            recovering = entry["status"] != "applied"
            restored = current.clone()
            for cell, values in p["cells"].items():
                allowed = [values["before"], values["after"]] if recovering else [values["after"]]
                if current.value(cell) not in allowed:
                    raise UserError("Alguém alterou um dos campos depois da última gravação. "
                                    "Confira a planilha antes de desfazer.")
                restored.put(cell, values["before"])
            for cell, values in p["wraps"].items():
                allowed = [values["before"], values["after"]] if recovering else [values["after"]]
                if current.wraps.get(cell) not in allowed:
                    raise UserError("O formato do nome mudou depois da gravação. Confira antes de desfazer.")
                restored.wraps[cell] = values["before"]
            if current.title not in {p["before_title"], p["after_title"]}:
                raise UserError("A aba foi renomeada por outra pessoa. Confira antes de desfazer.")
            if restored.title != p["before_title"] and p["before_title"] in current.other_titles:
                raise UserError("Já existe outra aba com o nome anterior. Confira antes de desfazer.")
            restored.title = p["before_title"]
            descriptions = []
            labels = {"B": "início do contrato", "D": "inquilino", "E": "aluguel", "F": "vencimento",
                      "G": "lavanderia", "H": "pagamento", "I": "aviso"}

            def human(value, column):
                if value == "":
                    return "(vazio)"
                if column == "B" and isinstance(value, (int, float)):
                    try:
                        return (date(1899, 12, 30) + timedelta(days=value)).strftime("%d/%m/%Y")
                    except (ValueError, OverflowError):
                        pass
                return str(value).replace("\n", " — ")

            for cell, values in p["cells"].items():
                if current.value(cell) == values["before"]:
                    continue
                row, column = int(cell[1:]), cell[0]
                apt = next((a for a in current.apartments() if row in (a.row, a.observation_row)), None)
                label = "Mês do cabeçalho" if cell == "H1" else f"Imóvel {apt.number}"
                field = "observação" if apt and row == apt.observation_row else labels.get(column, "campo")
                descriptions.append(f"{label} · {field}: {human(current.value(cell), column)} → "
                                    f"{human(values['before'], column)}")
            if current.title != restored.title:
                descriptions.append(f"Nome da aba: {current.title} → {restored.title}")
            if not descriptions:
                descriptions.append("Restaurar o formato anterior ou encerrar a recuperação da operação interrompida.")
            summary = "Desfazer a última alteração. Restaurar:\n\n" + "\n".join(descriptions)
            return self._store(Plan(secrets.token_urlsafe(32), current, restored, [summary],
                                    undo_id=entry["id"], created=time.monotonic()))
