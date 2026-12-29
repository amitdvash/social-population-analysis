import importlib
from typing import Any


def load_function(path: str) -> Any:
    """Import the function at this dotted path now.

    Registries hold paths instead of functions, so a process loads only the modules it uses.
    """
    module_name, _, function_name = path.rpartition(".")
    return getattr(importlib.import_module(module_name), function_name)
