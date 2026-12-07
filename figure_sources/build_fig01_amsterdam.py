"""Build Fig. 1: One gantry, two carriageways (Amsterdam divided-arterial & cluster-absorption
witnesses + six-representation deployment cost audit).
Exact print width: 143.4 mm (5.64567 in = 406.488 PDF pt), height: 108.0 mm (4.2520 in).
All body text >= 8.0 pt at 1.0000x embedding in Transportmetrica A (interact.cls).
"""
import json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyArrowPatch, Circle, Polygon
from scipy.spatial import ConvexHull
from pathlib import Path
from PIL import Image

SRC_DIR = Path(__file__).resolve().parent
BASE = SRC_DIR.parent
OUT_DIR = BASE / "figures"
DATA_PATH = str(BASE / "results/suite2_spatial/fig1_amsterdam_v4.json")
BLENDER_PNG = str(SRC_DIR / "fig1a_gantry_blender.png")
OUT_PDF = str(OUT_DIR / "fig01_amsterdam_gantry.pdf")
OUT_PNG = str(SRC_DIR / "fig01_amsterdam_gantry_preview.png")

# Unified Transportmetrica A visual language
C_ROAD = "#46515A"
C_ROAD_LIGHT = "#B0B9C1"
C_PHYS = "#1B4F72"      # Physical exact P / Pi_PSCC
C_HUB = "#B85014"       # Conservative Q / edge-drop
C_REPAIR = "#19745B"    # Safe physical replay / minimum repair
C_DANGER = "#A42838"    # Two-sided distortion / leak
C_SNAP = "#C88A00"      # Optimistic false economy
C_DARK = "#1F2429"
C_MUTED = "#59636E"

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "STIXGeneral", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "axes.edgecolor": "#7A848E",
    "axes.linewidth": 0.6,
    "xtick.labelsize": 8.2,
    "ytick.labelsize": 8.2,
    "axes.labelsize": 8.4,
})

with open(DATA_PATH, "r", encoding="utf-8") as f:
    data = json.load(f)

W_IN = 143.4 / 25.4   # 5.64567 in
H_IN = 108.0 / 25.4   # 4.25197 in

fig = plt.figure(figsize=(W_IN, H_IN), dpi=300, facecolor="white")

# Clean non-overlapping vertical layout (total height = 108.0 mm):
# (a) Blender 3D gantry banner: y in [0.715, 0.990] (~29.7 mm)
ax_a = fig.add_axes([0.015, 0.720, 0.970, 0.270])
# (b, c) Real metric road panels: y in [0.348, 0.674]
ax_b = fig.add_axes([0.020, 0.348, 0.455, 0.326])
ax_c = fig.add_axes([0.525, 0.348, 0.455, 0.326])
# (d) City-wide cost bar chart: title at 0.305, legend in [0.258, 0.295], bars in [0.088, 0.248]
ax_d = fig.add_axes([0.245, 0.088, 0.735, 0.160])

HALO = dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.88)

# ==============================================================================
# PANEL (a): Blender 3D Isometric Divided-Carriageway ALPR Gantry + Vector Labels
# ==============================================================================
img = Image.open(BLENDER_PNG).convert("RGBA")
bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
comp = Image.alpha_composite(bg, img).convert("RGB")
ax_a.imshow(comp, aspect="auto", interpolation="lanczos", extent=[0, 100, 0, 100])
ax_a.set_xlim(0, 100)
ax_a.set_ylim(0, 100)
ax_a.axis("off")

ax_a.text(0.4, 98.0, r"$\mathbf{(a)}$ Divided-carriageway ALPR gantry", fontsize=9.2,
          color=C_DARK, va="top", ha="left")
ax_a.text(0.4, 83.5, "illustrative gantry (Zuiderzeeweg / S115 layout)",
          fontsize=8.0, style="italic", color=C_MUTED, va="top", ha="left")

