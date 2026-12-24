# /// script
# requires-python = ">=3.11"
# dependencies = ["pandas==3.1.2", "matplotlib==3.11.2"]
# ///
"""The paper's Fig. 1: the submitted schedule, step by step, with the verdicts each step delivers when it is replayed
on the final results. Writes schedule-sigma0.pdf next to this script.

    uv run paper/figures/schedule.py

Reads ../data/paper-numbers/sigma0-steps.tsv and sigma0-verdicts.tsv, and the names in ../data/components.tsv. LaTeX
sets the text; it needs the cm-super fonts.

One panel per property, one row per step in run order. The x axis is the component's own CPU time, logarithmic up to
SV-COMP's limit of 900 s. A pale track ends at the step's cap, which the label repeats. A dot is a cell the step
decides, moved vertically at random (fixed seed): filled if the verdict scores points, hollow if it scores none. The
right column gives the number of filled dots and the number of all dots of the step.
"""
from __future__ import annotations

import random
from pathlib import Path

import matplotlib

matplotlib.use("pdf")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.backends.backend_pdf import PdfFile  # noqa: E402
from matplotlib.ticker import FixedLocator, NullLocator  # noqa: E402

# Reproducible output: matplotlib names each subset of a Type 1 font (the fonts of LaTeX text) by hash() of a
# dict view, which differs from run to run. Hash the same characters as a frozenset instead.
_subset_prefix = PdfFile._get_subset_prefix
PdfFile._get_subset_prefix = staticmethod(lambda charset: _subset_prefix(frozenset(charset)))

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"

PROPERTIES = ["no-data-race", "unreach-call", "no-overflow", "valid-memsafety"]
XMIN, XMAX = 0.1, 900  # log axis: the fastest verdict takes 0.107 s; 900 s is SV-COMP's CPU-time limit

# One color per component in all panels.
COLOR = {"dartagnan": "#257de0", "deagle": "#6a4ce2", "goblint": "#ee7fac", "iekke": "#ec4647",
         "ikos-conc": "#f47230", "saf": "#f2a600", "theta": "#00b894", "ugemcutter": "#008a17"}
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"

# Layout in cm: two columns of panels, each a label column, the plot and a count column.
WIDTH, LABEL_W, COUNT_W, GAP = 12.2, 2.05, 1.2, 0.1
ROW_H, TITLE_H, AXIS_H, ROW_GAP = 0.29, 0.40, 0.36, 0.12
CM = 1 / 2.54


def tex(text: str) -> str:
    """Escape the characters LaTeX treats specially (all text is set by LaTeX)."""
    return "".join(TEX_ESCAPES.get(ch, ch) for ch in text)


TEX_ESCAPES = {"\\": r"\textbackslash{}", "%": r"\%", "_": r"\_", "&": r"\&", "#": r"\#", "$": r"\$",
               "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}


def main():
    steps = pd.read_csv(DATA / "paper-numbers" / "sigma0-steps.tsv", sep="\t")
    verdicts = pd.read_csv(DATA / "paper-numbers" / "sigma0-verdicts.tsv", sep="\t")
    names = pd.read_csv(DATA / "components.tsv", sep="\t").set_index("key")["short"].to_dict()
    # LaTeX sets all text in the paper's fonts: Computer Modern with T1 encoding (cm-super) at its design sizes.
    # Drawn at the text width, so the sizes are those on the page.
    plt.rcParams.update({"text.usetex": True, "text.latex.preamble": r"\usepackage[T1]{fontenc}",
                         "font.family": "serif", "font.size": 7, "axes.linewidth": 0.6})

    nmax = int(steps.groupby("property").size().max())
    plot_w = (WIDTH - GAP - 2 * (LABEL_W + COUNT_W)) / 2
    panel_h = nmax * ROW_H
    height = 2 * (AXIS_H + panel_h + TITLE_H) + ROW_GAP
    fig = plt.figure(figsize=(WIDTH * CM, height * CM))
    rng = random.Random(1)  # fixed vertical jitter of the dots

    for k, prop in enumerate(PROPERTIES):
        col, row = k % 2, k // 2
        left = col * (LABEL_W + plot_w + COUNT_W + GAP) + LABEL_W
        bottom = AXIS_H + (1 - row) * (panel_h + TITLE_H + ROW_GAP + AXIS_H)
        ax = fig.add_axes((left / WIDTH, bottom / height, plot_w / WIDTH, panel_h / height))
        ax.set_xscale("log")
        ax.set_xlim(XMIN, XMAX)
        ax.set_ylim(nmax - 0.5, -0.5)
        for x in (1, 10, 100):
            ax.axvline(x, color=GRID, linewidth=0.5, zorder=0)
        ylab = ax.get_yaxis_transform()
        st = steps[steps.property == prop].sort_values("step")
        for i, s in enumerate(st.itertuples()):
            c = COLOR[s.tool]
            # The cap: a pale track from the left edge, a tick at the cap.
            ax.plot([XMIN, s.cap], [i, i], color=c, linewidth=3.2, alpha=0.22, solid_capstyle="butt", zorder=1)
            ax.plot([s.cap, s.cap], [i - 0.38, i + 0.38], color=c, linewidth=1.1, zorder=2)
            # The verdicts the step delivers, at the component's CPU time: filled if they score, hollow if not.
            v = verdicts[(verdicts.property == prop) & (verdicts.step == s.step)]
            ys = [i + rng.uniform(-0.27, 0.27) for _ in range(len(v))]
            scored = (v.score > 0).tolist()
            dots = list(zip(v.cpu, ys, scored, strict=True))
            for hit, style in ((True, dict(s=1.4, color=c, edgecolors="none", alpha=0.8, zorder=3)),
                               (False, dict(s=3.2, facecolors="white", edgecolors=c, linewidths=0.5, zorder=4))):
                ax.scatter([x for x, _, sc in dots if sc == hit], [y for _, y, sc in dots if sc == hit], **style)
            # Steps that accept only `true` (Goblint; SAF in valid-memsafety) are not marked: neither component
            # gives a `false` verdict in that property.
            label = f"{tex(names[s.tool])} {s.cap}"
            ax.text(-0.03, i, label, transform=ylab, ha="right", va="center", color=INK)
            assert len(v) == s.decided
            ax.text(1.03, i, f"{sum(scored)}/{s.decided}", transform=ylab, ha="left", va="center", color=INK2)
        ax.text(-LABEL_W / plot_w, -0.62, rf"\textbf{{{tex(prop)}}}", transform=ylab, ha="left", va="bottom",
                fontsize=8, color=INK)
        for side in ("left", "right", "top"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(INK2)
        ax.set_yticks([])
        ax.xaxis.set_major_locator(FixedLocator([0.1, 1, 10, 100, 900]))
        ax.xaxis.set_minor_locator(NullLocator())
        ax.set_xticklabels(["0.1", "1", "10", "100", "900 s"])
        ax.tick_params(axis="x", length=2, width=0.6, color=INK2, labelcolor=INK2, pad=1.5)

    out = HERE / "schedule-sigma0.pdf"
    fig.savefig(out, metadata={"CreationDate": None, "Creator": None, "Producer": None})
    print(out)


if __name__ == "__main__":
    main()
