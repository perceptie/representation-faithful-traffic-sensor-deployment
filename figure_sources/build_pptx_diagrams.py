"""Generate editable native PowerPoint (.pptx) diagrams for Fig. 2 and Fig. 3
at exact Transportmetrica A print width 143.4 mm (406.49 PDF pt), exported to PDF via LibreOffice.
Uses strictly relative paths, stripped anonymous OOXML metadata, zero drop shadows,
zero text overlaps, real OOXML mathematical subscripts/superscripts, exclusively
Times New Roman + STIXGeneral (matching Figs. 1, 4–8), and >= 8.000 PDF pt glyphs.
"""
import os
import re
import subprocess
import tempfile
from pathlib import Path
from pptx import Presentation
from pptx.util import Mm, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml import parse_xml

SRC_DIR = Path(__file__).resolve().parent
PPTX_DIR = str(SRC_DIR / "pptx_sources")
OUT_DIR = str(SRC_DIR.parent / "figures")

# Unified Transportmetrica A semantic RGB palette
RGB_ROAD   = RGBColor(0x46, 0x51, 0x5A)
RGB_MUTED  = RGBColor(0x59, 0x63, 0x6E)
RGB_DARK   = RGBColor(0x1F, 0x24, 0x29)
RGB_LINE   = RGBColor(0xB8, 0xC2, 0xCC)
RGB_PHYS   = RGBColor(0x1B, 0x4F, 0x72)
RGB_PHYS_L = RGBColor(0xEB, 0xF3, 0xF9)
RGB_HUB    = RGBColor(0xB8, 0x50, 0x14)
RGB_HUB_L  = RGBColor(0xFD, 0xF3, 0xEC)
RGB_REPAIR = RGBColor(0x19, 0x74, 0x5B)
RGB_REP_L  = RGBColor(0xEA, 0xF6, 0xF2)
RGB_DANGER = RGBColor(0xA4, 0x28, 0x38)
RGB_DANG_L = RGBColor(0xFA, 0xEC, 0xEE)
RGB_SNAP   = RGBColor(0xC8, 0x8A, 0x00)
RGB_SNAP_L = RGBColor(0xFE, 0xF8, 0xE6)
RGB_GRAY_L = RGBColor(0xF5, 0xF7, 0xF9)
RGB_WHITE  = RGBColor(0xFF, 0xFF, 0xFF)
RGB_DARK33 = RGBColor(0x33, 0x33, 0x33)

FONT_TEXT = "Times New Roman"
FONT_MATH = "STIXGeneral"

# Characters absent from Times New Roman -> routed directly to STIXGeneral (same math font as Figs. 1, 4–8!)
MATH_SYMS = set("⋮∅∗⌈⌉≤≥≼→∞′−ΠθδΔ")
MATH_SPLIT_RE = re.compile(r"([" + "".join(re.escape(c) for c in MATH_SYMS) + r"]+)")

# Flat, non-nested mini-markup for genuine OOXML math typography:
#   _{text}  -> upright subscript  (rendered >= 8.05 PDF pt via LibreOffice 58% scaling)
#   _i{text} -> italic subscript   (rendered >= 8.05 PDF pt)
#   ^{text}  -> upright superscript (rendered >= 8.05 PDF pt)
#   ~{text}  -> italic math variable
TOKEN_RE = re.compile(r'(_i\{[^}]+\}|_\{[^}]+\}|\^\{[^}]+\}|~\{[^}]+\})')


def _add_font_aware_runs(p, text, size_pt, bold, italic, color, baseline=None):
    """Split text so math symbols use STIXGeneral and prose/letters use Times New Roman."""
    for seg in MATH_SPLIT_RE.split(text):
        if not seg:
            continue
        is_sym = seg[0] in MATH_SYMS
        r = p.add_run()
        r.text = seg
        r.font.name = FONT_MATH if is_sym else FONT_TEXT
        r.font.size = Pt(size_pt)
        r.font.bold = bold
        r.font.italic = False if (is_sym and seg[0] not in "θδ") else italic
        r.font.color.rgb = color
        if baseline is not None:
            r._r.get_or_add_rPr().set("baseline", baseline)


def emit_markup_runs(p, text, font_pt, bold, italic, color, sub_baseline="-18000"):
    """Emit OOXML runs with genuine subscripts, superscripts, and math italics."""
    for tok in TOKEN_RE.split(text):
        if not tok:
            continue
        if tok.startswith("_i{") and tok.endswith("}"):
            _add_font_aware_runs(p, tok[3:-1], 13.95, bold, True, color, baseline=sub_baseline)
        elif tok.startswith("_{") and tok.endswith("}"):
            _add_font_aware_runs(p, tok[2:-1], 13.95, bold, italic, color, baseline=sub_baseline)
        elif tok.startswith("^{") and tok.endswith("}"):
            _add_font_aware_runs(p, tok[2:-1], 13.95, bold, italic, color, baseline="26000")
        elif tok.startswith("~{") and tok.endswith("}"):
            _add_font_aware_runs(p, tok[2:-1], font_pt, bold, True, color)
        else:
            _add_font_aware_runs(p, tok, font_pt, bold, italic, color)


