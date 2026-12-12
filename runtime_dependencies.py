"""Project-local CPU dependencies for the approved read-only Conda environment."""
from pathlib import Path
import sys


def enable_project_dependencies():
    if not getattr(sys, "frozen", False):
        vendor = Path(__file__).resolve().parent / "vendor"
        for name in ("python_deps", "numpy_runtime"):
            path = str(vendor / name)
            if Path(path).is_dir() and path not in sys.path:
                sys.path.insert(0, path)
