"""The shared outbound address check, ``src/pursue_index/address_class.py``, loaded by file path.

Importing it as ``pursue_index.address_class`` would run the package ``__init__`` and its
third-party deps first; the Wayback scripts run on a bare interpreter, so they load the leaf
directly. The asset scripts load it the same way so every caller runs the same code.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

#: The package's own module name. The path load is registered under it, so a later
#: ``import pursue_index.address_class`` finds this module and the exception classes are one.
_NAME = "pursue_index.address_class"


def _load():
    if _NAME in sys.modules:
        return sys.modules[_NAME]
    path = Path(__file__).resolve().parents[1] / "src" / "pursue_index" / "address_class.py"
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


_leaf = _load()
MAX_ADDRESSES_TRIED = _leaf.MAX_ADDRESSES_TRIED
NonPublicAddressError = _leaf.NonPublicAddressError
UnresolvedHostError = _leaf.UnresolvedHostError
is_public_address = _leaf.is_public_address
literal_address = _leaf.literal_address
public_addresses = _leaf.public_addresses
