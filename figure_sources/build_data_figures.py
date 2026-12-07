"""Generate Figures 4, 5, 6, 7, 8 deterministically from archived benchmark
JSON datasets (Suites 1-5).
Exact print width: 143.4 mm (5.64567 in = 406.488 PDF pt), embedded at 1.0000x in interact.cls.
Unified visual style: Times New Roman / STIXGeneral >= 8.0 pt, consistent 6-color semantic palette,
ZERO overlaps, ZERO sub-8pt text spans.
"""
import json
from fractions import Fraction
from collections import defaultdict
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.colors import LinearSegmentedColormap

BASE = Path(__file__).resolve().parent.parent
OUT_DIR = str(BASE / "figures")
RES = str(BASE / "results")

# Unified Transportmetrica A semantic palette
C_ROAD = "#46515A"
C_ROAD_L = "#8C98A4"
C_PHYS = "#1B4F72"      # Physical exact P / PACE-Opt v4 (V5)
C_PHYS_L = "#5A8BB0"
C_HUB = "#B85014"       # Conservative Q / edge-drop
C_HUB_L = "#E08E5A"
C_REPAIR = "#19745B"    # Safe physical replay / minimum repair / zero-IP
C_DANGER = "#A42838"    # Two-sided distortion / correlated reliability leak
C_SNAP = "#C88A00"      # Optimistic false economy / Model I
C_DARK = "#1F2429"
C_MUTED = "#59636E"
C_GRID = "#E4E8EC"

CITIES = ["Winterswijk", "Manhattan", "Amsterdam", "Utrecht", "Rotterdam"]
CITY_SHORT = {"Winterswijk": "Wint.", "Manhattan": "Manh.", "Amsterdam": "Amst.",
              "Utrecht": "Utr.", "Rotterdam": "Rott."}

W_IN = 143.4 / 25.4  # 5.64567 in

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "STIXGeneral", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "axes.edgecolor": "#7A848E",
    "axes.linewidth": 0.6,
    "xtick.labelsize": 8.0,
    "ytick.labelsize": 8.0,
    "axes.labelsize": 8.2,
})


def load_json(rel):
    with open(f"{RES}/{rel}", "r", encoding="utf-8") as f:
        return json.load(f)


