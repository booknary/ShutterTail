"""Verify both release formats against current source and bundled data."""
from hashlib import sha256
import argparse
import json
import marshal
from pathlib import Path
from xml.etree import ElementTree
from PyInstaller.archive.readers import CArchiveReader
from PyInstaller.utils.win32.winmanifest import read_manifest_from_executable

root = Path(__file__).resolve().parent.parent
parser = argparse.ArgumentParser()
parser.add_argument('--output', type=Path, default=root/'build/search-bundle-check_20261101.json')
parser.add_argument('--release', type=Path, default=root/'dist')
args = parser.parse_args()
files = sorted(p for directory in ('web_ui', 'licenses', 'lightroom') for p in (root/directory).rglob('*') if p.is_file())
files += [root/'assets/shuttertrail-glass.ico']
reports = {}
for kind, exe in [('onefile', args.release/'ShutterTail.exe'), ('portable', args.release/'ShutterTailPortable/ShutterTailPortable.exe')]:
    manifest = ElementTree.fromstring(read_manifest_from_executable(str(exe)))
    modes = manifest.findtext('.//{http://schemas.microsoft.com/SMI/2016/WindowsSettings}dpiAwareness', '')
    per_monitor_v2 = modes.split(',')[0].strip() == 'PerMonitorV2'
    archive = CArchiveReader(str(exe))
    names = {name.replace('\\', '/'):name for name in archive.toc}
    assets = {}
    for path in files:
        name = path.relative_to(root).as_posix()
        packed = archive.extract(names[name]) if kind == 'onefile' else (exe.parent/'_internal'/name).read_bytes()
        assets[name] = sha256(packed).digest() == sha256(path.read_bytes()).digest()
    modules = archive.open_embedded_archive(next(n for n in archive.toc if n.endswith('.pyz')))
    checks = {}
    for name in ('desktop_backend', 'detector_model', 'photo_map', 'map_tiles', 'map_labels', 'track', 'route_motion', 'metadata', 'bird_images', 'bird_store',
                 'modern_verification', 'desktop_app', 'exif_session', 'local_detection', 'preview_resources',
                 'runtime_dependencies', 'bird_detection', 'startup_timing', 'bird_workflow', 'windows_credentials',
                 'photo_libraries', 'photo_export', 'session_log', 'record_history', 'gps_history',
                 'library_catalog', 'lightroom_sync', 'match_review', 'catalog_search', 'photo_organizer',
                 'discovery_cache', 'library_workflows', 'photo_workflow'):
        packed = modules.extract(name) if name in modules.toc else marshal.loads(archive.extract(name))
        expected = compile((root/(name+'.py')).read_text(encoding='utf-8'), packed.co_filename, 'exec', dont_inherit=True, optimize=0)
        checks[name] = packed == expected
    members = list(names) if kind == 'onefile' else [p.relative_to(exe.parent).as_posix() for p in exe.parent.rglob('*') if p.is_file()]
    blas = [n for n in members if 'openblas' in n.lower() and n.endswith('.dll')]
    mkl = [n for n in members if 'mkl' in n.lower() and n.endswith('.dll')]
    total = exe.stat().st_size if kind == 'onefile' else sum(p.stat().st_size for p in exe.parent.rglob('*') if p.is_file())
    no_places = not any('assets/places.' in n or n.endswith('/PHOTON.txt') or n.endswith('/GEONAMES.txt') for n in members) and not {'place_names','place_service'}.intersection(modules.toc)
    no_weights = not any(n.lower().endswith('.onnx') for n in members + list(names))
    reports[kind] = dict(no_bundled_weights=no_weights, passed=no_weights and all(assets.values()) and all(checks.values()) and len(blas)==1 and not mkl and no_places and per_monitor_v2,
                         per_monitor_v2=per_monitor_v2,
                         assets=assets, python_modules=checks, openblas=blas, mkl=mkl, size=total,
                         no_place_feature=no_places,
                         exe_sha256=sha256(exe.read_bytes()).hexdigest())
report_path = args.output
report_path.write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({kind:{k:v for k,v in value.items() if k not in {'assets','python_modules'}} for kind,value in reports.items()}, indent=2))
assert all(v['passed'] for v in reports.values()), reports
