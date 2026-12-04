from __future__ import annotations

from pathlib import Path

from sheet_happens.core.errors import UserError


def render_pdf(path: str | Path, width: int = 1080) -> list:
    """Renderiza em worker; ImageTk deve ser criado na thread principal do Tk."""
    import pypdfium2 as pdfium

    try:
        images = []
        with pdfium.PdfDocument(str(path)) as document:
            if len(document) == 0 or len(document) > 50:
                raise UserError("O PDF não tem páginas ou tem páginas demais. Confira a área da planilha.")
            for page in document:
                bitmap = None
                try:
                    bitmap = page.render(scale=min(width / page.get_width(), 2))
                    images.append(bitmap.to_pil().copy())
                finally:
                    if bitmap:
                        bitmap.close()
                    page.close()
        return images
    except UserError:
        raise
    except Exception as exc:
        raise UserError("Não consegui mostrar a prévia do PDF. Tente gerar a prévia novamente.") from exc