def new_deck(width_mm, height_mm):
    prs = Presentation()
    # Strip default presentation-library author metadata for strict double-blind anonymity
    prs.core_properties.author = ""
    prs.core_properties.last_modified_by = ""
    prs.core_properties.title = ""
    prs.core_properties.subject = ""
    prs.core_properties.comments = ""
    prs.slide_width = Mm(width_mm)
    prs.slide_height = Mm(height_mm)
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = RGB_WHITE
    return prs, slide


def strip_shadow(shp):
    shp.shadow.inherit = False
    sp = shp._element
    for elem in sp.iter():
        if elem.tag.endswith("effectRef"):
            elem.set("idx", "0")
    spPr = sp.find("{http://schemas.openxmlformats.org/presentationml/2006/main}spPr")
    if spPr is not None:
        for child in list(spPr):
            if child.tag.endswith("effectLst"):
                spPr.remove(child)
        spPr.append(parse_xml('<a:effectLst xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"/>'))


def set_dash(line, style="dash"):
    ln = line._get_or_add_ln()
    for child in list(ln):
        if child.tag.endswith("prstDash"):
            ln.remove(child)
    ln.append(parse_xml(f'<a:prstDash xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" val="{style}"/>'))


def set_arrow(line, tail=False, head=True, size="sm"):
    ln = line._get_or_add_ln()
    for tag in ("headEnd", "tailEnd"):
        for child in list(ln):
            if child.tag.endswith(tag):
                ln.remove(child)
    if tail:
        ln.append(parse_xml(f'<a:headEnd xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" type="triangle" w="{size}" len="{size}"/>'))
    if head:
        ln.append(parse_xml(f'<a:tailEnd xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" type="triangle" w="{size}" len="{size}"/>'))


def add_line(slide, x1, y1, x2, y2, color=RGB_ROAD, width_pt=0.85, dash=None, arrow_end=False, arrow_start=False, arrow_sz="sm"):
    conn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Mm(x1), Mm(y1), Mm(x2), Mm(y2))
    conn.line.color.rgb = color
    conn.line.width = Pt(width_pt)
    if dash:
        set_dash(conn.line, dash)
    if arrow_end or arrow_start:
        set_arrow(conn.line, tail=arrow_start, head=arrow_end, size=arrow_sz)
    strip_shadow(conn)
    return conn


def add_polyline(slide, pts, color=RGB_ROAD, width_pt=0.85, dash=None, arrow_end=True, arrow_sz="sm"):
    for i in range(len(pts) - 1):
        is_last = (i == len(pts) - 2)
        add_line(
            slide, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
            color=color, width_pt=width_pt, dash=dash,
            arrow_end=(arrow_end and is_last), arrow_sz=arrow_sz
        )


def add_box(slide, x, y, w, h, text="", fill_rgb=RGB_WHITE, line_rgb=RGB_ROAD, line_pt=0.75,
            font_pt=8.3, bold=False, italic=False, text_rgb=RGB_DARK, align=PP_ALIGN.CENTER,
            shape=MSO_SHAPE.ROUNDED_RECTANGLE, dash=None, radius=0.08, pad_mm=0.35,
            pad_top_mm=0.15, pad_bot_mm=0.15,
            first_line_bold=False, first_line_rgb=None):
    shp = slide.shapes.add_shape(shape, Mm(x), Mm(y), Mm(w), Mm(h))
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE and len(shp.adjustments) > 0:
        shp.adjustments[0] = radius
    if fill_rgb is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill_rgb
    if line_rgb is None or line_pt <= 0:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line_rgb
        shp.line.width = Pt(line_pt)
        if dash:
            set_dash(shp.line, dash)
    strip_shadow(shp)
    if text:
        tf = shp.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left = Mm(pad_mm)
        tf.margin_right = Mm(pad_mm)
        tf.margin_top = Mm(pad_top_mm)
        tf.margin_bottom = Mm(pad_bot_mm)
        lines = text.split("\n")
        for idx, ln in enumerate(lines):
            p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
            p.alignment = align
            p.space_before = Pt(0)
            p.space_after = Pt(0.25 if idx == 0 and first_line_bold else 0)
            b_use = True if (idx == 0 and first_line_bold) else bold
            c_use = (first_line_rgb if (idx == 0 and first_line_rgb) else text_rgb)
            emit_markup_runs(p, ln, font_pt, b_use, italic, c_use)
    return shp


