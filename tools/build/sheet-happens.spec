# Build Windows x64: PyInstaller --onedir --noconsole.
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, copy_metadata

root = Path(SPECPATH).resolve().parents[1]
assets = root / "src" / "sheet_happens" / "assets"
datas = [(str(assets), "sheet_happens/assets"), (str(root / "vendor" / "SumatraPDF.exe"), "vendor")]
binaries, hiddenimports = [], ["PIL._tkinter_finder"]
for package in ("fastmcp", "mcp_types", "pypdfium2", "pypdfium2_raw", "customtkinter"):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hiddenimports += h
for distribution in ("fastmcp", "fastmcp-slim", "mcp", "mcp-types", "sheet-happens"):
    datas += copy_metadata(distribution)

a = Analysis([str(root / "tools" / "build" / "entrypoint.py")], pathex=[str(root / "src")],
             binaries=binaries, datas=datas, hiddenimports=hiddenimports,
             hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="AtualizarAlugueis", debug=False,
          bootloader_ignore_signals=False, strip=False, upx=False, console=False,
          disable_windowed_traceback=True, icon=str(assets / "sheet-happens.ico"))
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="AtualizarAlugueis")
