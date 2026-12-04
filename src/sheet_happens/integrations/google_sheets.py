from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

import requests
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.service_account import Credentials

from sheet_happens.config import Config
from sheet_happens.core.domain import Snapshot
from sheet_happens.core.errors import UserError

SCOPES = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive.readonly"]


def quoted_title(title: str) -> str:
    return "'" + title.replace("'", "''") + "'"


class GoogleSheets:
    """REST autenticado exclusivamente por conta de serviço. Nunca faz OAuth de usuário."""

    def __init__(self, config: Config):
        self.config = config
        self.selected_id = config.sheet_id
        if not config.service_account_file.is_file():
            raise UserError("Não encontrei o arquivo da conta da planilha. Peça ajuda a quem instalou.")
        try:
            creds = Credentials.from_service_account_file(str(config.service_account_file), scopes=SCOPES)
            self.session = AuthorizedSession(creds)
        except (ValueError, OSError, GoogleAuthError) as exc:
            raise UserError("Não foi possível abrir a chave da conta da planilha. Confira a configuração.") from exc
        self.base = f"https://sheets.googleapis.com/v4/spreadsheets/{quote(config.spreadsheet_id, safe='')}"

    def request(self, method: str, url: str, **kwargs) -> requests.Response:
        try:
            response = self.session.request(method, url, timeout=(10, 60), **kwargs)
        except (requests.RequestException, GoogleAuthError) as exc:
            raise UserError("Não consegui acessar o Google. Confira a internet e tente novamente.") from exc
        if response.status_code in (401, 403):
            raise UserError("Sem acesso à planilha. Compartilhe-a como Editor com o e-mail da conta de serviço "
                            "e confira se as APIs do Google estão ativadas.")
        if response.status_code == 404:
            raise UserError("A planilha não foi encontrada. Confira o link e o compartilhamento.")
        if response.status_code == 429:
            raise UserError("O Google recebeu muitos pedidos. Aguarde um minuto e tente novamente.")
        if not response.ok:
            # Não registre a resposta: ela pode conter dados pessoais ou tokens.
            raise UserError(f"O Google não concluiu a operação (código {response.status_code}). "
                            "Confira a planilha antes de tentar novamente.")
        return response

    def read(self) -> Snapshot:
        meta = self.request("GET", self.base, params={"fields": "sheets(properties)"}).json()
        tabs = sorted((s["properties"] for s in meta["sheets"]), key=lambda p: p.get("index", 0))
        if self.selected_id is not None:
            selected = next((t for t in tabs if t["sheetId"] == self.selected_id), None)
        elif self.config.sheet_name:
            selected = next((t for t in tabs if t["title"] == self.config.sheet_name), None)
        else:
            selected = tabs[0] if tabs else None
        if selected is None:
            raise UserError("Não encontrei a aba configurada. Peça para conferir a configuração.")
        if selected.get("sheetType", "GRID") != "GRID":
            raise UserError("A aba selecionada não é uma tabela comum do Google Planilhas.")
        self.selected_id = selected["sheetId"]  # Permanece estável mesmo após renomear.
        size = selected["gridProperties"]
        if size["rowCount"] > self.config.max_scan_rows:
            raise UserError("A aba tem mais linhas do que o limite configurado. Peça para ajustar max_scan_rows.")
        if size["columnCount"] < 9:
            raise UserError("A aba precisa ter as colunas A até I.")
        data = self.request("GET", self.base, params={
            "ranges": f"{quoted_title(selected['title'])}!A1:I{size['rowCount']}",
            "includeGridData": "true",
            "fields": "sheets(merges,data(startRow,startColumn,rowData(values(userEnteredValue,"
                      "userEnteredFormat(wrapStrategy)))))",
        }).json()["sheets"][0]
        cells, wraps, formulas = {}, {}, set()
        for grid in data.get("data", []):
            for row, row_data in enumerate(grid.get("rowData", []), grid.get("startRow", 0) + 1):
                for col, cell in enumerate(row_data.get("values", []), grid.get("startColumn", 0)):
                    ref = f"{chr(65 + col)}{row}"
                    entered = cell.get("userEnteredValue", {})
                    if entered:
                        cells[ref] = next(iter(entered.values()))
                    if "formulaValue" in entered:
                        formulas.add(ref)
                    if col == 3:
                        wraps[ref] = cell.get("userEnteredFormat", {}).get("wrapStrategy")
        return Snapshot(self.config.spreadsheet_id, selected["sheetId"], selected["title"], cells,
                        data.get("merges", []), wraps, formulas,
                        [t["title"] for t in tabs if t["sheetId"] != selected["sheetId"]])

    def write(self, sheet_id: int, current_title: str, values: dict[str, Any],
              new_title: str, wraps: dict[str, str | None]) -> None:
        if values:
            # Uma única escrita RAW para todas as células do pedido. Preserva os formatos.
            self.request("POST", self.base + "/values:batchUpdate", json={
                "valueInputOption": "RAW",
                "data": [{"range": f"{quoted_title(current_title)}!{cell}", "values": [[value]]}
                         for cell, value in values.items()],
            })
        requests_body = []
        if new_title != current_title:
            requests_body.append({"updateSheetProperties": {"properties": {"sheetId": sheet_id,
                                                                         "title": new_title},
                                                            "fields": "title"}})
        for cell, wrap in wraps.items():
            match = re.fullmatch(r"([A-I])(\d+)", cell)
            col, row = ord(match[1]) - 65, int(match[2]) - 1
            requests_body.append({"repeatCell": {
                "range": {"sheetId": sheet_id, "startRowIndex": row, "endRowIndex": row + 1,
                          "startColumnIndex": col, "endColumnIndex": col + 1},
                "cell": {"userEnteredFormat": {"wrapStrategy": wrap} if wrap else {}},
                "fields": "userEnteredFormat.wrapStrategy",
            }})
        if requests_body:
            self.request("POST", self.base + ":batchUpdate", json={"requests": requests_body})

    def export_pdf(self, snapshot: Snapshot) -> bytes:
        last_row = max(int(re.search(r"\d+", c)[0]) for c, v in snapshot.cells.items() if v != "")
        response = self.request("GET", f"https://docs.google.com/spreadsheets/d/{self.config.spreadsheet_id}/export",
                                params={"format": "pdf", "gid": str(snapshot.sheet_id), "size": "A4",
                                        "portrait": "false", "fitw": "true", "scale": "2",
                                        "sheetnames": "false", "printtitle": "false", "pagenum": "UNDEFINED",
                                        "gridlines": "false", "fzr": "true", "attachment": "true",
                                        "r1": "0", "c1": "0", "r2": str(last_row), "c2": "9",
                                        "top_margin": "0.25", "bottom_margin": "0.25",
                                        "left_margin": "0.25", "right_margin": "0.25"})
        if not response.content.startswith(b"%PDF-"):
            raise UserError("O Google não devolveu um PDF válido. Tente gerar a prévia novamente.")
        return response.content
