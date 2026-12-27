# pyinstaller packaging/better-wifi.spec
import sys
from pathlib import Path

root = str(Path(SPECPATH).parent)  # no depende de la carpeta actual

a = Analysis(["app.py"], pathex=[root], datas=[("../betterwifi/assets", "betterwifi/assets")])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="better-wifi", console=False)
files = COLLECT(exe, a.binaries, a.datas, name="better-wifi")
if sys.platform == "darwin":
    reason = "macOS exige este permiso para ver los nombres de las redes wifi."
    BUNDLE(files, name="better-wifi.app", bundle_identifier="io.github.sbuffose.better-wifi",
           info_plist={"NSLocationWhenInUseUsageDescription": reason,
                       "NSLocationUsageDescription": reason, "LSUIElement": True})