def clean_ax(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(direction="out", length=3, width=0.6, color="#7A848E")


# ==============================================================================
# FIG. 4: Street-network morphology and hub cost premiums (Option 4A)
# 143.4 x 96.0 mm
# ==============================================================================
def build_fig04():
    morph = load_json("suite1_core/network_morphology.json")["rows"]
    minc = load_json("suite1_core/exp1_mincost_v4.json")["rows"]
    rad = load_json("suite1_core/exp3_radius_v4.json")["rows"]

    m_by_city = {r["city"]: r for r in morph}
    prem_by_city = defaultdict(list)
    for r in minc:
        p = r["runs"]["PACE-Opt"]["objective"]
        q = r["runs"]["Hub-Opt"]["objective"]
        prem_by_city[r["spec"]["city"]].append(100.0 * (q - p) / p)

    fig = plt.figure(figsize=(W_IN, 96.0 / 25.4), dpi=300, facecolor="white")

    # Upper row (a) & (b): generous headroom for titles + dedicated legends!
    ax_a = fig.add_axes([0.155, 0.522, 0.365, 0.340])
    ax_b = fig.add_axes([0.555, 0.522, 0.425, 0.340], sharey=ax_a)
    # Lower row (c): generous clearance above ax_c2 y-label so zero touch with (c) title!
    ax_c1 = fig.add_axes([0.115, 0.105, 0.380, 0.236])
    ax_c2 = fig.add_axes([0.595, 0.105, 0.385, 0.236])

    y_pos = np.arange(len(CITIES))[::-1]

    # --- Panel (a): Paired morphology dot-dumbbell ---
    for i, c in enumerate(CITIES):
        y = y_pos[i]
        ow = 100.0 * m_by_city[c]["one_way_arc_fraction"]
        pnm = 100.0 * m_by_city[c]["parallel_divided_proxy"]["private_non_mutual_share"]
        ax_a.plot([min(ow, pnm), max(ow, pnm)], [y, y], color=C_ROAD_L, lw=1.1, zorder=2)
        ax_a.scatter([ow], [y], s=32, marker="o", facecolor=C_ROAD, edgecolor="white", lw=0.5, zorder=4,
                     label="One-way arcs (%)" if i == 0 else None)
        ax_a.scatter([pnm], [y], s=34, marker="s", facecolor="white", edgecolor=C_PHYS, lw=1.25, zorder=5,
                     label="Non-mutual sites (%)" if i == 0 else None)
        if c == "Amsterdam":
            ax_a.text(ow + 2.5, y, "80.3 / 78.5%", fontsize=8.0, color=C_PHYS, va="center", ha="left", fontweight="bold")
        elif c == "Manhattan":
            ax_a.text(pnm - 2.5, y, "29.3%", fontsize=8.0, color=C_PHYS, va="center", ha="right", fontweight="bold")
            ax_a.text(ow + 2.5, y, "74.1%", fontsize=8.0, color=C_ROAD, va="center", ha="left")

    ax_a.set_yticks(y_pos)
    ax_a.set_yticklabels(CITIES, fontsize=8.2, color=C_DARK)
    ax_a.set_xlim(-4, 122)
    ax_a.set_xticks([0, 25, 50, 75, 100])
    ax_a.set_ylim(-0.6, 4.6)
    ax_a.set_xlabel("Share of arcs or 20 m sites (%)", fontsize=8.1, labelpad=2.5)
    ax_a.grid(axis="x", color=C_GRID, lw=0.5, zorder=0)
    clean_ax(ax_a)

    fig.text(0.020, 0.945, r"$\mathbf{(a)}$ Street-network morphology", fontsize=8.8, color=C_DARK, va="bottom", ha="left")
    ax_a.legend(loc="lower left", bbox_to_anchor=(-0.38, 1.02), ncol=2, frameon=False,
                fontsize=8.0, handletextpad=0.25, columnspacing=0.65)

    # --- Panel (b): 90 certified Min-Cost hub premiums strip + city median ---
    for i, c in enumerate(CITIES):
        y = y_pos[i]
        vals = sorted(prem_by_city[c])
        jit_alt = np.array([((-1) ** k) * (0.022 * ((k + 1) // 2)) for k in range(len(vals))])
        ax_b.scatter(vals, y + jit_alt, s=18, marker="o", facecolor="#FDF3EC",
                     edgecolor=C_HUB, lw=0.7, alpha=0.92, zorder=3)
        med = float(np.median(vals))
        ax_b.plot([med, med], [y - 0.30, y + 0.30], color=C_HUB, lw=1.9, solid_capstyle="round", zorder=5)
        if c == "Manhattan":
            ax_b.text(med + 2.5, y + 0.22, "med 0.0%", fontsize=8.0, color=C_HUB, fontweight="bold", va="bottom", ha="left")
        elif c == "Amsterdam":
            ax_b.text(med + 2.5, y + 0.22, "med 11.3%", fontsize=8.0, color=C_HUB, fontweight="bold", va="bottom", ha="left")
            ax_b.text(max(vals) - 1.0, y - 0.24, "75.7%", fontsize=8.0, color=C_MUTED, va="top", ha="right")
        else:
            ax_b.text(med + 2.5, y + 0.22, f"{med:.1f}%", fontsize=8.0, color=C_MUTED, va="bottom", ha="left")

    ax_b.axvline(0.0, color=C_ROAD_L, lw=0.7, ls="--", zorder=1)
    ax_b.set_xlim(-4, 83)
    ax_b.set_xticks([0, 20, 40, 60, 80])
    ax_b.set_xlabel("Certified Min-Cost hub premium (%)", fontsize=8.1, labelpad=2.5)
    plt.setp(ax_b.get_yticklabels(), visible=False)
    ax_b.tick_params(axis="y", length=0)
    ax_b.grid(axis="x", color=C_GRID, lw=0.5, zorder=0)
    clean_ax(ax_b)

    fig.text(0.555, 0.945, r"$\mathbf{(b)}$ Min-Cost hub premiums ($n = 90$)", fontsize=8.8, color=C_DARK, va="bottom", ha="left")
    h_pt = plt.Line2D([], [], marker="o", ls="none", ms=4.5, mfc="#FDF3EC", mec=C_HUB, mew=0.8, label="Certified case")
    h_md = plt.Line2D([], [], color=C_HUB, lw=1.9, label="City median")
    ax_b.legend(handles=[h_pt, h_md], loc="lower left", bbox_to_anchor=(-0.03, 1.02), ncol=2,
                frameon=False, fontsize=8.0, handlelength=1.1, handletextpad=0.35, columnspacing=0.85)

    # --- Panel (c): Footprint radius sensitivity (r = 15, 20, 30, 50 m; 30/radius) ---
    radii = [15, 20, 30, 50]
    strict_cnt, med_prem = [], []
    for rr in radii:
        sub = [r for r in rad if r["spec"]["radius"] == rr]
        prems = [100.0 * (r["runs"]["Hub-Opt"]["objective"] - r["runs"]["PACE-Opt"]["objective"]) /
                 r["runs"]["PACE-Opt"]["objective"] for r in sub]
        strict_cnt.append(sum(1 for x in prems if x > 1e-12))
        med_prem.append(float(np.median(prems)))

    ax_c1.plot(radii, strict_cnt, color=C_HUB, lw=1.3, marker="o", ms=5.0,
               mfc=C_HUB, mec="white", mew=0.6, zorder=4)
    for x, y in zip(radii, strict_cnt):
        dy = -3.0 if x == 50 else 1.8
        ax_c1.text(x, y + dy, f"{y}/30", fontsize=8.0, color=C_HUB, fontweight="bold",
                   ha="center", va="bottom" if dy > 0 else "top")
    ax_c1.set_xlim(11, 55)
    ax_c1.set_ylim(14, 33)
    ax_c1.set_xticks(radii)
    ax_c1.set_xticklabels([f"{r}" for r in radii])
    ax_c1.set_yticks([15, 20, 25, 30])
    ax_c1.set_xlabel("Site footprint radius $r$ (m)", fontsize=8.1, labelpad=2.5)
    ax_c1.set_ylabel("Strict premiums (/30)", fontsize=8.1, labelpad=3.0)
    ax_c1.grid(axis="y", color=C_GRID, lw=0.5, zorder=0)
    clean_ax(ax_c1)

    ax_c2.plot(radii, med_prem, color=C_HUB, lw=1.3, ls="--", marker="s", ms=4.8,
               mfc="white", mec=C_HUB, mew=1.1, zorder=4)
    for x, y in zip(radii, med_prem):
        dy = -3.8 if x == 50 else 2.2
        ax_c2.text(x, y + dy, f"{y:.1f}%", fontsize=8.0, color=C_DARK, fontweight="bold",
                   ha="center", va="bottom" if dy > 0 else "top")
    ax_c2.set_xlim(11, 55)
    ax_c2.set_ylim(0, 33)
    ax_c2.set_xticks(radii)
    ax_c2.set_xticklabels([f"{r}" for r in radii])
    ax_c2.set_yticks([0, 10, 20, 30])
    ax_c2.set_xlabel("Site footprint radius $r$ (m)", fontsize=8.1, labelpad=2.5)
    ax_c2.set_ylabel("Median premium (%)", fontsize=8.1, labelpad=3.0)
    ax_c2.grid(axis="y", color=C_GRID, lw=0.5, zorder=0)
    clean_ax(ax_c2)

    fig.text(0.020, 0.382, r"$\mathbf{(c)}$ Footprint-radius monotonicity across $r \in \{15, 20, 30, 50\}$ m ($n = 120$ certified cases)",
             fontsize=8.8, color=C_DARK, va="bottom", ha="left")

    out_pdf = f"{OUT_DIR}/fig04_morphology_premiums.pdf"
    out_png = f"{OUT_DIR}/fig04_morphology_premiums_preview.png"
    fig.savefig(out_pdf, facecolor="white")
    fig.savefig(out_png, dpi=300, facecolor="white")
    plt.close(fig)
    print("SAVED:", out_pdf)


# ==============================================================================
# FIG. 5: Equal-budget demand loss & two-sided spatial distortion (Option 5B)
# 143.4 x 102.0 mm
# ==============================================================================
def build_fig05():
    eq = load_json("suite1_core/exp2_maxcov_equal_v4.json")["rows"]
    gr = load_json("suite1_core/exp2_maxcov_gravity_v4.json")["rows"]
    sp = load_json("suite2_spatial/spatial_matrix_v4.json")

    fig = plt.figure(figsize=(W_IN, 102.0 / 25.4), dpi=300, facecolor="white")
    ax_a = fig.add_axes([0.095, 0.565, 0.375, 0.365])
    ax_b = fig.add_axes([0.565, 0.565, 0.415, 0.365])
    # Dedicated strip for (c) title at 0.452, (c) legend at 0.446 (upper left), bars in [0.090, 0.375]
    ax_c = fig.add_axes([0.095, 0.090, 0.885, 0.285])

    # --- Panel (a): ECDFs ---
    def plot_ecdf(ax, vals, color, ls, label):
        s = np.sort(np.asarray(vals, dtype=float))
        n = len(s)
        f0 = np.sum(s <= 1e-12) / n
        xs, ys = [0.0, 0.0], [0.0, f0]
        uniq, counts = np.unique(s[s > 1e-12], return_counts=True)
        cum = f0
        for u, cnt in zip(uniq, counts):
            xs.extend([u, u])
            ys.extend([cum, cum + cnt / n])
            cum += cnt / n
        xs.append(90.0)
        ys.append(1.0)
        ax.plot(xs, ys, color=color, lw=1.35, ls=ls, label=label, zorder=4)

    eq_pcts = [r["coverage_loss_pct"] for r in eq]
    gr_pcts = [r["coverage_loss_pct"] for r in gr]
    plot_ecdf(ax_a, eq_pcts, C_HUB, "--", "Equal-weight (27/80 > 0)")
    plot_ecdf(ax_a, gr_pcts, C_HUB, "-", "Gravity-weighted (49/80 > 0)")

    gr_max_rel = max(gr, key=lambda r: r["coverage_loss_pct"])
    gr_max_abs = max(gr, key=lambda r: r["coverage_loss"])
    y_rel = sum(1 for v in gr_pcts if v <= gr_max_rel["coverage_loss_pct"]) / len(gr_pcts)
    y_abs = sum(1 for v in gr_pcts if v <= gr_max_abs["coverage_loss_pct"]) / len(gr_pcts)

    ax_a.scatter([gr_max_rel["coverage_loss_pct"], gr_max_abs["coverage_loss_pct"]],
                 [y_rel, y_abs], s=26, color=C_DANGER, edgecolor="white", lw=0.6, zorder=6)
    ax_a.annotate("Max abs.: 857 units\n(Rott., 34.7%)",
                  xy=(gr_max_abs["coverage_loss_pct"], y_abs),
                  xytext=(36.0, 0.57), fontsize=8.0, color=C_DANGER, ha="left", va="top",
                  arrowprops=dict(arrowstyle="-|>", color=C_DANGER, lw=0.75, mutation_scale=6.5))
    ax_a.annotate("Max rel.: 81.4%",
                  xy=(gr_max_rel["coverage_loss_pct"], y_rel),
                  xytext=(46.0, 0.80), fontsize=8.0, color=C_DANGER, fontweight="bold", ha="left", va="top",
                  arrowprops=dict(arrowstyle="-|>", color=C_DANGER, lw=0.75, mutation_scale=6.5))

    ax_a.set_xlim(-2, 90)
    ax_a.set_ylim(0, 1.04)
    ax_a.set_xticks([0, 20, 40, 60, 80])
    ax_a.set_yticks([0.0, 0.25, 0.5, 0.75, 1.0])
    ax_a.set_xlabel("Relative physical coverage loss (%)", fontsize=8.1, labelpad=2.5)
    ax_a.set_ylabel("Empirical CDF ($n = 80$ each)", fontsize=8.1, labelpad=3.0)
    ax_a.grid(color=C_GRID, lw=0.5, zorder=0)
    clean_ax(ax_a)
    fig.text(0.020, 0.948, r"$\mathbf{(a)}$ Fixed-budget Hub-Opt loss", fontsize=8.8, color=C_DARK, va="bottom", ha="left")
    ax_a.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="none",
                framealpha=0.90, fontsize=8.0, handlelength=1.4, handletextpad=0.35, borderpad=0.2)

    # --- Panel (b): 99/100 Certified Spatial Coarsening Quadrant Scatter ---
    cert_rows = [r for r in sp["rows"] if r["selected_plan_optimality_certified"]]
    x_vals = [r["model_optimum"] - r["baseline"]["zP"] for r in cert_rows]
    y_vals = [r["physical_leaks"] for r in cert_rows]
    x_min, x_max = min(x_vals) - 6, max(x_vals) + 6
    y_max = max(y_vals) + 3.0

    ax_b.add_patch(mpatches.Rectangle((0.0, 0.5), x_max, y_max - 0.5,
                                      facecolor="#FAECEE", edgecolor="none", zorder=0))
    ax_b.axvline(0.0, color=C_DARK, lw=0.75, ls="--", zorder=2)
    ax_b.axhline(0.5, color=C_DARK, lw=0.75, ls="--", zorder=2)

    style_map = {
        "cluster-absorb": dict(marker="s", s=24, facecolor=C_DANGER, edgecolor="white", lw=0.55, label="cluster-absorb", z=5),
        "edge-drop":      dict(marker="o", s=22, facecolor=C_HUB, edgecolor="white", lw=0.55, label="edge-drop", z=4),
        "snap-nearest":   dict(marker="^", s=26, facecolor=C_SNAP, edgecolor="#333333", lw=0.6, label="snap-nearest", z=4),
        "snap-both":      dict(marker="v", s=26, facecolor="#F2C84B", edgecolor="#333333", lw=0.6, label="snap-both", z=4),
    }

    buckets = defaultdict(list)
    for r in cert_rows:
        buckets[(r["representation"], r["model_optimum"] - r["baseline"]["zP"], r["physical_leaks"])].append(r)

    for (rep, dx, lk), group in buckets.items():
        st = style_map[rep]
        ms_eff = st["s"] + 8.0 * (len(group) - 1)
        ax_b.scatter([dx], [lk], s=ms_eff, marker=st["marker"], facecolor=st["facecolor"],
                     edgecolor=st["edgecolor"], lw=st["lw"], zorder=st["z"])

    # Clean uniform-size legend handles for (b)
    b_handles = [
        plt.Line2D([], [], marker=style_map[k]["marker"], ls="none", ms=5.2,
                   mfc=style_map[k]["facecolor"], mec=style_map[k]["edgecolor"],
                   mew=0.7, label=style_map[k]["label"])
        for k in ("cluster-absorb", "edge-drop", "snap-nearest", "snap-both")
    ]

    ax_b.text(x_max - 1.5, y_max - 1.0, "21/40 cluster-absorb\ncostlier & leaking",
              fontsize=8.0, color=C_DANGER, fontweight="bold", ha="right", va="top",
              bbox=dict(boxstyle="round,pad=0.18", fc="white", ec=C_DANGER, lw=0.55, alpha=0.92))
    ax_b.text(x_min + 2.0, 20.5, "False economy\n(20/20 snap)",
              fontsize=8.0, color="#7A5200", ha="left", va="top")
    ax_b.text(x_max - 1.5, -0.6, "0/40 edge-drop leaks",
              fontsize=8.0, color=C_HUB, ha="right", va="top")

    ax_b.set_xlim(x_min, x_max)
    ax_b.set_ylim(-3.2, y_max)
    ax_b.set_yticks([0, 5, 10, 15, 20, 25])
    ax_b.set_xlabel("Initial cost bias (coarse − exact $P$)", fontsize=8.1, labelpad=2.5)
    ax_b.set_ylabel("Physical OD leaks (/25)", fontsize=8.1, labelpad=2.5)
    ax_b.grid(color=C_GRID, lw=0.5, zorder=1)
    clean_ax(ax_b)
    fig.text(0.510, 0.948, r"$\mathbf{(b)}$ Two-sided spatial distortion ($n = 99$)", fontsize=8.8, color=C_DARK, va="bottom", ha="left")
    ax_b.legend(handles=b_handles, loc="lower left", bbox_to_anchor=(0.01, 0.13), ncol=1, frameon=True,
                facecolor="white", edgecolor="#D8DEE4", framealpha=0.92,
                fontsize=8.0, handletextpad=0.30, labelspacing=0.18, borderpad=0.25)

    # --- Panel (c): 5-City Prox-Hetero (r=R=20 m) Repaired Net Cost Stacked Bars ---
    ed_raw, ca_raw, ca_rep, z_phys = [], [], [], []
    for c in CITIES:
        r_ed = [r for r in sp["rows"] if r["city"] == c and r["regime"] == "Prox" and r["R"] == 20 and r["representation"] == "edge-drop"][0]
        r_ca = [r for r in sp["rows"] if r["city"] == c and r["regime"] == "Prox" and r["R"] == 20 and r["representation"] == "cluster-absorb"][0]
        ed_raw.append(r_ed["model_optimum"])
        ca_raw.append(r_ca["model_optimum"])
        ca_rep.append(r_ca["minimum_repair"])
        z_phys.append(r_ed["baseline"]["zP"])

    x = np.arange(len(CITIES))
    bw = 0.28
    sep = 0.04
    ax_c.bar(x - bw / 2 - sep, ed_raw, width=bw, color=C_HUB, edgecolor=C_HUB, lw=0.6,
             label="edge-drop (0 leaks)", zorder=3)
    ax_c.bar(x + bw / 2 + sep, ca_raw, width=bw, color=C_DANGER, edgecolor=C_DANGER, lw=0.6,
             label="cluster-absorb init.", zorder=3)
    ax_c.bar(x + bw / 2 + sep, ca_rep, bottom=ca_raw, width=bw, color=C_REPAIR,
             edgecolor="#104C3B", lw=0.6, hatch="////", label="Physical repair (+Δ)", zorder=3)

    for i in range(len(CITIES)):
        ax_c.plot([x[i] - 0.39, x[i] + 0.39], [z_phys[i], z_phys[i]], color=C_PHYS,
                  lw=1.5, ls="--", zorder=5, label="Exact physical opt" if i == 0 else None)
        dx_l = -0.05 if CITIES[i] == "Manhattan" else 0.0
        dx_r = 0.09 if CITIES[i] == "Manhattan" else 0.02
        ax_c.text(x[i] - bw / 2 - sep + dx_l, ed_raw[i] + 2.5, f"{ed_raw[i]}",
                  fontsize=8.0, color=C_HUB, fontweight="bold", ha="center", va="bottom")
        net_ca = ca_raw[i] + ca_rep[i]
        lbl_ca = f"{ca_raw[i]}+{ca_rep[i]}={net_ca}" if ca_rep[i] > 0 else f"{net_ca}"
        ax_c.text(x[i] + bw / 2 + sep + dx_r, net_ca + 2.5, lbl_ca,
                  fontsize=8.0, color=C_DANGER if ca_rep[i] > 0 else C_DARK, fontweight="bold", ha="center", va="bottom")

    ax_c.set_xticks(x)
    ax_c.set_xticklabels([f"{c}\n(P = {z_phys[i]})" for i, c in enumerate(CITIES)], fontsize=8.1)
    ax_c.set_ylim(0, 152)
    ax_c.set_yticks([0, 40, 80, 120])
    ax_c.set_ylabel("Deployed net cost", fontsize=8.2, labelpad=3.0)
    ax_c.grid(axis="y", color=C_GRID, lw=0.5, zorder=0)
    clean_ax(ax_c)

    fig.text(0.020, 0.440, r"$\mathbf{(c)}$ Five-city Prox-Hetero ($r = R = 20$ m): certified initial cost + exact physical repair",
             fontsize=8.8, color=C_DARK, va="bottom", ha="left")
    hc, lc = ax_c.get_legend_handles_labels()
    fig.legend(hc, lc, loc="upper left", bbox_to_anchor=(0.065, 0.436), ncol=4, frameon=False,
               fontsize=8.0, handlelength=1.15, handletextpad=0.35, columnspacing=0.9)

    out_pdf = f"{OUT_DIR}/fig05_budget_spatial_distortion.pdf"
    out_png = f"{OUT_DIR}/fig05_budget_spatial_distortion_preview.png"
    fig.savefig(out_pdf, facecolor="white")
    fig.savefig(out_png, dpi=300, facecolor="white")
    plt.close(fig)
    print("SAVED:", out_pdf)


# ==============================================================================
# FIG. 6: Hub inflation across detour-bounded route sets (Option 6A)
# 143.4 x 88.0 mm
# ==============================================================================
def build_fig06():
    dm = load_json("suite4_detour/detour_matrix_v4.json")["rows"]
    fa = load_json("suite4_detour/finite_detour_audit_v4.json")["theorem_6"]

    opt = {}
    for r in dm:
        th = "inf" if r["theta"] is None or str(r["theta"]) == "inf" else f"{float(r['theta']):.2f}"
        opt[(r["workload"], r["city"], th, r["representation"])] = r["solve"]["optimal"]

    fig = plt.figure(figsize=(W_IN, 88.0 / 25.4), dpi=300, facecolor="white")
    ax_a = fig.add_axes([0.095, 0.475, 0.415, 0.395])
    ax_b = fig.add_axes([0.555, 0.475, 0.425, 0.395], sharey=ax_a)
    ax_c = fig.add_axes([0.135, 0.085, 0.845, 0.230])

    fin_thetas = [1.15, 1.30, 1.50, 2.00]
    x_inf = 2.30
    city_styles = {
        "Winterswijk": dict(color="#59636E", ls=":",  marker="o", mfc="white", ms=4.6),
        "Manhattan":   dict(color="#C88A00", ls="-.", marker="s", mfc="white", ms=4.5),
        "Amsterdam":   dict(color=C_HUB,     ls="-",  marker="D", mfc=C_HUB,   ms=4.6),
        "Utrecht":     dict(color="#8C3308", ls="--", marker="^", mfc="#8C3308", ms=5.0),
        "Rotterdam":   dict(color=C_DANGER,  ls="-",  marker="v", mfc="white", ms=5.0),
    }

    for ax, wk, title in [
        (ax_a, "Prox-Hetero", r"$\mathbf{(a)}$ Prox-Hetero"),
        (ax_b, "Esc-Hetero",  r"$\mathbf{(b)}$ Esc-Hetero"),
    ]:
        ax.axhline(1.0, color=C_ROAD_L, lw=0.75, ls="--", zorder=1)
        ax.axvline(2.14, color="#9AA4AE", lw=0.75, ls=":", zorder=1)
        for c in CITIES:
            st = city_styles[c]
            ys_fin = [opt[(wk, c, f"{th:.2f}", "Q")] / opt[(wk, c, f"{th:.2f}", "P")] for th in fin_thetas]
            y_inf = opt[(wk, c, "inf", "Q")] / opt[(wk, c, "inf", "P")]
            ax.plot(fin_thetas, ys_fin, color=st["color"], ls=st["ls"], lw=1.15,
                    marker=st["marker"], ms=st["ms"], mfc=st["mfc"], mec=st["color"], mew=0.9,
                    label=c, zorder=4)
            ax.plot([x_inf], [y_inf], color=st["color"], ls="none",
                    marker=st["marker"], ms=st["ms"] + 0.3, mfc=st["mfc"], mec=st["color"], mew=0.95, zorder=5)

        ax.set_xlim(1.08, 2.44)
        ax.set_ylim(0.95, 1.94)
        ax.set_xticks([1.15, 1.30, 1.50, 2.00, x_inf])
        ax.set_xticklabels(["1.15", "1.30", "1.50", "2.00", r"$\infty$"], fontsize=8.0)
        ax.set_xlabel(r"Detour tolerance $\theta$", fontsize=8.1, labelpad=2.5)
        ax.grid(axis="y", color=C_GRID, lw=0.5, zorder=0)
        clean_ax(ax)
        ax.text(0.0, 1.03, title, transform=ax.transAxes, fontsize=8.7, color=C_DARK, va="bottom", ha="left")

    ax_a.set_ylabel("Hub / physical cost ratio", fontsize=8.2, labelpad=3.0)
    plt.setp(ax_b.get_yticklabels(), visible=False)
    # Pooled +15% callout placed cleanly in open upper-right whitespace of (a) with zero curve overlap!
    ax_a.text(1.52, 1.91, "At +15% (pooled):\n9/10 strict inflation\n(max 1.68×)",
              fontsize=8.0, color=C_HUB, fontweight="bold", ha="left", va="top",
              bbox=dict(boxstyle="round,pad=0.16", fc="#FDF3EC", ec=C_HUB, lw=0.55))

    handles, labels = ax_a.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.53, 0.995),
               ncol=5, frameon=False, fontsize=8.0, handlelength=1.6, handletextpad=0.3, columnspacing=0.9)

    # --- Panel (c): Constructed 5-vertex non-monotone witness (1 -> 11 -> 1) ---
    nm = fa["nonmonotone_on_prespecified_grid"]["enumerated"]
    lbls = [f"+{int(round((e['L'] - 100)))}% ($L={e['L']}$)" for e in nm]
    rats = [int(e["ratio"]) for e in nm]
    zps = [e["zP"] for e in nm]
    zqs = [e["zQ"] for e in nm]

    xc = np.arange(len(nm))
    ax_c.bar(xc, rats, width=0.44, color=[C_PHYS_L, C_HUB, C_PHYS_L],
             edgecolor=[C_PHYS, C_HUB, C_PHYS], lw=0.75, zorder=3)
    ax_c.axhline(1.0, color=C_ROAD_L, lw=0.7, ls="--", zorder=2)
    for i, (rv, zp, zq) in enumerate(zip(rats, zps, zqs)):
        ax_c.text(xc[i], rv + 0.55, f"ratio = {rv}×  (P={zp}, Q={zq})",
                  fontsize=8.0, color=C_HUB if rv > 1 else C_DARK, fontweight="bold" if rv > 1 else "normal",
                  ha="center", va="bottom")

    ax_c.set_xticks(xc)
    ax_c.set_xticklabels(lbls, fontsize=8.1)
    ax_c.set_ylim(0, 14.8)
    ax_c.set_yticks([0, 5, 10])
    ax_c.set_ylabel("Hub / physical ratio", fontsize=8.1, labelpad=3.0)
    ax_c.grid(axis="y", color=C_GRID, lw=0.5, zorder=0)
    clean_ax(ax_c)
    fig.text(0.020, 0.340, r"$\mathbf{(c)}$ Constructed 5-vertex non-monotone witness (Thm. 5, $M=10$: ratio $1 \to 11 \to 1$)",
             fontsize=8.7, color=C_DARK, va="bottom", ha="left")

    out_pdf = f"{OUT_DIR}/fig06_detour_inflation.pdf"
    out_png = f"{OUT_DIR}/fig06_detour_inflation_preview.png"
    fig.savefig(out_pdf, facecolor="white")
    fig.savefig(out_png, dpi=300, facecolor="white")
    plt.close(fig)
    print("SAVED:", out_pdf)


# ==============================================================================
# FIG. 7: Correlated site-level reliability failure (Option 7A)
# 143.4 x 96.0 mm
# ==============================================================================
def build_fig07():
    r3 = load_json("suite3_reliability/reliability_matrix_v4.json")["rows"]
    r4 = load_json("suite4_detour/detour_reliability_v4.json")["rows"]

    fig = plt.figure(figsize=(W_IN, 96.0 / 25.4), dpi=300, facecolor="white")
    # Title at 0.948, legend at 0.942 (upper left), ax_a in [0.565, 0.878], lower row lifted to 0.105 (zero bottom ink clipping!)
    ax_a = fig.add_axes([0.220, 0.568, 0.720, 0.308])
    ax_b = fig.add_axes([0.165, 0.108, 0.345, 0.332])
    ax_c = fig.add_axes([0.555, 0.108, 0.345, 0.332])
    cax  = fig.add_axes([0.922, 0.108, 0.018, 0.332])

    order_6 = [
        ("Rotterdam", "Esc"),
        ("Amsterdam", "Prox"),
        ("Manhattan", "Esc"),
        ("Utrecht", "Esc"),
        ("Amsterdam", "Esc"),
        ("Winterswijk", "Esc"),
    ]
    row_lookup = {(r["city"], r["regime"]): r for r in r3 if r["radius"] == 20 and r["target"] == "p95"}
    y6 = np.arange(len(order_6))[::-1]

    ax_a.axvline(5.0, color=C_DARK, lw=0.85, ls="--", zorder=2)
    ax_a.text(5.7, 5.55, "5% target", fontsize=8.0, color=C_DARK, va="top", ha="left")

    for i, (c, reg) in enumerate(order_6):
        y = y6[i]
        rep = row_lookup[(c, reg)]["P_port"]["replay"]
        p_m1 = 100.0 * float(Fraction(rep["worst_escape"]["port"]))
        p_m2 = 100.0 * float(Fraction(rep["worst_escape"]["site"]))
        ratio = p_m2 / p_m1
        ax_a.plot([p_m1, p_m2], [y, y], color=C_ROAD_L, lw=1.2, zorder=3)
        ax_a.scatter([p_m1], [y], s=36, marker="o", facecolor=C_SNAP, edgecolor="#333333", lw=0.8, zorder=5,
                     label="Model I claim (per-port)" if i == 0 else None)
        ax_a.scatter([p_m2], [y], s=42, marker="D", facecolor=C_DANGER, edgecolor="white", lw=0.6, zorder=6,
                     label="Model II replay (per-site)" if i == 0 else None)
        if ratio > 1.05:
            ax_a.text(p_m2 + 1.0, y, f"{p_m1:.1f}% → {p_m2:.0f}% ({ratio:.1f}×)",
                      fontsize=8.0, color=C_DANGER if ratio >= 4.9 else C_DARK,
                      fontweight="bold" if ratio >= 4.9 else "normal", va="center", ha="left")
        else:
            ax_a.text(p_m2 + 1.0, y, f"{p_m2:.1f}% (1.0×)", fontsize=8.0, color=C_REPAIR, va="center", ha="left")

    ax_a.set_yticks(y6)
    ax_a.set_yticklabels([f"{c} {reg}" for c, reg in order_6], fontsize=8.1, color=C_DARK)
    ax_a.set_xlim(0, 51.0)
    ax_a.set_xticks([0, 5, 10, 20, 30, 40])
    ax_a.set_ylim(-0.6, 5.75)
    ax_a.set_xlabel("Worst-case OD escape probability (%)", fontsize=8.2, labelpad=2.5)
    ax_a.grid(axis="x", color=C_GRID, lw=0.5, zorder=0)
    clean_ax(ax_a)
    fig.text(0.020, 0.945, r"$\mathbf{(a)}$ Worst-case escape blowup of certified 20 m, 95% Model-I plans under correlated replay",
             fontsize=8.7, color=C_DARK, va="bottom", ha="left")
    ha, la = ax_a.get_legend_handles_labels()
    fig.legend(ha, la, loc="upper left", bbox_to_anchor=(0.20, 0.942), ncol=2, frameon=False,
               fontsize=8.0, handletextpad=0.30, columnspacing=1.2)

    # --- Panels (b) & (c): 5 cities x 4 detour thresholds heatmaps (/25) ---
    thetas_hm = ["1.15", "1.30", "1.50", "inf"]
    th_labels = ["1.15", "1.30", "1.50", r"$\infty$"]
    hm_p95 = np.zeros((5, 4), dtype=int)
    hm_k2 = np.zeros((5, 4), dtype=int)

    for r in r4:
        th = "inf" if r["theta"] is None or str(r["theta"]) == "inf" else f"{float(r['theta']):.2f}"
        if th not in thetas_hm:
            continue
        ci = CITIES.index(r["city"])
        ti = thetas_hm.index(th)
        if r["representation"] == "p95":
            hm_p95[ci, ti] = r["audit"]["site_leaks"]
        elif r["representation"] == "k2":
            hm_k2[ci, ti] = r["audit"]["site_leaks"]

    cmap_cr = LinearSegmentedColormap.from_list("WhiteToCrimson", ["#FFFFFF", "#F8DCE0", "#D97583", C_DANGER])

    for ax, mat, title, show_y in [
        (ax_b, hm_p95, r"$\mathbf{(b)}$ 95% target: correlated failures", True),
        (ax_c, hm_k2,  r"$\mathbf{(c)}$ $\kappa=2$ target: distinct-site failures", False),
    ]:
        im = ax.imshow(mat, cmap=cmap_cr, vmin=0, vmax=25, aspect="auto", interpolation="nearest")
        ax.set_xticks(np.arange(4))
        ax.set_xticklabels(th_labels, fontsize=8.1)
        ax.set_yticks(np.arange(5))
        if show_y:
            ax.set_yticklabels(CITIES, fontsize=8.1, color=C_DARK)
        else:
            ax.set_yticklabels([])
            ax.tick_params(axis="y", length=0)
        ax.set_xticks(np.arange(-0.5, 4, 1), minor=True)
        ax.set_yticks(np.arange(-0.5, 5, 1), minor=True)
        ax.grid(which="minor", color="white", linestyle="-", linewidth=1.2)
        ax.tick_params(which="minor", bottom=False, left=False)
        for i in range(5):
            for j in range(4):
                v = int(mat[i, j])
                txt_col = "white" if v >= 13 else C_DARK
                ax.text(j, i, f"{v}", fontsize=8.3, fontweight="bold" if v > 0 else "normal",
                        color=txt_col, ha="center", va="center")
        ax.set_xlabel(r"Detour tolerance $\theta$ (Esc-Unit)", fontsize=8.1, labelpad=2.5)
        ax.text(0.0, 1.03, title, transform=ax.transAxes, fontsize=8.6, color=C_DARK, va="bottom", ha="left")
        for sp in ax.spines.values():
            sp.set_color("#B6C0C9")
            sp.set_linewidth(0.6)

    cb = fig.colorbar(im, cax=cax)
    cb.set_ticks([0, 5, 10, 15, 20, 25])
    cb.ax.tick_params(labelsize=8.0, length=2.5)
    cb.set_label("Failed ODs (/25)", fontsize=8.1, labelpad=2.5)
    cb.outline.set_linewidth(0.55)
    cb.outline.set_edgecolor("#7A848E")

    out_pdf = f"{OUT_DIR}/fig07_reliability_failure.pdf"
    out_png = f"{OUT_DIR}/fig07_reliability_failure_preview.png"
    fig.savefig(out_pdf, facecolor="white")
    fig.savefig(out_png, dpi=300, facecolor="white")
    plt.close(fig)
    print("SAVED:", out_pdf)


# ==============================================================================
# FIG. 8: Same-host solver ablation & scaling frontier (Option 8B)
# 143.4 x 100.0 mm
# ==============================================================================
def build_fig08():
    abl = load_json("suite5_engine/ablation_v4_30.json")["rows"]
    scl = load_json("suite5_engine/scaling_v4_33.json")["rows"]

    fig = plt.figure(figsize=(W_IN, 105.0 / 25.4), dpi=300, facecolor="white")
    ax_a = fig.add_axes([0.088, 0.545, 0.370, 0.315])
    ax_b = fig.add_axes([0.620, 0.545, 0.360, 0.365])
    ax_c1 = fig.add_axes([0.088, 0.104, 0.415, 0.262])
    ax_c2 = fig.add_axes([0.555, 0.104, 0.425, 0.262], sharey=ax_c1)

    # --- Panel (a): 30-instance ablation survival curve (V0..V5, 180 s cap) ---
    v_styles = [
        ("V5", C_PHYS,     "-",  1.65, "V5 (29)"),
        ("V4", C_DARK,     "--", 1.15, "V4 (30)"),
        ("V2", C_ROAD_L,   "-.", 0.95, "V2 (21)"),
        ("V3", "#8E9AA6",  ":",  0.95, "V3 (20)"),
        ("V0", C_HUB_L,    "-",  0.95, "V0 (19)"),
        ("V1", "#C0C8D0",  "--", 0.90, "V1 (19)"),
    ]
    for ver, col, ls, lw, lbl in v_styles:
        times = sorted([r["runs"][ver]["wall_s"] for r in abl if r["runs"][ver]["status"] == "optimal"])
        xs, ys = [0.25], [0]
        for idx, t in enumerate(times, 1):
            xs.extend([t, t])
            ys.extend([idx - 1, idx])
        xs.append(180.0)
        ys.append(len(times))
        ax_a.plot(xs, ys, color=col, ls=ls, lw=lw, label=lbl, zorder=5 if ver == "V5" else 3)

    ax_a.axvline(180.0, color=C_DANGER, lw=0.7, ls=":", zorder=2)
    # Direct clean callout for V5 zero-IP closures in open upper-left space (zero curve occlusion!)
    ax_a.annotate("V5: 16/30\nzero-IP", xy=(4.0, 15.0), xytext=(0.30, 23.5),
                  fontsize=8.0, color=C_PHYS, fontweight="bold", ha="left", va="center",
                  arrowprops=dict(arrowstyle="-|>", color=C_PHYS, lw=0.75, mutation_scale=6.5))

    ax_a.set_xscale("log")
    ax_a.set_xlim(0.25, 220)
    ax_a.set_xticks([0.5, 2, 10, 60, 180])
    ax_a.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
    ax_a.set_xticklabels(["0.5", "2", "10", "60", "180"])
    ax_a.set_ylim(0, 32)
    ax_a.set_yticks([0, 10, 20, 30])
    ax_a.set_xlabel("Wall-clock time (s, log scale)", fontsize=8.1, labelpad=2.5)
    ax_a.set_ylabel("Certified cases (/30)", fontsize=8.1, labelpad=2.5)
    ax_a.grid(color=C_GRID, lw=0.5, zorder=0)
    clean_ax(ax_a)
    fig.text(0.020, 0.950, r"$\mathbf{(a)}$ Same-host ablation ($n = 30$)", fontsize=8.7, color=C_DARK, va="bottom", ha="left")
    # Dedicated legend cleanly ABOVE ax_a (zero curve occlusion!)
    ax_a.legend(loc="lower left", bbox_to_anchor=(-0.14, 1.02), ncol=3, frameon=False,
                fontsize=8.0, handlelength=0.95, handletextpad=0.22,
                columnspacing=0.45, labelspacing=0.16, borderpad=0.05)

    # --- Panel (b): All 8 shared-timeout frontier instances [LB, UB] tightening (V4 vs V5) ---
    shared = []
    for r in scl:
        v4, v5 = r["runs"]["V4"], r["runs"]["V5"]
        if v4["status"] != "optimal" and v5["status"] != "optimal":
            sp = r["spec"]
            if sp["city"] == "Grid":
                if sp["part"] == "5b_phase":
                    p_lbl = r["id"].split("_")[-1]
                    name = f"Grid Prox $p$={p_lbl}"
                else:
                    name = f"Grid Esc $N$={sp['grid_n']}"
            else:
                name = f"{CITY_SHORT[sp['city']]} Prox Q{sp['queries']}"
            shared.append((name, v4["bound"], v4["objective"], v5["bound"], v5["objective"]))

    y8 = np.arange(len(shared))[::-1]
    for i, (name, lb4, ub4, lb5, ub5) in enumerate(shared):
        y = y8[i]
        ax_b.plot([lb4, ub4], [y + 0.17, y + 0.17], color=C_ROAD_L, lw=1.35, ls="--", zorder=3)
        ax_b.scatter([lb4, ub4], [y + 0.17, y + 0.17], s=18, marker="s", facecolor="white",
                     edgecolor=C_ROAD, lw=0.8, zorder=4, label="V4 [LB, UB]" if i == 0 else None)
        ax_b.plot([lb5, ub5], [y - 0.17, y - 0.17], color=C_PHYS, lw=1.7, ls="-", zorder=5)
        ax_b.scatter([lb5, ub5], [y - 0.17, y - 0.17], s=20, marker="o", facecolor=C_PHYS,
                     edgecolor="white", lw=0.5, zorder=6, label="V5 [LB, UB]" if i == 0 else None)
        ax_b.text(max(ub4, ub5) + 5.0, y, f"{ub4-lb4}→{ub5-lb5}", fontsize=8.0, color=C_PHYS,
                  fontweight="bold", va="center", ha="left")

    ax_b.set_yticks(y8)
    ax_b.set_yticklabels([s[0] for s in shared], fontsize=8.0, color=C_DARK)
    ax_b.set_xlim(10, 218)
    ax_b.set_xticks([20, 60, 100, 140, 180])
    ax_b.set_ylim(-0.65, len(shared) - 0.35)
    ax_b.set_xlabel("Objective bounds [LB, UB] (gap Δ)", fontsize=8.1, labelpad=2.5)
    ax_b.grid(axis="x", color=C_GRID, lw=0.5, zorder=0)
    clean_ax(ax_b)
    fig.text(0.490, 0.950, r"$\mathbf{(b)}$ 8/8 shared timeouts tightened", fontsize=8.7, color=C_DARK, va="bottom", ha="left")
    ax_b.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="#D8DEE4",
                framealpha=0.92, fontsize=8.0, handletextpad=0.3, borderpad=0.22)

    # --- Panel (c1): Urban Esc OD Scaling Q = 10..200 ---
    qs = [10, 25, 50, 100, 200]
    ax_c1.axhline(240.0, color=C_DANGER, lw=0.75, ls=":", zorder=2)

    for method, col, ls, lw in [("V5", C_PHYS, "-", 1.35), ("V4", C_ROAD, "--", 1.0), ("Naive-Benders", C_HUB, ":", 1.0)]:
        med_y, cens_x = [], []
        for q in qs:
            sub = [r["runs"][method] for r in scl if r["spec"]["part"] == "5a" and r["spec"]["regime"] == "Esc" and r["spec"]["queries"] == q]
            if all(u["status"] == "optimal" for u in sub):
                med_y.append(float(np.median([u["wall_s"] for u in sub])))
            else:
                med_y.append(np.nan)
                cens_x.append(q)
        lbl = "V5 (PACE-Opt v4)" if method == "V5" else ("V4" if method == "V4" else "Naive-Benders")
        ax_c1.plot(qs, med_y, color=col, ls=ls, lw=lw, marker="o" if method == "V5" else ("s" if method == "V4" else "d"),
                   ms=4.3, mfc=col if method == "V5" else "white", mec=col, mew=0.85, label=lbl, zorder=4)
        if method == "V5":
            for q in qs:
                for u_row in [r for r in scl if r["spec"]["part"] == "5a" and r["spec"]["regime"] == "Esc" and r["spec"]["queries"] == q]:
                    ax_c1.scatter([q], [u_row["runs"]["V5"]["wall_s"]], s=14, color=C_PHYS_L, alpha=0.65, zorder=3)
        if cens_x:
            ax_c1.scatter(cens_x, [240.0] * len(cens_x), s=32, marker="^", facecolor="white",
                          edgecolor=col, lw=0.95, zorder=6)

    ax_c1.set_yscale("log")
    ax_c1.set_ylim(0.18, 420)
    ax_c1.set_yticks([0.3, 1, 10, 60, 240])
    ax_c1.set_yticklabels(["0.3", "1", "10", "60", "240"])
    ax_c1.set_xscale("log")
    ax_c1.set_xticks(qs)
    ax_c1.set_xticklabels([str(q) for q in qs])
    ax_c1.set_xlabel(r"Urban Esc OD pairs $m = |\mathcal{Q}|$ (3-city median)", fontsize=8.1, labelpad=2.5)
    ax_c1.set_ylabel("Wall time (s, log)", fontsize=8.1, labelpad=2.5)
    ax_c1.grid(color=C_GRID, lw=0.5, zorder=0)
    clean_ax(ax_c1)
    ax_c1.text(10.8, 170, "240 s cap", fontsize=8.0, color=C_DANGER, va="top", ha="left")
    ax_c1.text(195, 0.28, "V5 vs V4:\n3.40× faster", fontsize=8.0, color=C_PHYS, fontweight="bold",
               ha="right", va="bottom", bbox=dict(boxstyle="round,pad=0.15", fc="#EBF3F9", ec=C_PHYS, lw=0.5))

    # --- Panel (c2): Synthetic Grid Esc N = 10..50 ---
    ns = [10, 15, 20, 30, 40, 50]
    ax_c2.axhline(240.0, color=C_DANGER, lw=0.75, ls=":", zorder=2)

    for method, col, ls, lw in [("V5", C_PHYS, "-", 1.35), ("V4", C_ROAD, "--", 1.0), ("Naive-Benders", C_HUB, ":", 1.0)]:
        ys, cx = [], []
        for n in ns:
            r = [row for row in scl if row["spec"]["part"] == "5b_size" and row["spec"]["grid_n"] == n][0]
            u = r["runs"][method]
            if u["status"] == "optimal":
                ys.append(u["wall_s"])
            else:
                ys.append(np.nan)
                cx.append(n)
        ax_c2.plot(ns, ys, color=col, ls=ls, lw=lw, marker="o" if method == "V5" else ("s" if method == "V4" else "d"),
                   ms=4.3, mfc=col if method == "V5" else "white", mec=col, mew=0.85, zorder=4)
        if cx:
            nudge = {"V5": -1.1, "V4": 0.0, "Naive-Benders": 1.1}[method]
            ax_c2.scatter([x + nudge for x in cx], [240.0] * len(cx), s=32, marker="^",
                          facecolor="white", edgecolor=col, lw=0.95, zorder=6)

    ax_c2.set_xticks(ns)
    ax_c2.set_xticklabels([str(n) for n in ns])
    ax_c2.set_xlim(7, 54)
    ax_c2.set_xlabel("Grid side length $N$ ($N \\times N$, Esc-Unit)", fontsize=8.1, labelpad=2.5)
    plt.setp(ax_c2.get_yticklabels(), visible=False)
    ax_c2.grid(color=C_GRID, lw=0.5, zorder=0)
    clean_ax(ax_c2)

    h_c, l_c = ax_c1.get_legend_handles_labels()
    h_cens = plt.Line2D([], [], marker="^", ls="none", ms=5.2, mfc="white", mec=C_DARK, mew=0.95, label="≥ 240 s timeout")
    fig.text(0.020, 0.428, r"$\mathbf{(c)}$ Same-host scaling across urban OD load and synthetic grid size (240 s cap)",
             fontsize=8.7, color=C_DARK, va="bottom", ha="left")
    fig.legend(handles=h_c + [h_cens], loc="upper left", bbox_to_anchor=(0.065, 0.424),
               ncol=4, frameon=False, fontsize=8.0, handlelength=1.4, handletextpad=0.3, columnspacing=0.9)

    out_pdf = f"{OUT_DIR}/fig08_solver_ablation_scaling.pdf"
    out_png = f"{OUT_DIR}/fig08_solver_ablation_scaling_preview.png"
    fig.savefig(out_pdf, facecolor="white")
    fig.savefig(out_png, dpi=300, facecolor="white")
    plt.close(fig)
    print("SAVED:", out_pdf)


if __name__ == "__main__":
    build_fig04()
    build_fig05()
    build_fig06()
    build_fig07()
    build_fig08()
