from __future__ import annotations

import importlib

# math/oracle/sniper saem da lista na F1: ainda nao tem arquivo.
# Cada fase futura (F2/F4/F5) re-adiciona o seu modulo aqui.
MODULES = [
    "argus",
    "argus.cli",
    "argus.config",
    "argus.logging_setup",
    "argus.mt5_connection",
    "argus.vision",
]


def test_each_module_imports_in_isolation():
    for name in MODULES:
        importlib.import_module(name)


def test_stub_modules_expose_their_signatures():
    import argus.vision as vision_mod

    assert callable(vision_mod.fetch_candles)
    assert callable(vision_mod.align_multitimeframe)
