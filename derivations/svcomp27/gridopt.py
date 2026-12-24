"""Runs cands.py with caps that are multiples of GRID seconds.

    GRID=5 python -I gridopt.py optimum --tools ... --decisions ... --table T --out DIR

Replaces core._cap_of_ticks, through which every candidate cap passes (also caps_expressible and the fast engine). The
candidate cap of an answer at time t is the least multiple of GRID that is at least max(15, ceil(t)), or no cap near the
budget. As with whole seconds, other multiples of GRID could add at most core.burn_bound to the optimum, by the argument
in optimizer/PROOFS.md, "A candidate cap admits its answer"."""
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
