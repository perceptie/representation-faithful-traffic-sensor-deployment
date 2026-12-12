"""Common print dimensions and graphics conventions for the road network study."""
from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap

ROOT = Path(__file__).resolve().parents[1]
BLUE, ORANGE, TEAL = "#204979", "#B74613", "#007668"
INK, GREY, FAINT = "#162A3B", "#506272", "#DFE6EB"
CITIES = ["Winterswijk", "Manhattan", "Amsterdam", "Utrecht", "Rotterdam"]
plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
    "pdf.fonttype": 42, "font.size": 8.5, "axes.labelsize": 8.5,
    "axes.labelcolor": INK, "text.color": INK, "axes.edgecolor": GREY,
    "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": .65,
    "ytick.color": INK, "xtick.color": INK, "xtick.major.size": 2.6,
    "ytick.major.size": 2.6, "xtick.major.pad": 3, "ytick.major.pad": 3,
    "axes.axisbelow": True, "axes.labelpad": 4, "legend.frameon": False,
    "legend.fontsize": 8.3, "legend.handletextpad": .5, "legend.columnspacing": 1.3,
    "legend.handlelength": 1.6, "savefig.dpi": 450, "hatch.linewidth": .55,
})


def rows(stem):
    path, = (ROOT / "results").glob("*/" + stem + "*.json")
    return json.loads(path.read_text())["rows"]


def canvas(height):
    return plt.figure(figsize=(143.4 / 25.4, height / 25.4), facecolor="white")


def head(f, x, y, s):
    f.text(x, y, s, fontsize=9.35, weight="bold", va="top")


def grid(ax, which="y"):
    ax.grid(axis=which, color=FAINT, lw=.6)


def finish(f, name):
    f.savefig(ROOT / "figures" / (name + ".pdf"), metadata={"CreationDate": None})
    plt.close(f)


def matrix(ax, values, lo, hi, fmt, split=False):
    cmap = LinearSegmentedColormap.from_list("scale", ["#F2F6F8", "#B9D6DC", "#528BA2", "#163D66"])
    for i, row in enumerate(values):
        for j, v in enumerate(row):
            off = .16 if split and j == len(row) - 1 else 0
            p = (v-lo)/(hi-lo)
            ax.add_patch(plt.Rectangle((j+off+.01, i+.02), .98, .96, color=cmap(p), ec="none"))
            ax.text(j+off+.5, i+.5, fmt(v), ha="center", va="center",
                    color="white" if p > .61 else INK, fontsize=8.55)
    ax.set(xlim=(0,len(values[0])+.16*split), ylim=(len(values),0))
    ax.tick_params(length=0)
    ax.xaxis.tick_top()
    for sp in ax.spines.values():
        sp.set_visible(False)
