"""Replaces klayout/__init__.py: dbcore, libcore, rdbcore and laycore are in the same file as tlcore."""
import sys
from importlib.machinery import ExtensionFileLoader
from importlib.util import module_from_spec, spec_from_file_location

from . import tlcore

for _name in ("dbcore", "libcore", "rdbcore", "laycore"):
    _full = f"{__name__}.{_name}"
    _spec = spec_from_file_location(_full, tlcore.__file__, loader=ExtensionFileLoader(_full, tlcore.__file__))
    _module = module_from_spec(_spec)
    sys.modules[_full] = _module
    _spec.loader.exec_module(_module)
    globals()[_name] = _module

from .tl import __version__  # noqa: E402,F401
