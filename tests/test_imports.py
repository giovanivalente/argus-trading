from __future__ import annotations

import importlib

MODULES = [
    "argus",
    "argus.cli",
    "argus.config",
    "argus.logging_setup",
    "argus.mt5_connection",
    "argus.vision",
    "argus.math",
    "argus.oracle",
    "argus.sniper",
]


def test_each_module_imports_in_isolation():
    for name in MODULES:
        importlib.import_module(name)


def test_stub_modules_expose_their_signatures():
    import argus.math as math_mod
    import argus.oracle as oracle_mod
    import argus.sniper as sniper_mod
    import argus.vision as vision_mod

    assert callable(vision_mod.fetch_candles)
    assert callable(vision_mod.align_multitimeframe)
    assert callable(math_mod.detect_order_blocks)
    assert callable(math_mod.detect_fvg)
    assert callable(math_mod.detect_choch)
    assert callable(oracle_mod.request_approval)
    assert callable(sniper_mod.compute_sl_and_size)
    assert callable(sniper_mod.place_order)
