# -*- mode: python ; coding: utf-8 -*-
# Compilar: python build/empaquetar.py   (usa este archivo con PyInstaller)
import os, sys
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

RAIZ = os.path.abspath(os.path.join(SPECPATH, ".."))
datas = collect_data_files("certifi")
binaries = []
# los scripts de minipc/ se corren con el Python que va dentro del .exe (BlockHost.exe --script x.py)
hiddenimports = ["certifi", "spake2", "psutil", "argparse", "glob", "gzip", "zipfile", "tarfile", "platform", "getpass", "ctypes", "io",
                 "select", "signal", "stat", "concurrent.futures", "urllib.parse", "urllib.request", "hashlib", "secrets",
                 "struct", "datetime", "runpy", "winreg", "base64", "tempfile",
                 # conectar con codigo: agente se importa solo con --agente; spake2 lo usa pareo
                 "agente", "pareo", "descubrir", "raiz_cliente"] + collect_submodules("spake2")
tmp = collect_all("webview")
datas += tmp[0]; binaries += tmp[1]; hiddenimports += tmp[2]

a = Analysis([os.path.join(RAIZ, "app", "servidor.py")], pathex=[os.path.join(RAIZ, "app")], binaries=binaries, datas=datas, hiddenimports=hiddenimports,
             hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[], noarchive=False, optimize=0)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="BlockHost", debug=False, bootloader_ignore_signals=False,
          strip=False, upx=True, console=not sys.platform.startswith("win"), disable_windowed_traceback=False, argv_emulation=False,
          target_arch=None, codesign_identity=None, entitlements_file=None, icon=[os.path.join(RAIZ, "app", "icono.ico")] if sys.platform.startswith("win") else None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=True, upx_exclude=[], name="BlockHost")