# Clean callouts sitting ONLY in the white studio margins (zero road-text collisions!)
ax_a.annotate(
    "Physical median\n(no cross-transfer)",
    xy=(23.5, 22.5), xytext=(0.8, 56.5),
    fontsize=8.0, color=C_HUB, fontweight="bold", va="center", ha="left",
    arrowprops=dict(arrowstyle="-|>", color=C_HUB, lw=0.85, mutation_scale=7.5,
                    connectionstyle="arc3,rad=0.16"),
)
ax_a.annotate(
    "Shared overhead truss\n& dual camera pods",
    xy=(47.5, 75.5), xytext=(69.5, 86.0),
    fontsize=8.0, color=C_DARK, va="center", ha="left",
    arrowprops=dict(arrowstyle="-|>", color=C_ROAD, lw=0.75, mutation_scale=7.0,
                    connectionstyle="arc3,rad=-0.10"),
)
ax_a.annotate(
    "Site 1164: 1 purchase,\n2 directional ports",
    xy=(58.6, 13.5), xytext=(72.0, 13.0),
    fontsize=8.0, color=C_PHYS, fontweight="bold", va="center", ha="left",
    bbox=HALO,
    arrowprops=dict(arrowstyle="-|>", color=C_PHYS, lw=0.85, mutation_scale=7.5,
                    connectionstyle="arc3,rad=-0.06"),
)
# Crisp road-zone port tags positioned cleanly over the navy detection pads (clear of cars)
ax_a.text(41.8, 43.0, "Port 5962", fontsize=8.0, color="white", fontweight="bold",
          ha="center", va="center",
          bbox=dict(boxstyle="round,pad=0.12", fc=C_PHYS, ec="white", lw=0.5, alpha=0.92))
ax_a.text(58.5, 23.0, "Port 5958", fontsize=8.0, color="white", fontweight="bold",
          ha="center", va="center",
          bbox=dict(boxstyle="round,pad=0.12", fc=C_PHYS, ec="white", lw=0.5, alpha=0.92))

# ==============================================================================
# PANEL (b): Real Metric Zuiderzeeweg / S115 Divided Arterial Witness (OD 20)
# ==============================================================================
dw = data["divided_arterial_witness"]
dgeom = dw["geometry"]
dvmap = {v["vertex"]: v["xy_m"] for v in dgeom["road_vertices_and_ports"]}
d_arc_map = {(a["u"], a["v"]): np.array(a["geometry_xy_m"]) for a in dgeom["physical_arcs"]}

for r in dgeom["roads"]:
    pts = np.array(r["polyline_xy_m"])
    ax_b.plot(pts[:, 0], pts[:, 1], color=C_ROAD_LIGHT, lw=0.72, zorder=1, solid_capstyle="round")

site_d = dgeom["highlight_sites"][0]
cx_d, cy_d = site_d["center_xy_m"]
ax_b.add_patch(Circle((cx_d, cy_d), site_d["footprint_radius_m"], facecolor="#EDF4FA",
                      edgecolor=C_PHYS, lw=0.75, ls=(0, (3, 2)), alpha=0.55, zorder=2))

in_p, out_p = dw["in_port"], dw["out_port"]
for pt in site_d["ports"]:
    if pt["vertex"] not in (in_p, out_p):
        ax_b.scatter(pt["xy_m"][0], pt["xy_m"][1], s=14, marker="o",
                     facecolor="white", edgecolor=C_PHYS, lw=0.7, zorder=4)

def plot_path_edges(ax, nodes, arc_map, vmap, color, lw=1.55, ls="-", zorder=5):
    for u, v in zip(nodes[:-1], nodes[1:]):
        if (u, v) in arc_map:
            pts = arc_map[(u, v)]
        elif u in vmap and v in vmap:
            pts = np.array([vmap[u], vmap[v]])
        else:
            continue
        ax.plot(pts[:, 0], pts[:, 1], color=color, lw=lw, ls=ls, zorder=zorder, solid_capstyle="round")

plot_path_edges(ax_b, dw["physical_prefix"], d_arc_map, dvmap, C_PHYS, lw=1.65, zorder=5)
plot_path_edges(ax_b, dw["physical_suffix"], d_arc_map, dvmap, C_PHYS, lw=1.65, zorder=5)

p_in = np.array(dvmap[in_p])
p_out = np.array(dvmap[out_p])
p_pre0 = np.array(dvmap[dw["physical_prefix"][0]])
p_suf3 = np.array(dvmap[dw["physical_suffix"][3]])

ax_b.add_patch(FancyArrowPatch(
    tuple(p_pre0), tuple(p_in + (p_pre0 - p_in) * 0.25),
    arrowstyle="-|>", mutation_scale=8.5, color=C_PHYS, lw=1.2, zorder=6
))
ax_b.add_patch(FancyArrowPatch(
    tuple(p_out + (p_suf3 - p_out) * 0.25), tuple(p_out + (p_suf3 - p_out) * 0.88),
    arrowstyle="-|>", mutation_scale=8.5, color=C_PHYS, lw=1.2, zorder=6
))

# Model-only phantom hub transfer arc (5962 -> hub -> 5958)
ax_b.add_patch(FancyArrowPatch(
    tuple(p_in), tuple(p_out),
    arrowstyle="-|>", mutation_scale=9.0, color=C_HUB, lw=1.55,
    ls=(0, (3.2, 2.0)), connectionstyle="arc3,rad=-0.22", zorder=7
))

