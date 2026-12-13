"""Typography, metric layout and plotting primitives at the printed size."""
from pathlib import Path
import json
import os
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt, font_manager
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.colors import LinearSegmentedColormap

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "figures"
WIDTH = 143.4/25.4*72
BLUE, RED, TEAL = "#22558A", "#C0452B", "#087A71"
INK, GREY, GRID, PALE = "#172837", "#637386", "#DAE3EB", "#F2F6F8"
CITIES = ["Winterswijk", "Manhattan", "Amsterdam", "Utrecht", "Rotterdam"]
# Match the font embedded by Impress when rendering the PowerPoint plates.
# An optional directory can point to the LibreOffice TrueType collection.
extra=os.environ.get("FIGURE_FONT_DIR")
if extra:
    for path in sorted(Path(extra).glob("LiberationSans-*.ttf")):
        font_manager.fontManager.addfont(str(path))
plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Liberation Sans", "Arial", "DejaVu Sans"],
    "font.size": 8.6, "pdf.fonttype": 42, "pdf.use14corefonts": False,
    "text.color": INK, "axes.labelcolor": INK, "axes.edgecolor": GREY, "axes.labelsize": 8.7,
    "axes.spines.right": False, "axes.spines.top": False, "axes.linewidth": .65,
    "axes.axisbelow": True, "axes.labelpad": 3.5, "xtick.color": INK, "ytick.color": INK,
    "xtick.major.size": 2.6, "ytick.major.size": 2.6, "xtick.major.width": .65, "ytick.major.width": .65,
    "xtick.major.pad": 3, "ytick.major.pad": 3, "legend.frameon": False, "legend.fontsize": 8.5,
    "legend.handletextpad": .55, "legend.columnspacing": 1.7, "legend.handlelength": 1.6,
    "hatch.linewidth": .48, "lines.solid_capstyle": "round", "savefig.dpi": 450,
    "path.simplify": False,
})


def dataset(stem):
    file, = (ROOT/"results").glob("*/"+stem+"*.json")
    return json.loads(file.read_text(encoding="utf-8"))


def sheet(height):
    f = plt.figure(figsize=(WIDTH/72,height/72),facecolor="white")
    f.height = height
    return f


def axes(f,x,y,w,h):
    return f.add_axes([x/WIDTH,1-(y+h)/f.height,w/WIDTH,h/f.height])


def note(f,x,y,s,**kw):
    f.text(x/WIDTH,1-y/f.height,s,va='center',**kw)


def head(f,x,y,s):
    note(f,x,y,s,weight="bold",size=9.5)


def grid(a,axis='y'):
    a.grid(axis=axis,lw=.55,c=GRID)


def clean(a):
    for spine in a.spines.values():
        spine.set_visible(False)
    a.tick_params(length=0)


def legend(f,x,y,handles,labels,**kw):
    f.legend(handles,labels,ncols=len(handles),loc='center',borderaxespad=0,
             bbox_to_anchor=(x/WIDTH,1-y/f.height),**kw)


def dot(c,mark='o',filled=True,ms=4.8,ls="",lw=1.25):
    return Line2D([],[],ls=ls,lw=lw,c=c,marker=mark,mec=c,mew=1,mfc=c if filled else "white",ms=ms)


def save(f,name):
    OUTPUT.mkdir(parents=True,exist_ok=True)
    f.savefig(OUTPUT/(name+".pdf"),metadata={"CreationDate": None, "Title": name})
    plt.close(f)
