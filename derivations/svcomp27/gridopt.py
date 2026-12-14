"""cands.py optimum with every candidate cap on a grid of GRID seconds (2026-11-19).

    GRID=10 python -I gridopt.py optimum NAME --tools ... --decisions ... --table T --freeze F --out DIR

Replaces core._cap_of_ticks, through which every candidate cap passes (also caps_expressible and the fast
engine): an answer time t becomes the least multiple of GRID that is >= max(15, ceil(t)), or uncapped at the
budget. Between grid points a cap admits the same answers, so the least grid cap above each answer time is the
complete candidate set: the fit stays exact over grid caps. The minimum cap is 15 rounded up to the grid."""
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cands as K  # noqa: E402  (imports the optimizer's core)
import core  # noqa: E402

g = int(os.environ["GRID"])


def grid_cap(t, B=core.B, min_cap=15.0):
    c = max(min_cap, -(-int(t) // core.TICKS))
    c = math.ceil(c / g) * g
    return B if c >= B - 1 else float(c)


core._cap_of_ticks = grid_cap
K.EXTRA_PROV.update(cap_grid_s=g, wrapper=__file__)
K.main(sys.argv[1:])
