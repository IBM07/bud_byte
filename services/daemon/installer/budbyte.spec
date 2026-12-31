# PyInstaller recipe: one folder with BudByte.exe. A single .exe would unpack itself at every start,
# which is slow and looks suspicious to virus scanners.
from pathlib import Path

from budbyte_daemon.tray import mark

icon = Path(workpath) / "budbyte.ico"
icon.parent.mkdir(parents=True, exist_ok=True)
mark(256).save(icon, sizes=[(n, n) for n in (16, 20, 24, 32, 48, 64, 256)])

found = Analysis(
    [str(Path(SPECPATH).parent / "src" / "budbyte_daemon" / "__main__.py")],
    excludes=["numpy", "pytest", "setuptools"],
)
exe = EXE(
    PYZ(found.pure),
    found.scripts,
    exclude_binaries=True,
    name="BudByte",
    icon=str(icon),
    console=False,
    upx=False,
)
COLLECT(exe, found.binaries, found.datas, name="BudByte", upx=False)