ax_b.scatter([p_in[0], p_out[0]], [p_in[1], p_out[1]], s=30, marker="o",
             facecolor=C_PHYS, edgecolor="white", lw=0.75, zorder=8)
ax_b.scatter([cx_d], [cy_d], s=32, marker="D", facecolor=C_HUB, edgecolor="white", lw=0.7, zorder=8)

ax_b.set_xlim(-32, 34)
ax_b.set_ylim(-27, 25)
ax_b.set_aspect("equal", adjustable="box")
ax_b.set_xticks([])
ax_b.set_yticks([])
for sp in ax_b.spines.values():
    sp.set_color("#B6C0C9")
    sp.set_linewidth(0.6)

ax_b.text(0.0, 1.035, r"$\mathbf{(b)}$ Zuiderzeeweg / S115: hub transfer",
          transform=ax_b.transAxes, fontsize=8.8, color=C_DARK, va="bottom", ha="left")

# Non-overlapping metric annotations with subtle white halos
ax_b.text(-30.5, 23.2, "Site 1164 ($r=20$ m)", fontsize=8.0, color=C_PHYS,
          va="top", ha="left", bbox=HALO, zorder=12)
ax_b.text(-30.5, 14.8, "178.73° opposing", fontsize=8.0, color=C_MUTED,
          va="top", ha="left", bbox=HALO, zorder=12)
ax_b.annotate("9.869 m\nphantom arc", xy=(0.5, -0.5), xytext=(12.2, 1.0),
              fontsize=8.0, color=C_HUB, fontweight="bold", va="center", ha="left",
              bbox=HALO, zorder=12,
              arrowprops=dict(arrowstyle="-|>", color=C_HUB, lw=0.8, mutation_scale=7.0))
ax_b.text(-4.5, 6.2, "5962", fontsize=8.0, color=C_PHYS, fontweight="bold", ha="right", va="bottom", bbox=HALO, zorder=12)
ax_b.text(-1.2, -9.2, "5958", fontsize=8.0, color=C_PHYS, fontweight="bold", ha="right", va="top", bbox=HALO, zorder=12)

sb_x, sb_y = -29.5, -22.5
ax_b.plot([sb_x, sb_x + 10.0], [sb_y, sb_y], color=C_DARK, lw=1.4, solid_capstyle="butt", zorder=9)
ax_b.plot([sb_x, sb_x], [sb_y - 0.9, sb_y + 0.9], color=C_DARK, lw=0.9, zorder=9)
ax_b.plot([sb_x + 10.0, sb_x + 10.0], [sb_y - 0.9, sb_y + 0.9], color=C_DARK, lw=0.9, zorder=9)
ax_b.text(sb_x + 5.0, sb_y + 1.5, "10 m", fontsize=8.0, color=C_DARK, ha="center", va="bottom", bbox=HALO)

ax_b.text(32.5, -25.0, "18/25 ODs reopen in $Q$", fontsize=8.0, color=C_HUB,
          fontweight="bold", ha="right", va="bottom", zorder=20,
          bbox=dict(boxstyle="round,pad=0.16", fc="#FDF3EC", ec=C_HUB, lw=0.55, alpha=0.98))

# ==============================================================================
# PANEL (c): Real Metric Spoorlaan Cluster-3 Absorption Witness (OD 12)
# ==============================================================================
cw = data["cluster_absorption_witness"]
cgeom = cw["geometry"]
cvmap = {v["vertex"]: v["xy_m"] for v in cgeom["road_vertices_and_ports"]}
c_arc_map = {(a["u"], a["v"]): np.array(a["geometry_xy_m"]) for a in cgeom["physical_arcs"]}

for r in cgeom["roads"]:
    pts = np.array(r["polyline_xy_m"])
    ax_c.plot(pts[:, 0], pts[:, 1], color=C_ROAD_LIGHT, lw=0.72, zorder=1, solid_capstyle="round")

cluster_pts = np.array(
    [cvmap[n] for n in cw["member_nodes"] if n in cvmap]
    + [cvmap[p] for p in cw["absorbed_selected_ports_on_this_cluster"] if p in cvmap]
)
hull = ConvexHull(cluster_pts)
hull_xy = cluster_pts[hull.vertices]
centroid = hull_xy.mean(axis=0)
hull_exp = centroid + (hull_xy - centroid) * 1.12
ax_c.add_patch(Polygon(hull_exp, closed=True, facecolor="#FAECEE", edgecolor=C_DANGER,
                       lw=0.9, ls=(0, (3.2, 2.0)), alpha=0.80, zorder=2))

