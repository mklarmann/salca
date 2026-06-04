"""Pytest helpers for testing SALCA functions in isolation.

The SALCA modules import ``salcaconnector`` and call ``create_salca_context()``
at import time, so they cannot be imported directly without the SALCAfuture
database. To unit-test the *pure* helper functions (which only depend on numpy /
the standard library), this helper extracts a single top-level function from a
module's source via the ``ast`` module and executes only that definition in a
clean namespace — without running the module-level database setup.
"""

from __future__ import annotations

import ast
import textwrap
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parents[1]


def load_function(module_relpath: str, func_name: str, namespace: dict | None = None) -> Callable[..., Any]:
    """Extract and compile a single top-level function from a SALCA module.

    Parameters
    ----------
    module_relpath:
        Path to the module relative to the repository root,
        e.g. ``"SALCAnitrate/SALCAnitrate_field.py"``.
    func_name:
        Name of the top-level function to extract.
    namespace:
        Optional globals to make available to the function (e.g. ``{"np": numpy}``).

    Returns
    -------
    The compiled function object.
    """
    source = (REPO_ROOT / module_relpath).read_text(encoding="utf-8")
    tree = ast.parse(source)

    func_node = None
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == func_name:
            func_node = node
            break
    if func_node is None:
        raise ValueError(f"function {func_name!r} not found in {module_relpath}")

    func_source = ast.get_source_segment(source, func_node)
    if func_source is None:  # pragma: no cover - very old Python
        raise RuntimeError("ast.get_source_segment returned None (needs Python 3.8+)")

    ns: dict[str, Any] = dict(namespace or {})
    exec(textwrap.dedent(func_source), ns)  # noqa: S102 - trusted in-repo source
    return ns[func_name]
