"""The registry line splitter from ``src/pursue_index/release/bytes_registry.py``, loaded by file path.

Importing it as ``pursue_index.release.bytes_registry`` would run the package ``__init__`` and its
third-party deps first; the registry-root scripts run on a bare interpreter, so they load the leaf
directly. The split rule lives only in the package module.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_NAME = "_registry_bytes_leaf"  # private name: never shadows the real package module


def _load():
    if _NAME in sys.modules:
        return sys.modules[_NAME]
    path = Path(__file__).resolve().parents[1] / "src" / "pursue_index" / "release" / "bytes_registry.py"
    spec = importlib.util.spec_from_file_location(_NAME, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[_NAME] = module
    loaded = False
    try:
        spec.loader.exec_module(module)
        loaded = True
    finally:
        if not loaded:
            sys.modules.pop(_NAME, None)
    return module


registry_lines = _load().registry_lines
