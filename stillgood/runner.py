"""Child process that runs one agent: python -m stillgood.runner URL MODULE_OR_FILE:NAME"""

from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path


def load(spec: str):
    where, _, name = spec.rpartition(":")
    if not where:
        raise SystemExit(f"{spec!r} should look like package.module:function or path/to/file.py:function")
    if where.endswith(".py"):
        sys.path.insert(0, str(Path(where).resolve().parent))
        found = importlib.util.spec_from_file_location("agent_under_test", where)
        module = importlib.util.module_from_spec(found)
        found.loader.exec_module(module)
    else:
        sys.path.insert(0, "")
        module = importlib.import_module(where)
    return getattr(module, name)


if __name__ == "__main__":
    from .client import RemoteEnv

    load(sys.argv[2])(RemoteEnv(sys.argv[1]))
