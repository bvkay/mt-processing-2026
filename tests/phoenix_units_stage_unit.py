# -*- coding: utf-8 -*-
"""
Unit test for the Phoenix units stage (`mt_workbench.phoenix._units_stage`)

mt-io's Phoenix chain carries one units stage between the coil or dipole and
the receiver curve. Older mt-io gives `v_to_mv` (V in, mV out, gain 1000,
the wrong way round); newer mt-io gives `mv_to_v` (mV in, V out, gain
1/1000). The workbench writes either as `phoenix_mv_to_v` of gain 1/1000,
so an archive does not depend on the mt-io version, and refuses any other
chain. Made-up chains; no recording is read.

Usage:
    python tests/phoenix_units_stage_unit.py

:license: MIT

**This test fails if**

1. either right form (old `v_to_mv` 1000 V -> mV, new `mv_to_v` 0.001
   mV -> V) is refused, or gives a stage other than `phoenix_mv_to_v` of
   gain 0.001, milliVolt in, Volt out, with the receiver-output comment, or
   the two forms give stages that differ in any field (`to_dict`);
2. the stage the installed mt-io's reader makes (`get_mv_to_v_filter` or
   `get_v_to_mv_filter`, whichever this mt-io has) is refused;
3. a wrong chain is accepted: `mv_to_v` of gain 1.0, 1e-6 or 1000;
   `v_to_mv` of gain 1.0 or 0.001; `mv_to_v` with its units the wrong way
   round; `v_to_mv` with mV -> V; both stages present; none present; or the
   message does not name the stages found;
4. the mutation check fails: `_units_stage` with the gain check removed
   must accept `mv_to_v` of gain 1000 (so check 3 can fail).
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

import mt_workbench  # noqa: E402
from mt_workbench import phoenix  # noqa: E402
from mt_metadata.timeseries.filters import CoefficientFilter  # noqa: E402


def stage(name: str, gain: float, units_in: str, units_out: str) -> CoefficientFilter:
    """Return a coefficient stage."""
    f = CoefficientFilter()
    f.name, f.gain, f.units_in, f.units_out = name, gain, units_in, units_out
    return f


def lowpass() -> CoefficientFilter:
    """Return a stand-in for the receiver curve (only its name matters here)."""
    return stage("mtu-5c_rmt03-j_666_lowpass_10000hz", 1.0, "Volt", "Volt")


def dipole() -> CoefficientFilter:
    """Return mt-io's own dipole stage, which the workbench drops."""
    return stage("dipole_100.00", 0.1, "milliVolt per kilometer", "milliVolt")


OLD = ("v_to_mv", 1000.0, "Volt", "milliVolt")
NEW = ("mv_to_v", 1.0e-3, "milliVolt", "Volt")


def test_right_forms():
    got = {}
    for label, form, chain in (("old", OLD, lambda s: [dipole(), s, lowpass()]),
                               ("new", NEW, lambda s: [dipole(), s, lowpass()])):
        out, replaced = phoenix._units_stage(chain(stage(*form)), "S ex")
        assert replaced is True, (label, replaced)
        assert out.name == "phoenix_mv_to_v" and abs(out.gain - 1e-3) < 1e-15, (label, out.name, out.gain)
        assert (str(out.units_in), str(out.units_out)) == ("milliVolt", "Volt"), (label, out.units_in, out.units_out)
        assert "recorded volts" in str(out.comments.value if hasattr(out.comments, "value") else out.comments), label
        got[label] = out.to_dict(single=True)
    assert got["old"] == got["new"], (got["old"], got["new"])
    print("  old v_to_mv (1000, V -> mV) and new mv_to_v (0.001, mV -> V) both written as the same "
          "phoenix_mv_to_v stage (0.001, mV -> V)")


def test_installed_reader_stage():
    from mt_io.phoenix.readers import base

    reader = base.TSReaderBase
    make = getattr(reader, "get_mv_to_v_filter", None) or getattr(reader, "get_v_to_mv_filter")
    made = make(None)
    out, _replaced = phoenix._units_stage([made, lowpass()], "S hx")
    assert out.name == "phoenix_mv_to_v", out.name
    print(f"  the installed mt-io's own stage ({made.name}, gain {made.gain:g}, {made.units_in} -> {made.units_out}) "
          f"accepted")


WRONG = {
    "mv_to_v gain 1.0": [stage("mv_to_v", 1.0, "milliVolt", "Volt")],
    "mv_to_v gain 1e-6": [stage("mv_to_v", 1.0e-6, "milliVolt", "Volt")],
    "mv_to_v gain 1000": [stage("mv_to_v", 1000.0, "milliVolt", "Volt")],
    "v_to_mv gain 1.0": [stage("v_to_mv", 1.0, "Volt", "milliVolt")],
    "v_to_mv gain 0.001": [stage("v_to_mv", 1.0e-3, "Volt", "milliVolt")],
    "mv_to_v units V -> mV": [stage("mv_to_v", 1.0e-3, "Volt", "milliVolt")],
    "v_to_mv units mV -> V": [stage("v_to_mv", 1000.0, "milliVolt", "Volt")],
    "both stages": [stage(*OLD), stage(*NEW)],
    "none": [],
}


def refusals(units_stage) -> list[str]:
    """Return the wrong chains `units_stage` accepts or refuses without naming what it found."""
    bad = []
    for label, stages in WRONG.items():
        chain = [dipole(), *stages, lowpass()]
        try:
            units_stage(chain, "S ey")
        except ValueError as exc:
            text = str(exc)
            if not all(f.name in text for f in chain) or "S ey" not in text:
                bad.append(f"{label}: message does not name the chain: {text}")
        else:
            bad.append(f"{label}: accepted")
    return bad


def test_wrong_chains_refused():
    bad = refusals(phoenix._units_stage)
    assert not bad, bad
    print(f"  {len(WRONG)} wrong chains refused, each message naming the stages found: {', '.join(WRONG)}")


def test_mutation():
    from mt_metadata.timeseries.filters import CoefficientFilter as CF

    def no_gain_check(chain, name):
        found = [f for f in chain if f.name in phoenix.MTIO_UNITS_STAGES]
        if len(found) == 1:
            out = CF()
            out.name, out.gain = phoenix.MV_TO_V, phoenix.MV_TO_V_GAIN
            return out, True
        raise ValueError(f"{name}: {[f.name for f in chain]}")

    bad = refusals(no_gain_check)
    assert any(b.startswith("mv_to_v gain 1000: accepted") for b in bad), bad
    print(f"  mutation (gain not checked) caught: {len(bad)} wrong chains accepted, e.g. {bad[0]}")


if __name__ == "__main__":
    print(f"mt_workbench from {mt_workbench.__file__}")
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    for test in tests:
        test()
        print(f"  ok  {test.__name__}")
    print(f"\nPASS  phoenix_units_stage_unit ({len(tests)} tests)")
