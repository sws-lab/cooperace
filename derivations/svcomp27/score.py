"""Scores the schedules of one or more directories written by cands.py or gridopt.py and writes each as a conf.

    python -I score.py TABLE OUTDIR DIR...

The conf of DIR is OUTDIR/svcomp27-opt-<name of DIR>.json. README.md, "Expected result", explains the columns."""
import json, os, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cands as K  # noqa: E402

INV = {c: n for n, c in K.L.V.items()}
D = K.data(sys.argv[1]); out = Path(sys.argv[2])
print(f"{'optimum':28s} {'robust':>7s} {'1.0':>7s} {'1.3':>7s} {'1.3p':>7s} {'1.5':>7s} {'wrong':>5s} {'h1.0':>7s} {'h1.3':>7s} {'hwrong':>6s} open")
for od in map(Path, sys.argv[3:]):
    j = json.loads((od / "fits.json").read_text())
    sc = [K.sched_unjson(x["sched"]) for x in j["fits"]]
    opn = sum(not c["exhaustive"] for x in j["fits"] for c in x["cert"].values())
    e = K.evaluate(D, sc[0]); r = K.heldout(D, sc[1:])
    f = out / f"svcomp27-opt-{od.name}.json"; f.write_text(json.dumps(K.build_conf(D, sc[0]), indent=4) + "\n")
    back = K.evaluate(D, D.parse(json.loads(f.read_text())))["robust"]
    print(f"{od.name:28s} {e['robust']:7.1f} {e['s10']:7.1f} {e['s13']:7.1f} {e['s13p']:7.1f} {e['s15']:7.1f} {len(e['wrong']):5d} "
          f"{r['h10']:7.1f} {r['h13']:7.1f} {len(r['hwrong']):6d} {opn}  (build conf re-scored {back:.1f})")
    for p, ph in sc[0].items():
        print(f"    {p:16s} " + " → ".join(f"{t} {c:.0f}{'' if len(v) == 2 else ' ' + '/'.join(sorted(INV[x] for x in v))}" for t, c, v in ph))
