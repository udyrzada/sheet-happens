import subprocess
from pathlib import Path

import pytest

from sheet_happens.core.errors import UserError
from sheet_happens.services.printing import Printing
from sheet_happens.ui.preview import render_pdf


def test_generated_pdf_has_landscape_page_and_renders(gateway, tmp_path):
    import pypdfium2 as pdfium

    printing = Printing(gateway, tmp_path)
    path = printing.generate()["caminho_pdf"]
    with pdfium.PdfDocument(path) as doc:
        assert len(doc) == 1
        assert doc[0].get_width() > doc[0].get_height()
    assert render_pdf(path)[0].width > 0


def test_sumatra_args_and_explicit_print_click(gateway, tmp_path, monkeypatch):
    exe = tmp_path / "SumatraPDF.exe"
    exe.touch()
    printing = Printing(gateway, tmp_path / "pdfs", str(exe))
    pdf = printing.generate()["caminho_pdf"]
    calls = []

    def run(args, **kwargs):
        calls.append((args, kwargs))
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr("sheet_happens.services.printing.default_printer", lambda: "Impressora de teste")
    monkeypatch.setattr("sheet_happens.services.printing.subprocess.run", run)
    with pytest.raises(UserError, match="clique"):
        printing.print_pdf(pdf)
    printing.authorize_from_ui(pdf)
    printing.print_pdf(pdf)
    assert calls[0][0] == [str(exe), "-print-to-default", "-silent", pdf]
    assert calls[0][1]["shell"] is False
    with pytest.raises(UserError):
        printing.print_pdf(pdf)


def test_print_rejects_arbitrary_and_modified_files(gateway, tmp_path):
    printing = Printing(gateway, tmp_path)
    with pytest.raises(UserError):
        printing.authorize_from_ui(str(tmp_path.parent / "other.pdf"))
    pdf = printing.generate()["caminho_pdf"]
    printing.authorize_from_ui(pdf)
    Path(pdf).write_bytes(b"%PDF-modificado")
    with pytest.raises(UserError, match="alterado"):
        printing.print_pdf(pdf)


def test_stale_pdf_cannot_print(gateway, tmp_path):
    printing = Printing(gateway, tmp_path)
    pdf = printing.generate()["caminho_pdf"]
    printing.authorize_from_ui(pdf)
    gateway.snapshot.cells["I2"] = "Mudança externa"
    with pytest.raises(UserError, match="planilha mudou"):
        printing.print_pdf(pdf)