def add_text(slide, x, y, w, h, runs, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(Mm(x), Mm(y), Mm(w), Mm(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = Mm(0.15)
    tf.margin_right = Mm(0.15)
    tf.margin_top = Mm(0.05)
    tf.margin_bottom = Mm(0.05)
    paragraphs = [runs] if (runs and isinstance(runs[0], tuple)) else runs
    for p_idx, p_runs in enumerate(paragraphs):
        p = tf.paragraphs[0] if p_idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_before = Pt(0)
        p.space_after = Pt(0.25)
        for txt, fpt, bld, itl, col in p_runs:
            emit_markup_runs(p, txt, fpt, bld, itl, col)
    return tb


# ==============================================================================
# FIG. 2: Exact Port Contractions Across Boolean, Reliability & Detour Semantics
# Option 2B: Three row-aligned horizontal bands (143.4 x 108.0 mm)
# Exclusively Times New Roman + STIXGeneral, zero ink collisions, J3 condition explicit
# ==============================================================================
def build_fig02():
    prs, s = new_deck(143.4, 109.5)

    # ---------------- BAND (a): y = 1.0 .. 31.8 mm ----------------
    add_text(s, 1.5, 1.0, 140.4, 4.6, [
        ("(a) ", 9.0, True, False, RGB_DARK),
        ("Boolean semantics: canonical exact refinement interval & four-class error spectrum (Thms. 1–2)", 8.5, False, False, RGB_DARK),
    ])

    add_box(s, 2.0, 13.0, 38.6, 17.8, "", fill_rgb=RGB_PHYS_L, line_rgb=RGB_PHYS, line_pt=0.75, radius=0.05)
    add_text(s, 2.8, 13.4, 10.2, 3.8, [("Exact", 8.3, True, False, RGB_PHYS)])

    add_box(s, 13.4, 6.2, 25.4, 5.0, "Site-hub ~{Q}", fill_rgb=RGB_HUB_L, line_rgb=RGB_HUB, line_pt=0.8,
            font_pt=8.4, bold=True, text_rgb=RGB_HUB, dash="dash", radius=0.14)
    add_box(s, 12.2, 13.9, 27.6, 5.5, "Π_{PSCC} (coarsest)", fill_rgb=RGB_PHYS, line_rgb=RGB_PHYS, line_pt=0.75,
            font_pt=8.4, bold=True, text_rgb=RGB_WHITE, radius=0.14, pad_mm=0.15)
    # Vector 3-dot vertical ellipsis (avoids ArialUnicodeMS glyph fallback for U+22EE!)
    for dy in (20.4, 21.7, 23.0):
        add_box(s, 25.65, dy, 0.7, 0.7, "", fill_rgb=RGB_PHYS, line_rgb=None, line_pt=0, shape=MSO_SHAPE.OVAL)
    add_box(s, 12.2, 24.0, 27.6, 5.2, "Discrete physical ~{P}", fill_rgb=RGB_WHITE, line_rgb=RGB_PHYS, line_pt=0.8,
            font_pt=8.4, bold=True, text_rgb=RGB_PHYS, radius=0.14, pad_mm=0.15)

    add_line(s, 26.0, 13.9, 26.0, 11.2, color=RGB_HUB, width_pt=0.85, dash="sysDot")

    add_text(s, 41.2, 6.4, 27.4, 24.0, [
        [("Non-PSCC merge", 8.3, True, False, RGB_HUB)],
        [("→ phantom arcs", 8.3, False, False, RGB_MUTED)],
        [("All Π ≼ Π_{PSCC}", 8.3, True, False, RGB_PHYS)],
        [("exact: all ~{S} & pairs", 8.3, False, False, RGB_MUTED)],
    ])

    add_text(s, 69.2, 5.8, 72.5, 4.2, [("Non-zero error sign classes over fixed (~{Q}, ~{S}):", 8.3, True, False, RGB_DARK)])
    classes = [
        ("∅ Exact", "~{P}, Π_{PSCC}\n0 bias\n0 leaks", RGB_PHYS_L, RGB_PHYS, RGB_PHYS),
        ("{−} Conserv.", "~{Q}, edge-drop\n~{z}_i{M}^{∗} ≥ ~{z}_i{P}^{∗}\n0 leaks", RGB_HUB_L, RGB_HUB, RGB_HUB),
        ("{+} Optim.", "snap-nearest\nsnap-both\nfalse econ.", RGB_SNAP_L, RGB_DARK33, RGB_DARK),
        ("{−,+} Mixed", "cluster-abs.\ncan cost > ~{P}\n& leak", RGB_DANG_L, RGB_DANGER, RGB_DANGER),
    ]
    cw = 17.5
    cg = 0.85
    for idx, (hdr, body, fc, ec, tc) in enumerate(classes):
        cx = 69.2 + idx * (cw + cg)
        add_box(s, cx, 10.4, cw, 5.0, hdr, fill_rgb=fc, line_rgb=ec, line_pt=0.75,
                font_pt=8.3, bold=True, text_rgb=tc, radius=0.08, pad_mm=0.1)
        add_box(s, cx, 15.8, cw, 15.0, body, fill_rgb=RGB_WHITE, line_rgb=ec, line_pt=0.65,
                font_pt=8.2, bold=False, text_rgb=RGB_DARK, radius=0.06, pad_mm=0.1)

    add_line(s, 1.5, 32.0, 141.9, 32.0, color=RGB_LINE, width_pt=0.55)

    # ---------------- BAND (b): y = 32.8 .. 75.0 mm ----------------
    add_text(s, 1.5, 32.8, 140.4, 4.8, [
        ("(b) ", 9.0, True, False, RGB_DARK),
        ("Reliability semantics: 4-port cycle (~{s} → ~{p}_{1} → ~{p}_{2} → ~{p}_{3} → ~{p}_{4} → ~{t}) & complexity split (Thm. 4)", 8.5, False, False, RGB_DARK),
    ])

    # Left: 4-port private SCC cycle with tall 6.5 mm ovals so subscripts sit cleanly inside borders!
    add_box(s, 2.0, 38.4, 46.6, 23.0, "", fill_rgb=RGB_GRAY_L, line_rgb=RGB_LINE, line_pt=0.65, dash="dash", radius=0.06)
    add_text(s, 3.0, 38.8, 44.6, 4.2, [("1 private SCC, site ~{a} (wt 2)", 8.3, True, False, RGB_PHYS)])

    p_coords = {
        "~{p}_{1}": (13.4, 46.6),
        "~{p}_{2}": (13.4, 56.6),
        "~{p}_{3}": (33.4, 56.6),
        "~{p}_{4}": (33.4, 46.6),
    }
    # Counter-clockwise directed 4-cycle: p1 -> p2 -> p3 -> p4 -> p1 (zero crossings)
    add_line(s, 13.4, 49.9, 13.4, 53.3, color=RGB_PHYS, width_pt=0.95, arrow_end=True)
    add_line(s, 18.6, 56.6, 28.2, 56.6, color=RGB_PHYS, width_pt=0.95, arrow_end=True)
    add_line(s, 33.4, 53.3, 33.4, 49.9, color=RGB_PHYS, width_pt=0.95, arrow_end=True)
    add_line(s, 28.2, 46.6, 18.6, 46.6, color=RGB_PHYS, width_pt=0.95, arrow_end=True)
    # Entry s -> p1 (left) and Exit p4 -> t (right)
    add_line(s, 4.0, 46.6, 8.2, 46.6, color=RGB_ROAD, width_pt=0.9, arrow_end=True)
    add_line(s, 38.6, 46.6, 44.8, 46.6, color=RGB_ROAD, width_pt=0.9, arrow_end=True)
    add_text(s, 2.5, 43.2, 4.5, 3.8, [("~{s}", 8.4, True, False, RGB_DARK)])
    add_text(s, 44.8, 43.2, 4.0, 3.8, [("~{t}", 8.4, True, False, RGB_DARK)])

    for lbl, (px, py) in p_coords.items():
        add_box(s, px - 5.2, py - 3.25, 10.4, 6.5, lbl, fill_rgb=RGB_WHITE, line_rgb=RGB_PHYS,
                line_pt=0.85, font_pt=8.5, bold=True, text_rgb=RGB_PHYS, shape=MSO_SHAPE.OVAL,
                pad_mm=0.05, pad_top_mm=0.05, pad_bot_mm=0.55)

    # J3 explicit condition: single private SCC stated cleanly on two non-wrapping lines!
    add_text(s, 2.0, 62.6, 51.0, 11.5, [
        [("|~{V}_i{a}| ≤ 3 (1 priv. SCC): ", 8.1, True, False, RGB_REPAIR), ("owned hub exact", 8.1, False, False, RGB_DARK)],
        [("|~{V}_i{a}| = 4: ", 8.1, True, False, RGB_DANGER), ("cycle breaks owned hub (Mod. I)", 8.1, False, False, RGB_DARK)],
    ])

    # Right: Row-aligned 2x4 score matrix (distinct Owned hub vs Free hub Q)
    col_x = [74.2, 91.4, 108.6, 125.8]
    col_w = 16.2
    col_hdrs = ["Physical\n~{P}", "Owned\nhub", "Free\nhub ~{Q}", "Direct\nmerge"]
    for j, ch in enumerate(col_hdrs):
        add_box(s, col_x[j], 38.6, col_w, 7.6, ch, fill_rgb=RGB_GRAY_L, line_rgb=RGB_LINE,
                line_pt=0.6, font_pt=8.3, bold=True, text_rgb=RGB_DARK, radius=0.06, pad_mm=0.15)

    add_box(s, 51.0, 46.8, 22.2, 7.0, "Model I\n(per-port)", fill_rgb=RGB_SNAP_L, line_rgb=RGB_DARK33,
            line_pt=0.75, font_pt=8.3, bold=True, text_rgb=RGB_DARK, radius=0.08, pad_mm=0.2)
    for j, val in enumerate(["8", "6", "4", "2"]):
        fc = RGB_SNAP_L if j == 0 else RGB_DANG_L
        ec = RGB_DARK33 if j == 0 else RGB_DANGER
        tc = RGB_DARK if j == 0 else RGB_DANGER
        add_box(s, col_x[j], 46.8, col_w, 7.0, val, fill_rgb=fc, line_rgb=ec,
                line_pt=0.75, font_pt=8.8, bold=True, text_rgb=tc, radius=0.06)

    add_box(s, 51.0, 54.4, 22.2, 7.0, "Model II\n(per-site)", fill_rgb=RGB_PHYS_L, line_rgb=RGB_PHYS,
            line_pt=0.75, font_pt=8.3, bold=True, text_rgb=RGB_PHYS, radius=0.08, pad_mm=0.2)
    for j in range(4):
        add_box(s, col_x[j], 54.4, col_w, 7.0, "2", fill_rgb=RGB_PHYS_L, line_rgb=RGB_PHYS,
                line_pt=0.75, font_pt=8.8, bold=True, text_rgb=RGB_PHYS, radius=0.06)

    add_box(s, 51.0, 62.6, 91.0, 7.4,
            "Separation split: Model II is NP-hard on physical ~{P}, but poly-time Dijkstra on full star-hub ~{Q}.",
            fill_rgb=RGB_WHITE, line_rgb=RGB_LINE, line_pt=0.6, font_pt=8.3, bold=False,
            text_rgb=RGB_DARK, align=PP_ALIGN.LEFT, radius=0.08, pad_mm=0.9)

    add_line(s, 1.5, 76.2, 141.9, 76.2, color=RGB_LINE, width_pt=0.55)

    # ---------------- BAND (c): y = 77.0 .. 107.0 mm ----------------
    add_text(s, 1.5, 77.0, 140.4, 5.2, [
        ("(c) ", 9.0, True, False, RGB_DARK),
        ("Detour-bounded semantics (~{θ} < ∞): positive-length contraction fails vs. zero-length Π_{PSCC}^{(0)} exact (Thm. 5)", 8.5, False, False, RGB_DARK),
    ])

    # Left card: Positive-length contraction breaks detour budget L = 115
    add_box(s, 2.0, 83.0, 72.5, 25.4, "", fill_rgb=RGB_DANG_L, line_rgb=RGB_DANGER, line_pt=0.75, radius=0.06)
    add_text(s, 3.2, 83.5, 70.0, 4.4, [
        ("Positive-length contraction fails ", 8.3, True, False, RGB_DANGER),
        ("(length ~{L} = 115)", 8.3, False, False, RGB_DARK),
    ])
    add_box(s, 3.3, 89.8, 6.2, 5.8, "~{s}", fill_rgb=RGB_WHITE, line_rgb=RGB_ROAD, line_pt=0.7, font_pt=8.4, bold=True, shape=MSO_SHAPE.OVAL)
    add_box(s, 13.4, 89.8, 8.8, 5.8, "~{p}_{1}", fill_rgb=RGB_WHITE, line_rgb=RGB_PHYS, line_pt=0.75, font_pt=8.4, bold=True, text_rgb=RGB_PHYS, shape=MSO_SHAPE.OVAL, pad_mm=0.05, pad_bot_mm=0.45)
    add_box(s, 26.8, 89.8, 8.8, 5.8, "~{p}_{2}", fill_rgb=RGB_WHITE, line_rgb=RGB_PHYS, line_pt=0.75, font_pt=8.4, bold=True, text_rgb=RGB_PHYS, shape=MSO_SHAPE.OVAL, pad_mm=0.05, pad_bot_mm=0.45)
    add_box(s, 39.4, 89.8, 6.2, 5.8, "~{t}", fill_rgb=RGB_WHITE, line_rgb=RGB_ROAD, line_pt=0.7, font_pt=8.4, bold=True, shape=MSO_SHAPE.OVAL)
    add_line(s, 9.5, 92.7, 13.4, 92.7, color=RGB_ROAD, width_pt=0.8, arrow_end=True)
    add_line(s, 22.2, 91.9, 26.8, 91.9, color=RGB_DANGER, width_pt=1.05, arrow_end=True)
    add_line(s, 26.8, 93.5, 22.2, 93.5, color=RGB_DANGER, width_pt=0.85, arrow_end=True)
    add_line(s, 35.6, 92.7, 39.4, 92.7, color=RGB_ROAD, width_pt=0.8, arrow_end=True)
    add_text(s, 21.6, 87.3, 5.8, 3.6, [("20", 8.3, True, False, RGB_DANGER)], align=PP_ALIGN.CENTER)
    add_text(s, 46.4, 90.6, 27.6, 4.4, [("130 > 115 (blocked)", 8.3, True, False, RGB_DARK)])

    add_box(s, 3.3, 98.2, 6.2, 5.4, "~{s}", fill_rgb=RGB_WHITE, line_rgb=RGB_ROAD, line_pt=0.7, font_pt=8.4, bold=True, shape=MSO_SHAPE.OVAL)
    add_box(s, 16.4, 98.0, 16.2, 5.8, "[~{p}_{1}, ~{p}_{2}]", fill_rgb=RGB_DANGER, line_rgb=RGB_DANGER, line_pt=0.75, font_pt=8.4, bold=True, text_rgb=RGB_WHITE, radius=0.2, pad_mm=0.05, pad_bot_mm=0.4)
    add_box(s, 39.4, 98.2, 6.2, 5.4, "~{t}", fill_rgb=RGB_WHITE, line_rgb=RGB_ROAD, line_pt=0.7, font_pt=8.4, bold=True, shape=MSO_SHAPE.OVAL)
    add_line(s, 9.5, 100.9, 16.4, 100.9, color=RGB_ROAD, width_pt=0.8, arrow_end=True)
    add_line(s, 32.6, 100.9, 39.4, 100.9, color=RGB_ROAD, width_pt=0.8, arrow_end=True)
    add_text(s, 46.4, 98.8, 27.6, 4.4, [("110 ≤ 115 (escape!)", 8.3, True, False, RGB_DANGER)])

    # Right card: Zero-length exact quotient Π_PSCC^(0) with generous bottom padding for subscript Q!
    add_box(s, 76.5, 83.0, 65.4, 25.4, "", fill_rgb=RGB_PHYS_L, line_rgb=RGB_PHYS, line_pt=0.75, radius=0.06)
    add_text(s, 77.6, 83.3, 63.4, 4.8, [
        ("Zero-length quotient Π_{PSCC}^{(0)} exact", 8.4, True, False, RGB_PHYS),
    ])
    add_box(s, 77.6, 90.0, 6.0, 5.6, "~{s}", fill_rgb=RGB_WHITE, line_rgb=RGB_ROAD, line_pt=0.7, font_pt=8.4, bold=True, shape=MSO_SHAPE.OVAL)
    add_box(s, 87.2, 90.0, 8.8, 5.6, "~{p}_{1}", fill_rgb=RGB_WHITE, line_rgb=RGB_PHYS, line_pt=0.75, font_pt=8.4, bold=True, text_rgb=RGB_PHYS, shape=MSO_SHAPE.OVAL, pad_mm=0.05, pad_bot_mm=0.45)
    add_box(s, 100.6, 90.0, 8.8, 5.6, "~{p}_{2}", fill_rgb=RGB_WHITE, line_rgb=RGB_PHYS, line_pt=0.75, font_pt=8.4, bold=True, text_rgb=RGB_PHYS, shape=MSO_SHAPE.OVAL, pad_mm=0.05, pad_bot_mm=0.45)
    add_box(s, 113.0, 90.0, 6.0, 5.6, "~{t}", fill_rgb=RGB_WHITE, line_rgb=RGB_ROAD, line_pt=0.7, font_pt=8.4, bold=True, shape=MSO_SHAPE.OVAL)
    add_line(s, 83.6, 92.8, 87.2, 92.8, color=RGB_ROAD, width_pt=0.8, arrow_end=True)
    add_line(s, 96.0, 92.0, 100.6, 92.0, color=RGB_PHYS, width_pt=1.05, arrow_end=True)
    add_line(s, 100.6, 93.6, 96.0, 93.6, color=RGB_PHYS, width_pt=0.85, arrow_end=True)
    add_line(s, 109.4, 92.8, 113.0, 92.8, color=RGB_ROAD, width_pt=0.8, arrow_end=True)
    add_text(s, 95.5, 87.2, 5.6, 3.6, [("0", 8.3, True, False, RGB_PHYS)], align=PP_ALIGN.CENTER)
    add_text(s, 119.8, 90.7, 21.6, 4.5, [("~{d}_{Π} = ~{d}_i{P}", 8.4, True, False, RGB_PHYS)])

    add_text(s, 77.6, 96.2, 63.4, 10.6, [
        [("Exact distance for all ~{θ} ≥ 1 & ~{S}", 8.3, True, False, RGB_PHYS)],
        [("Non-monotone ~{z}_i{Q}^{∗}/~{z}_i{P}^{∗}: 1 → 11 → 1", 8.3, False, False, RGB_HUB)],
    ])

    pptx_path = os.path.join(OUT_DIR, "fig02_exact_quotients.pptx")
    prs.save(pptx_path)
    print("SAVED PPTX:", pptx_path)
    return pptx_path


# ==============================================================================
# FIG. 3: Unified Cutting-Plane and Certificate Architecture (PACE-Opt v4)
# Option 3A: Horizontal 4-stage pipeline + localized integer-master feedback loop
# Exclusively Times New Roman + STIXGeneral, J3 joint Model I + θ branch explicit
# ==============================================================================
def build_fig03():
    prs, s = new_deck(143.4, 91.5)

    add_text(s, 1.5, 1.0, 140.4, 4.4, [
        ("PACE-Opt v4 ", 9.0, True, False, RGB_PHYS),
        ("unified exact cutting-plane, zero-IP certificate gate, and bilateral repair audit", 8.5, False, False, RGB_DARK),
    ])

    # ---- UPPER PIPELINE: y = 12.2 .. 36.8 mm (extra 2.4 mm height so Box 1 holds 5 clean non-wrapping lines!) ----
    add_box(s, 2.0, 12.2, 33.4, 24.6,
            "1. Exact Kernel\nBool/II: Π_{PSCC}\nBool ~{θ}<∞: Π_{PSCC}^{(0)}\nMod I: unowned SCCs\nMod I+~{θ}<∞: 0-len only",
            fill_rgb=RGB_GRAY_L, line_rgb=RGB_ROAD, line_pt=0.85,
            font_pt=8.05, text_rgb=RGB_DARK, radius=0.08, pad_mm=0.12,
            first_line_bold=True, first_line_rgb=RGB_DARK)

    add_line(s, 35.4, 24.5, 38.0, 24.5, color=RGB_PHYS, width_pt=1.1, arrow_end=True)

    add_box(s, 38.2, 12.2, 32.0, 24.6,
            "2. Compiled C11/CSR\nResidual Root LP &\nRational Dual (valid ~{L}_{res})",
            fill_rgb=RGB_PHYS_L, line_rgb=RGB_PHYS, line_pt=0.9,
            font_pt=8.2, text_rgb=RGB_DARK, radius=0.08, pad_mm=0.18,
            first_line_bold=True, first_line_rgb=RGB_PHYS)
    add_box(s, 38.0, 5.6, 32.4, 5.7, "LB = ~{g} + ~{δ} ⌈~{L}_{res} / ~{δ}⌉",
            fill_rgb=RGB_PHYS, line_rgb=RGB_PHYS, line_pt=0.6,
            font_pt=8.2, bold=True, text_rgb=RGB_WHITE, radius=0.20, pad_mm=0.15)

    add_line(s, 70.2, 24.5, 73.0, 24.5, color=RGB_PHYS, width_pt=1.1, arrow_end=True)

    add_box(s, 73.2, 12.2, 31.0, 24.6,
            "3. Adaptive Port-Split\nPhysical Rounding &\nReplay on ~{P} → UB",
            fill_rgb=RGB_REP_L, line_rgb=RGB_REPAIR, line_pt=0.9,
            font_pt=8.2, text_rgb=RGB_DARK, radius=0.08, pad_mm=0.18,
            first_line_bold=True, first_line_rgb=RGB_REPAIR)

    add_line(s, 104.2, 24.5, 107.6, 24.5, color=RGB_REPAIR, width_pt=1.1, arrow_end=True)

    add_box(s, 107.6, 16.2, 15.8, 16.6, "UB = LB?",
            fill_rgb=RGB_WHITE, line_rgb=RGB_PHYS, line_pt=1.0,
            font_pt=8.3, bold=True, text_rgb=RGB_PHYS, shape=MSO_SHAPE.DIAMOND, pad_mm=0.12)

    add_polyline(s, [(115.5, 16.2), (115.5, 8.6), (124.0, 8.6)], color=RGB_REPAIR, width_pt=1.1, arrow_end=True)
    add_text(s, 116.4, 5.0, 7.2, 3.6, [("Yes", 8.3, True, False, RGB_REPAIR)])
    add_box(s, 124.2, 5.6, 17.7, 16.2,
            "Certified\nZero-IP!\n16/30 abl.\n16/33 scale",
            fill_rgb=RGB_REPAIR, line_rgb=RGB_REPAIR, line_pt=0.75,
            font_pt=8.3, bold=True, text_rgb=RGB_WHITE, radius=0.10, pad_mm=0.15)

    add_polyline(s, [(115.5, 32.8), (115.5, 41.2), (22.0, 41.2), (22.0, 44.2)],
                 color=RGB_PHYS, width_pt=1.0, arrow_end=True)
    add_text(s, 84.5, 37.2, 30.2, 3.8, [("No (open gap)", 8.3, True, False, RGB_HUB)], align=PP_ALIGN.RIGHT)

    # ---- LOWER LEFT: STAGE 4 INTEGER MASTER + EXACT SEPARATION LOOP (y = 43.8 .. 89.6 mm) ----
    add_box(s, 2.0, 43.8, 87.8, 45.8, "", fill_rgb=RGB_WHITE, line_rgb=RGB_ROAD, line_pt=0.75, dash="dash", radius=0.04)
    add_text(s, 3.4, 44.3, 85.0, 4.5, [
        ("4. Exact Integer Master & Lazy-Cut Separation Loop", 8.5, True, False, RGB_PHYS)
    ])

    add_box(s, 4.0, 49.9, 31.0, 16.6,
            "Integer Master MILP\nmin ~{c}^{T}~{x} (active cuts)\nstrict-impr. cutoff",
            fill_rgb=RGB_PHYS_L, line_rgb=RGB_PHYS, line_pt=0.85,
            font_pt=8.3, text_rgb=RGB_DARK, radius=0.08, pad_mm=0.25,
            first_line_bold=True, first_line_rgb=RGB_PHYS)

    add_box(s, 47.4, 49.9, 40.4, 16.6,
            "Exact Witness Separator\nCheck candidate ~{x̄} on kernel\nReturn violated path / cut",
            fill_rgb=RGB_GRAY_L, line_rgb=RGB_PHYS, line_pt=0.85,
            font_pt=8.3, text_rgb=RGB_DARK, radius=0.08, pad_mm=0.25,
            first_line_bold=True, first_line_rgb=RGB_DARK)

    add_line(s, 35.0, 55.0, 47.4, 55.0, color=RGB_PHYS, width_pt=1.0, arrow_end=True)
    add_text(s, 35.0, 50.9, 12.4, 3.8, [("cand. ~{x̄}", 8.3, False, False, RGB_DARK)], align=PP_ALIGN.CENTER)

    add_line(s, 47.4, 61.8, 35.0, 61.8, color=RGB_HUB, width_pt=1.0, arrow_end=True)
    add_text(s, 35.0, 62.2, 12.4, 3.8, [("add row", 8.3, True, False, RGB_HUB)], align=PP_ALIGN.CENTER)

    add_box(s, 4.0, 68.2, 83.8, 19.2,
            "Exact separators by semantics:\n"
            "• Boolean: BFS   • Detour (~{θ} < ∞): Dijkstra   • Model I: weighted SP\n"
            "• Model II (per-site): (~{v}, ~{B}′) DP   • Detour+Rel.: length-resource DP",
            fill_rgb=RGB_GRAY_L, line_rgb=RGB_LINE, line_pt=0.6,
            font_pt=8.3, text_rgb=RGB_DARK, align=PP_ALIGN.LEFT, radius=0.06, pad_mm=0.9,
            first_line_bold=True, first_line_rgb=RGB_DARK)

    # ---- LOWER RIGHT: TWO TERMINAL OUTPUTS & BILATERAL AUDIT (x = 93.4 .. 141.9) ----
    add_line(s, 89.8, 55.0, 93.4, 55.0, color=RGB_PHYS, width_pt=1.0, arrow_end=True)
    add_box(s, 93.4, 43.8, 48.5, 20.8,
            "Solver Certificate Output\n• No cut / cutoff infeas. → Opt ~{z}^{∗}\n• Time cap → Valid [LB, UB]",
            fill_rgb=RGB_PHYS_L, line_rgb=RGB_PHYS, line_pt=0.85,
            font_pt=8.3, text_rgb=RGB_DARK, align=PP_ALIGN.LEFT, radius=0.08, pad_mm=0.9,
            first_line_bold=True, first_line_rgb=RGB_PHYS)

    add_box(s, 93.4, 66.8, 48.5, 22.8,
            "Bilateral Physical Repair Audit\nReplay any coarse/proxy plan ~{S} on ~{P}:\n• 0 leaks → verified feasible\n• ≥1 leaks → fix ~{S}, min repair +Δ",
            fill_rgb=RGB_REP_L, line_rgb=RGB_REPAIR, line_pt=0.85, dash="dash",
            font_pt=8.3, text_rgb=RGB_DARK, align=PP_ALIGN.LEFT, radius=0.08, pad_mm=0.9,
            first_line_bold=True, first_line_rgb=RGB_REPAIR)

    add_line(s, 133.1, 21.8, 133.1, 43.8, color=RGB_REPAIR, width_pt=0.85, dash="sysDot", arrow_end=True)
    add_line(s, 117.6, 64.6, 117.6, 66.8, color=RGB_REPAIR, width_pt=0.85, dash="dash", arrow_end=True)

    pptx_path = os.path.join(OUT_DIR, "fig03_solver_architecture.pptx")
    prs.save(pptx_path)
    print("SAVED PPTX:", pptx_path)
    return pptx_path


def make_fontconfig_env():
    """Ensure headless LibreOffice discovers system Times New Roman & STIXGeneral on macOS/Linux."""
    env = os.environ.copy()
    cand_dirs = [
        "/System/Library/Fonts/Supplemental",
        "/System/Library/Fonts",
        "/Library/Fonts",
        "/usr/share/fonts",
    ]
    existing = [d for d in cand_dirs if os.path.isdir(d)]
    if not existing:
        return env, None
    xml = (
        '<?xml version="1.0"?>\n'
        '<!DOCTYPE fontconfig SYSTEM "fonts.dtd">\n'
        '<fontconfig>\n'
        + "".join(f"  <dir>{d}</dir>\n" for d in existing)
        + "</fontconfig>\n"
    )
    tf = tempfile.NamedTemporaryFile("w", suffix=".conf", delete=False)
    tf.write(xml)
    tf.close()
    env["FONTCONFIG_FILE"] = tf.name
    return env, tf.name


if __name__ == "__main__":
    p2 = build_fig02()
    p3 = build_fig03()
    env, fc_path = make_fontconfig_env()
    try:
        for p in (p2, p3):
            subprocess.run(
                ["soffice", "--headless", "--convert-to", "pdf", "--outdir", OUT_DIR, p],
                check=True,
                env=env,
            )
            pdf = p.replace(".pptx", ".pdf")
            png_prefix = p.replace(".pptx", "_preview")
            subprocess.run(
                ["pdftoppm", "-png", "-r", "300", "-singlefile", pdf, png_prefix],
                check=True,
            )
            print("EXPORTED:", pdf)
    finally:
        if fc_path and os.path.exists(fc_path):
            os.unlink(fc_path)
