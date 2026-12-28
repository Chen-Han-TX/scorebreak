"""Stand-ins that let a subnet's reward.py load without the bittensor package."""

import importlib
import sys
from contextlib import contextmanager
from types import ModuleType, SimpleNamespace


@contextmanager
def stubbed(**modules):
    """Put stand-in modules in place while reward.py is imported."""
    bittensor = ModuleType("bittensor")
    bittensor.logging = SimpleNamespace(info=lambda *_: None)
    made = {"bittensor": bittensor}
    for path, contents in modules.items():
        name = path.replace("__", ".")
        made[name] = ModuleType(name)
        made[name].__dict__.update(contents)
    before = {name: sys.modules.get(name) for name in made}
    sys.modules.update(made)
    try:
        yield
    finally:
        for name, module in before.items():
            if module is None:
                del sys.modules[name]
            else:
                sys.modules[name] = module


def load(name, **modules):
    with stubbed(**modules):
        return importlib.import_module(name)
