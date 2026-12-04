from __future__ import annotations

import json
import os
from dataclasses import dataclass, fields
from pathlib import Path

from sheet_happens.core.errors import UserError


def app_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share")) / "sheet-happens"


@dataclass(frozen=True)
class Config:
    spreadsheet_id: str
    service_account_file: Path
    data_dir: Path
    sheet_id: int | None = None
    sheet_name: str | None = None
    gemini_model: str = ""
    gemini_api_key_file: Path | None = None
    gemini_enabled: bool = False
    gemini_test_mode: bool = False
    # Campo antigo ignorado; o envio integral depende apenas de gemini_test_mode.
    allow_gemini_personal_data: bool = False
    sumatra_path: str | None = None
    request_timeout: int = 180
    max_scan_rows: int = 10000
    history_limit: int = 50

    @classmethod
    def load(cls, path: Path | None = None) -> Config:
        path = (path or Path(os.environ.get("SHEET_HAPPENS_CONFIG", app_dir() / "config.json"))).resolve()
        if not path.is_file():
            raise UserError(
                "Falta a configuração inicial. Peça a quem instalou o programa para "
                "seguir o README e preparar a conta da planilha."
            )
        try:
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
            if not isinstance(raw, dict):
                raise ValueError("A configuração deve ser um objeto JSON")
            # Compatibilidade com o marcador Gemini de configurações já instaladas.
            if raw.pop("provider", "gemini") != "gemini":
                raise ValueError("A configuração aceita somente Gemini")
            allowed = {f.name for f in fields(cls)} - {"data_dir"}
            if set(raw) - allowed:
                raise ValueError("Campos de configuração desconhecidos")
            for key in ("service_account_file", "gemini_api_key_file"):
                if raw.get(key):
                    p = Path(os.path.expandvars(raw[key])).expanduser()
                    raw[key] = p if p.is_absolute() else path.parent / p
            config = cls(**raw, data_dir=path.parent)
            if not isinstance(config.gemini_enabled, bool) or not isinstance(config.gemini_test_mode, bool):
                raise ValueError("As opções Gemini devem ser verdadeiras ou falsas")
            if not isinstance(config.spreadsheet_id, str) or not config.spreadsheet_id.strip():
                raise ValueError("Falta o ID da planilha")
            if not 1 <= config.max_scan_rows <= 100000 or not 1 <= config.history_limit <= 1000:
                raise ValueError("Limites inválidos")
            if not 10 <= config.request_timeout <= 600:
                raise ValueError("Tempo limite inválido")
            return config
        except (ValueError, TypeError, OSError) as exc:
            raise UserError("A configuração está incompleta ou inválida. Peça ajuda a quem instalou.") from exc