internal_set = set(cw["internal_roads"])
for r in cgeom["roads"]:
    if r["road_id"] in internal_set:
        pts = np.array(r["polyline_xy_m"])
        ax_c.plot(pts[:, 0], pts[:, 1], color=C_ROAD, lw=0.9, zorder=3, solid_capstyle="round")

plot_path_edges(ax_c, cw["physical_walk"], c_arc_map, cvmap, C_DANGER, lw=1.75, zorder=6)

p39, p1261, p40 = np.array(cvmap[39]), np.array(cvmap[1261]), np.array(cvmap[40])
ax_c.add_patch(FancyArrowPatch(
    tuple(p39 + (p1261 - p39) * 0.15), tuple(p39 + (p1261 - p39) * 0.85),
    arrowstyle="-|>", mutation_scale=8.5, color=C_DANGER, lw=1.2, zorder=7
))
ax_c.add_patch(FancyArrowPatch(
    tuple(p1261 + (p40 - p1261) * 0.25), tuple(p1261 + (p40 - p1261) * 0.90),
    arrowstyle="-|>", mutation_scale=8.5, color=C_DANGER, lw=1.2, zorder=7
))

m_xy = np.array([cvmap[n] for n in cw["member_nodes"] if n in cvmap])
ax_c.scatter(m_xy[:, 0], m_xy[:, 1], s=14, marker="o",
             facecolor="white", edgecolor=C_ROAD, lw=0.75, zorder=5)

ap_xy = np.array([cvmap[p] for p in cw["absorbed_selected_ports_on_this_cluster"] if p in cvmap])
ax_c.scatter(ap_xy[:, 0], ap_xy[:, 1], s=24, marker="s",
             facecolor=C_PHYS, edgecolor="white", lw=0.6, zorder=8)

ax_c.set_xlim(-35, 39)
ax_c.set_ylim(-35, 30)
ax_c.set_aspect("equal", adjustable="box")
ax_c.set_xticks([])
ax_c.set_yticks([])
for sp in ax_c.spines.values():
    sp.set_color("#B6C0C9")
    sp.set_linewidth(0.6)

ax_c.text(0.0, 1.035, r"$\mathbf{(c)}$ Spoorlaan: cluster absorption",
          transform=ax_c.transAxes, fontsize=8.8, color=C_DARK, va="bottom", ha="left")

ax_c.text(-33.5, 28.0, "Cluster 3: 9 vertices,\n6 ports of Site 136", fontsize=8.0,
          color=C_PHYS, va="top", ha="left", bbox=HALO, zorder=12)
ax_c.annotate("OD 12 physical\nescape (missed)", xy=(12.2, 1.4), xytext=(17.5, -13.0),
              fontsize=8.0, color=C_DANGER, fontweight="bold", va="top", ha="center",
              bbox=HALO, zorder=12,
              arrowprops=dict(arrowstyle="-|>", color=C_DANGER, lw=0.8, mutation_scale=7.0))

sb_x2, sb_y2 = -32.5, -29.8
ax_c.plot([sb_x2, sb_x2 + 10.0], [sb_y2, sb_y2], color=C_DARK, lw=1.4, solid_capstyle="butt", zorder=9)
ax_c.plot([sb_x2, sb_x2], [sb_y2 - 1.0, sb_y2 + 1.0], color=C_DARK, lw=0.9, zorder=9)
ax_c.plot([sb_x2 + 10.0, sb_x2 + 10.0], [sb_y2 - 1.0, sb_y2 + 1.0], color=C_DARK, lw=0.9, zorder=9)
ax_c.text(sb_x2 + 5.0, sb_y2 + 1.7, "10 m", fontsize=8.0, color=C_DARK, ha="center", va="bottom", bbox=HALO)

ax_c.text(37.2, -32.8, "5/5 leaks (3 clusters)", fontsize=8.0, color=C_DANGER,
          fontweight="bold", ha="right", va="bottom", zorder=20,
          bbox=dict(boxstyle="round,pad=0.16", fc="#FAECEE", ec=C_DANGER, lw=0.55, alpha=0.98))

