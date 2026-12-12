# -*- mode: python ; coding: utf-8 -*-
from hashlib import file_digest
import json
import os
from pathlib import Path, PureWindowsPath
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_dynamic_libs, copy_metadata

root = Path(SPECPATH)
mode = os.environ.get('SHUTTERTRAIL_BUILD_MODE', 'both')
assert mode in {'both', 'portable', 'onefile'}
datas = [(str(root / path), target) for path, target in (
    ('assets/shuttertrail-glass.ico', 'assets'), ('web_ui', 'web_ui'), ('models/yolox_s.onnx', 'models'),
    ('licenses', 'licenses'), ('vendor/exiftool/exiftool_files', 'exiftool/exiftool_files'))]
datas.append((str(root / 'lightroom'), 'lightroom'))
binaries = [(str(root / 'vendor/exiftool/ExifTool.exe'), 'exiftool')]
hiddenimports = []
datas += collect_data_files('tzdata')
for package in ('onnxruntime', 'numpy', 'Pillow', 'requests', 'certifi', 'charset-normalizer',
                'urllib3', 'idna', 'packaging', 'tzdata', 'pywebview', 'bottle', 'proxy_tools'):
    datas += copy_metadata(package)
binaries += collect_dynamic_libs('onnxruntime')
for package in ('clr_loader', 'pythonnet'):
    files, libraries, imports = collect_all(package)
    datas += files
    binaries += libraries
    hiddenimports += imports

a = Analysis([str(root / 'desktop_app.py')],
    pathex=[str(root)] + [str(root / 'vendor' / name) for name in ('numpy_runtime', 'python_deps', 'webview_deps')],
    binaries=binaries, datas=datas, hiddenimports=hiddenimports,
    excludes=['PyQt6', 'PyQt5', 'PySide6', 'PySide2', 'tkinter', 'matplotlib', 'pandas', 'scipy'],
    noarchive=False, optimize=0)

def digest(path):
    with open(path, 'rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()

# The official NumPy wheel explicitly registers numpy.libs before importing its C modules.
# PyInstaller's dependency scan also copies the same OpenBLAS binary into the root.
nested = {PureWindowsPath(name).name: source for name, source, kind in a.binaries
          if str(PureWindowsPath(name).parent) == 'numpy.libs' and PureWindowsPath(name).name.startswith('libopenblas')}
kept, removed = [], []
for entry in a.binaries:
    name, source, kind = entry
    path = PureWindowsPath(name)
    if str(path.parent) == '.' and path.name in nested and digest(source) == digest(nested[path.name]):
        removed.append(dict(name=name, bytes=Path(source).stat().st_size, sha256=digest(source)))
    else:
        kept.append(entry)
a.binaries = kept
(root / 'build/desktop-runtime-dedup.json').write_text(json.dumps(removed, indent=2), encoding='utf-8')
pyz = PYZ(a.pure)
settings = dict(debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
                manifest=str(root / 'assets/desktop.manifest'),
                console=False, disable_windowed_traceback=False, icon=[str(root / 'assets/shuttertrail-glass.ico')])
if mode in {'both', 'portable'}:
    portable = EXE(pyz, a.scripts, [], exclude_binaries=True, name='ShutterTailPortable', **settings)
    COLLECT(portable, a.binaries, a.datas, strip=False, upx=False, name='ShutterTailPortable')
if mode in {'both', 'onefile'}:
    EXE(pyz, a.scripts, a.binaries, a.datas, [], name='ShutterTail', **settings)
