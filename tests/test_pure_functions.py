"""Regression tests for pure SALCA helper functions.

These tests load individual functions in isolation (see ``conftest.load_function``)
so they run without the SALCAfuture database — only numpy / the standard library
are needed.

Some assertions are marked ``xfail`` because they document behaviour that is
fixed in separate, still-open pull requests. They will start passing (and should
then have the ``xfail`` marker removed) once those fixes are merged:
  - ``c_month`` ignoring its input   -> PR fixing #3
  - ``waterRegimeCode`` group_9 path -> PR fixing #6
"""

from __future__ import annotations

import numpy as np
import pytest

from conftest import load_function


# ---------------------------------------------------------------------------
# SALCAnitrate.c_month — remaps event months (Dec/Jan -> February) for the
# tillage N-mineralisation correction.
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def c_month():
    return load_function("SALCAnitrate/SALCAnitrate_field.py", "c_month", {"np": np})


@pytest.mark.xfail(reason="c_month currently ignores its input; fixed in the PR for #3", strict=False)
def test_c_month_uses_its_input(c_month):
    # c_month must transform the input rather than ignore it: a vector with month
    # codes 1, 12, 13 must be remapped to 2, 14, 14 (not returned as zeros).
    assert c_month([1, 12, 13]) == [2, 14, 14]


@pytest.mark.xfail(reason="c_month currently ignores its input; fixed in the PR for #3", strict=False)
def test_c_month_passes_through_other_months(c_month):
    # Months other than 1/12/13 are returned unchanged.
    assert c_month([3, 7, 24]) == [3, 7, 24]


# ---------------------------------------------------------------------------
# SALCAphosphor.waterRegimeCode — maps a soil water-regime group + depth to a
# one-letter code.
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def water_regime_code():
    return load_function(
        "SALCAphosphorus/SALCAphosphor.py", "waterRegimeCode", {"np": np}
    )


def test_water_regime_group_0_returns_zero(water_regime_code):
    # Stable behaviour (passes on current main).
    assert water_regime_code(50, "group_0") == 0


@pytest.mark.xfail(reason="group_9 path compares against ' z'; fixed in the PR for #6", strict=False)
def test_water_regime_group_9_returns_z(water_regime_code):
    # group_9 maps to ['z'] and must resolve to 'z' rather than raising in the
    # bound-interval branch.
    assert water_regime_code(50, "group_9") == "z"