# ==============================================================================
# PANEL (d): Amsterdam Six-Representation Cost & Minimum Repair Comparison Bar
# ==============================================================================
mr = data["main_representations"]
rows = [
    ("Physical exact ($P$)", mr["P"]["raw_cost"], mr["P"]["minimum_repair"], mr["P"]["physical_leaks"], C_PHYS, C_PHYS),
    ("", mr["Pi_PSCC"]["raw_cost"], mr["Pi_PSCC"]["minimum_repair"], mr["Pi_PSCC"]["physical_leaks"], "#3A7298", C_PHYS),
    ("Site-hub ($Q$)", mr["Q"]["raw_cost"], mr["Q"]["minimum_repair"], mr["Q"]["physical_leaks"], C_HUB, C_HUB),
    ("edge-drop ($R = 20$ m)", mr["edge-drop"]["raw_cost"], mr["edge-drop"]["minimum_repair"], mr["edge-drop"]["physical_leaks"], "#D67B42", C_HUB),
    ("cluster-absorb ($R = 20$ m)", mr["cluster-absorb"]["raw_cost"], mr["cluster-absorb"]["minimum_repair"], mr["cluster-absorb"]["physical_leaks"], C_DANGER, C_DANGER),
    ("snap-nearest ($R = 0$)", mr["snap-nearest"]["raw_cost"], mr["snap-nearest"]["minimum_repair"], mr["snap-nearest"]["physical_leaks"], C_SNAP, "#333333"),
]

y_pos = np.arange(len(rows))[::-1]
bar_h = 0.65

for idx, (label, raw, rep, leaks, fc, ec) in enumerate(rows):
    y = y_pos[idx]
    ax_d.barh(y, raw, height=bar_h, color=fc, edgecolor=ec, lw=0.65, zorder=3)
    if rep > 0:
        ax_d.barh(y, rep, left=raw, height=bar_h, color=C_REPAIR, edgecolor="#104C3B",
                  lw=0.65, hatch="////", zorder=3)
        txt = f"{raw} + {rep} = {raw+rep} ({leaks} leaks)"
    else:
        txt = f"{raw}"
    ax_d.text(raw + rep + 1.1, y, txt, fontsize=8.1, color=C_DARK, va="center", ha="left")

ax_d.axvline(mr["P"]["raw_cost"], color=C_PHYS, lw=0.85, ls="--", alpha=0.75, zorder=2)

ax_d.set_yticks(y_pos)
ax_d.set_yticklabels([r[0] for r in rows], fontsize=8.2, color=C_DARK)
# Render Quotient (Π_PSCC) with a genuine lowered subscript strictly >= 8.00 pt!
ax_d.text(-1.2, y_pos[1], ")", fontsize=8.2, color=C_DARK, va="center", ha="right")
ax_d.text(-2.6, y_pos[1] - 0.16, "PSCC", fontsize=8.0, color=C_DARK, va="center", ha="right")
ax_d.text(-9.4, y_pos[1], r"Quotient ($\Pi$", fontsize=8.2, color=C_DARK, va="center", ha="right")
ax_d.set_xlim(0, 88)
ax_d.set_xticks([0, 20, 37, 60, 80])
ax_d.set_xticklabels(["0", "20", "37", "60", "80"], fontsize=8.2)
ax_d.set_xlabel("Deployed cost (Amsterdam Prox-Hetero, $r = 20$ m; initial + exact physical repair)",
                fontsize=8.3, color=C_DARK, labelpad=3.0)
ax_d.spines["top"].set_visible(False)
ax_d.spines["right"].set_visible(False)
ax_d.tick_params(axis="y", length=0, pad=4)
ax_d.tick_params(axis="x", length=3, pad=2)

# Uncluttered Panel (d) header + dedicated single-row legend strip BELOW header, ABOVE bars
fig.text(0.020, 0.300, r"$\mathbf{(d)}$ City-wide Amsterdam cost and repair audit",
         fontsize=8.8, color=C_DARK, va="bottom", ha="left")

leg_handles = [
    mpatches.Patch(facecolor=C_PHYS, edgecolor=C_PHYS, lw=0.6, label="Exact"),
    mpatches.Patch(facecolor=C_HUB, edgecolor=C_HUB, lw=0.6, label="Conservative"),
    mpatches.Patch(facecolor=C_DANGER, edgecolor=C_DANGER, lw=0.6, label="Leaking"),
    mpatches.Patch(facecolor=C_SNAP, edgecolor="#333333", lw=0.6, label="False economy"),
    mpatches.Patch(facecolor=C_REPAIR, edgecolor="#104C3B", hatch="////", lw=0.6, label="Physical repair (+Δ)"),
]
fig.legend(handles=leg_handles, loc="upper left", bbox_to_anchor=(0.015, 0.296),
           ncol=5, frameon=False, fontsize=8.0,
           handlelength=0.95, handletextpad=0.35, columnspacing=0.82)

fig.savefig(OUT_PDF, bbox_inches=None, facecolor="white")
fig.savefig(OUT_PNG, dpi=300, bbox_inches=None, facecolor="white")
plt.close(fig)
print("SAVED:", OUT_PDF)
