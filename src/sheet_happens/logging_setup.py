import logging
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path


def configure_logging(data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(data_dir / "sheet-happens.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger = logging.getLogger("sheet_happens")
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    logger.propagate = False
    # Bibliotecas podem registrar prompts, conteúdo de ferramentas e URLs com chaves.
    for name in ("fastmcp", "mcp", "httpx", "httpx2", "httpcore", "httpcore2", "urllib3", "google"):
        lib = logging.getLogger(name)
        lib.setLevel(logging.CRITICAL)
        lib.propagate = False
        lib.addHandler(logging.NullHandler())


def log_failure(exc: Exception) -> None:
    logging.getLogger("sheet_happens").error("Falha: %s\n%s", type(exc).__name__,
                                        "".join(traceback.format_tb(exc.__traceback__)))
