"""Make the stdlib-only library `pytenda` importable for the library tests.

The library lives at custom_components/tenda_ch7/pytenda. Importing it as
custom_components.tenda_ch7.pytenda would pull in the Home Assistant parts of
the integration, so the tests import it as a top-level `pytenda` instead.

It is loaded by explicit path rather than by putting the integration folder on
sys.path. That folder also holds Home Assistant platform modules with
stdlib-colliding names (for example select.py), and a path entry would let them
shadow the real stdlib modules (select, ...) that pytenda imports. Loading only
the package by path avoids that.
"""

import importlib.util
import os
import sys

_PKG = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "custom_components", "tenda_ch7", "pytenda",
)

if "pytenda" not in sys.modules:
    _spec = importlib.util.spec_from_file_location(
        "pytenda",
        os.path.join(_PKG, "__init__.py"),
        submodule_search_locations=[_PKG],
    )
    _module = importlib.util.module_from_spec(_spec)
    sys.modules["pytenda"] = _module
    _spec.loader.exec_module(_module)
