# 从源码运行 · Building ShutterTail

[使用成品 / Windows downloads](https://github.com/booknary/ShutterTail/releases/latest) · [English guide](docs/guide.en.md)

普通用户请下载 Release 中的 EXE 或便携 ZIP。源码不包含第三方 Python 运行库、模型权重、ExifTool、私人样片和照片数据库。开发者可按下列步骤准备，发布构建使用 Windows x64、Python 3.12、PowerShell 7 和 PyInstaller 6.20.0。

## Inputs

- Install Microsoft Edge WebView2 Runtime. Use a Windows x64 Python 3.12 environment with pip, PyInstaller, tzdata, cffi, typing_extensions, packaging, Pillow and requests. The two requirements files document the project-local dependency versions. The packaged runtime reports Pillow 11.0.0, while the historical requirements list 11.1.0.
- Get [ExifTool for Windows](https://exiftool.org/) (release build used 13.59). Keep the executable and its companion folder together as `vendor/exiftool/ExifTool.exe` and `vendor/exiftool/exiftool_files/`.
- Builds exclude pretrained weights. For offline verification, supply [the official model](models/README.md) at `models/yolox_s.onnx`. To verify a clean first download instead, pass `-DownloadModel` to `tools/verify_desktop.ps1`. Each executable uses its own isolated verification directory.
- In the repository root prepare the dependency directories below. Use the same Python environment for every command. These commands are setup instructions for a developer’s machine.

```powershell
python -m pip install PyInstaller==6.20.0 tzdata cffi typing_extensions packaging Pillow==11.0.0 requests==2.32.4
python -m pip install --target vendor/numpy_runtime numpy==1.26.4
python -m pip install --target vendor/python_deps --no-deps onnxruntime==1.23.2 coloredlogs==15.0.1 flatbuffers==25.12.19 protobuf==7.36.2 sympy==1.14.0 humanfriendly==10.0 pyreadline3==3.5.6 mpmath==1.3.0
python -m pip install --target vendor/webview_deps --no-deps -r requirements-webview.txt
python desktop_app.py
```

## Build both Windows packages

The maintainer script `build_modern.ps1` assumes a particular Conda layout. To build in your own prepared environment, use the same spec with these PowerShell commands. Use an empty output directory.

```powershell
$env:PYTHONPATH = "$PWD/vendor/numpy_runtime;$PWD/vendor/webview_deps;$PWD/vendor/python_deps"
$env:SHUTTERTRAIL_BUILD_MODE = "both"
python -m PyInstaller --clean --distpath build/candidate --workpath build/work desktop.spec
Copy-Item PORTABLE.md build/candidate/ShutterTailPortable/使用说明.md
python tools/check_desktop_bundle.py --release build/candidate --output build/bundle-report.json
```

## Tests

```powershell
node --test "tests/*.cjs"
python -m unittest tests.test_core
python -m unittest discover -s tests
```

The full local suite includes tests for an existing annotated library and a real Sony RAW file. The public checkout omits private fixtures. Provide your own untagged Sony ARW at `tests/fixtures/photos/7C202584.ARW` and a copy of a populated compatible database at `tests/fixtures/photos/ShutterTrail.birds.sqlite3` for those tests. Release checks in `tools/verify_desktop.ps1` further depend on the maintainer's specific image set and matching GPX. Avoid pointing tests at your original library.

The Windows releases were checked with the maintainer's fixture set. A fresh installation from this public source tree has not been tested. The desktop entry is `desktop_app.py`. Legacy Tk sources remain for regression tests.
