from __future__ import annotations

import importlib
import pkgutil
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Dict, Iterable, Optional

if TYPE_CHECKING:  # pragma: no cover
    from services.extract import ExtractedSignals

Builder = Callable[["ExtractedSignals"], dict]

_registry: Dict[str, Builder] = {}
_discovered = False
_lock = threading.Lock()
_loaded_external: set[str] = set()


def register(schema_type: str) -> Callable[[Builder], Builder]:
    """Decorator used by schema builder modules to register a schema type."""

    def decorator(fn: Builder) -> Builder:
        _registry[schema_type] = fn
        return fn

    return decorator


def _discover_builtin() -> None:
    global _discovered
    if _discovered:
        return

    import services.schemas as pkg

    for module_info in pkgutil.iter_modules(pkg.__path__, prefix=pkg.__name__ + "."):
        # Import each module to trigger decorators
        importlib.import_module(module_info.name)

    _discovered = True


def load_plugins(extra_paths: Optional[Iterable[str]] = None) -> None:
    """Load built-in schema builders and optionally extra plugin paths."""

    with _lock:
        _discover_builtin()
        if not extra_paths:
            return

        for raw_path in extra_paths:
            if not raw_path:
                continue
            path = Path(raw_path).expanduser()
            if not path.is_dir():
                continue
            resolved = str(path.resolve())
            if resolved not in sys.path:
                sys.path.insert(0, resolved)

            for module_info in pkgutil.iter_modules([resolved]):
                name = module_info.name
                if name in _loaded_external:
                    continue
                importlib.import_module(name)
                _loaded_external.add(name)


def build(schema_type: str, signals: object) -> Optional[dict]:
    """Return JSON-LD for the given schema type if a builder exists."""

    builder = _registry.get(schema_type)
    if not builder:
        return None
    return builder(signals)


def registry_snapshot() -> Dict[str, Builder]:
    """Expose a shallow copy of the registry for diagnostics/testing."""

    return dict(_registry)


