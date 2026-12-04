from __future__ import annotations

import ctypes
import hashlib
import os
import subprocess
import time
import uuid
from pathlib import Path

from sheet_happens.core.errors import UserError
from sheet_happens.paths import bundle_dir


def default_printer() -> str:
    if os.name != "nt":
        raise UserError("A impressão está disponível somente no Windows.")
    size = ctypes.c_ulong(0)
    winspool = ctypes.WinDLL("winspool.drv", use_last_error=True)
    winspool.GetDefaultPrinterW(None, ctypes.byref(size))
    if not size.value:
        raise UserError("Nenhuma impressora padrão foi encontrada. Selecione uma nas configurações do Windows.")
    buf = ctypes.create_unicode_buffer(size.value)
    if not winspool.GetDefaultPrinterW(buf, ctypes.byref(size)):
        raise UserError("Não consegui consultar a impressora padrão do Windows.")
    return buf.value


class Printing:
    def __init__(self, gateway, output_dir: Path, sumatra_path: str | None = None, *, demo: bool = False):
        self.gateway = gateway
        self.output_dir = output_dir.resolve()
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.sumatra = Path(sumatra_path) if sumatra_path else bundle_dir() / "vendor" / "SumatraPDF.exe"
        self.demo = demo
        self.generated: dict[str, dict] = {}
        self.authorized: set[str] = set()

    def generate(self) -> dict:
        before = self.gateway.read()
        content = self.gateway.export_pdf(before)
        if self.gateway.read().fingerprint() != before.fingerprint():
            raise UserError("A planilha mudou durante a geração do PDF. Gere a prévia novamente.")
        if not content.startswith(b"%PDF-"):
            raise UserError("O arquivo recebido não é um PDF válido.")
        path = self.output_dir / f"alugueis-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}.pdf"
        path.write_bytes(content)
        self.generated[str(path)] = {"hash": hashlib.sha256(content).hexdigest(),
                                     "fingerprint": before.fingerprint()}
        return {"caminho_pdf": str(path), "aba": before.title}

    def authorize_from_ui(self, path: str) -> None:
        """Chamada local após mostrar o PDF e o usuário clicar Imprimir. Não exposta em MCP."""
        resolved = str(Path(path).resolve())
        if resolved not in self.generated:
            raise UserError("Gere e confira a prévia do PDF antes de imprimir.")
        self.authorized.add(resolved)

    def print_pdf(self, path: str) -> dict:
        pdf = Path(path).resolve()
        key = str(pdf)
        if pdf.parent != self.output_dir or key not in self.generated or key not in self.authorized:
            raise UserError("Para imprimir, confira a prévia e clique no botão Imprimir da janela.")
        self.authorized.remove(key)
        if self.demo:
            raise UserError("A demonstração não envia documentos à impressora.")
        if not pdf.is_file() or hashlib.sha256(pdf.read_bytes()).hexdigest() != self.generated[key]["hash"]:
            raise UserError("O PDF foi alterado ou removido. Gere a prévia novamente.")
        if self.gateway.read().fingerprint() != self.generated[key]["fingerprint"]:
            raise UserError("A planilha mudou depois desta prévia. Gere um novo PDF antes de imprimir.")
        if not self.sumatra.is_file():
            raise UserError("Falta o leitor de impressão no pacote. Peça para reinstalar a pasta completa.")
        printer = default_printer()
        try:
            result = subprocess.run([str(self.sumatra), "-print-to-default", "-silent", str(pdf)],
                                    check=False, shell=False, capture_output=True, timeout=90,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired as exc:
            raise UserError("A impressora demorou a responder. Confira a fila de impressão antes de tentar novamente.") from exc
        except OSError as exc:
            raise UserError("Não consegui abrir o leitor de impressão. Peça para conferir a instalação.") from exc
        if result.returncode != 0:
            raise UserError("A impressão não foi concluída. Confira se a impressora está ligada, com papel e sem erros.")
        return {"mensagem": f"Documento enviado à impressora {printer}. Confira a saída e a fila de impressão."}
