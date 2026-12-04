from dataclasses import replace
from pathlib import Path

import pytest

from sheet_happens.config import Config
from sheet_happens.core.errors import UserError
from sheet_happens.integrations.google_sheets import SCOPES, GoogleSheets


class Response:
    def __init__(self, payload=None, content=b"", status=200):
        self.payload = payload
        self.content = content
        self.status_code = status
        self.ok = status < 400

    def json(self):
        return self.payload


def fake_google(tmp_path):
    # Sem autenticação real. O teste inspeciona exatamente os pedidos HTTP preparados.
    google = object.__new__(GoogleSheets)
    google.config = Config("test-id", Path("nao-existe.json"), tmp_path)
    google.selected_id = None
    google.base = "https://sheets.googleapis.com/v4/spreadsheets/test-id"
    return google


def test_metadata_before_read_first_tab_dynamic_name_and_user_entered_values(tmp_path):
    google = fake_google(tmp_path)
    calls = []

    def request(method, url, **kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            return Response({"sheets": [{"properties": {"sheetId": 99, "title": "Nome d'aba", "index": 0,
                                                       "gridProperties": {"rowCount": 25, "columnCount": 9}}}]})
        return Response({"sheets": [{"data": [{"rowData": [{"values": [
            {"userEnteredValue": {"numberValue": 123}}, {}, {},
            {"userEnteredValue": {"stringValue": "NOME FICTÍCIO"},
             "userEnteredFormat": {"wrapStrategy": "WRAP"}}, {}, {}, {},
            {"userEnteredValue": {"formulaValue": "=1+1"}}]}]}]}]})

    google.request = request
    snapshot = google.read()
    assert calls[1]["params"]["ranges"] == "'Nome d''aba'!A1:I25"
    assert calls[1]["params"]["fields"].count("(") == calls[1]["params"]["fields"].count(")")
    assert snapshot.value("A1") == 123 and snapshot.wraps["D1"] == "WRAP"
    assert snapshot.formulas == {"H1"}
    assert google.selected_id == 99


def test_raw_values_only_target_cells_and_narrow_format_update(tmp_path):
    google = fake_google(tmp_path)
    calls = []
    google.request = lambda *args, **kwargs: calls.append((args, kwargs)) or Response()
    google.write(99, "Novembro 2026", {"H4": "PAGO\n10/11/2026", "D7": "Texto", "B4": 46000},
                 "Dezembro 2026", {"D4": "WRAP"})
    raw = calls[0][1]["json"]
    assert raw["valueInputOption"] == "RAW"
    assert raw["data"][0] == {"range": "'Novembro 2026'!H4", "values": [["PAGO\n10/11/2026"]]}
    properties = calls[1][1]["json"]["requests"]
    assert properties[0]["updateSheetProperties"]["fields"] == "title"
    assert properties[1]["repeatCell"]["fields"] == "userEnteredFormat.wrapStrategy"
    assert properties[1]["repeatCell"]["range"]["sheetId"] == 99


def test_export_scopes_and_exactly_one_sheet_landscape_fitwidth(gateway, tmp_path):
    google = fake_google(tmp_path)
    calls = []
    google.request = lambda *args, **kwargs: calls.append((args, kwargs)) or Response(content=b"%PDF-1.7\n")
    google.export_pdf(gateway.read())
    params = calls[0][1]["params"]
    assert params["gid"] == str(gateway.snapshot.sheet_id)
    assert params["portrait"] == "false" and params["fitw"] == "true"
    assert params["c1"] == "0" and params["c2"] == "9" and params["r2"] == "18"
    assert "https://www.googleapis.com/auth/drive.readonly" in SCOPES


def test_scan_limit_does_not_silently_miss_apartments(tmp_path):
    google = fake_google(tmp_path)
    google.config = replace(google.config, max_scan_rows=50)
    google.request = lambda *a, **k: Response({"sheets": [{"properties": {
        "sheetId": 1, "title": "Outra aba", "gridProperties": {"rowCount": 100, "columnCount": 9}}}]})
    with pytest.raises(UserError, match="mais linhas"):
        google.read()
