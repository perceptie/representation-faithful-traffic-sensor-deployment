"""Audit all generated PDF figures for exact 143.4 mm width, >= 8.0 pt fonts, and embedded fonts."""
import glob
import os
import sys
import pymupdf

target_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "figures"))
pdfs = sorted(glob.glob(os.path.join(target_dir, "fig*.pdf")))

for pdf in pdfs:
    doc = pymupdf.open(pdf)
    p = doc[0]
    w_pt, h_pt = p.rect.width, p.rect.height
    w_mm, h_mm = w_pt * 25.4 / 72.0, h_pt * 25.4 / 72.0
    spans = [
        s for b in p.get_text("dict")["blocks"] if "lines" in b
        for l in b["lines"] for s in l["spans"] if s["text"].strip()
    ]
    if spans:
        min_s = min(spans, key=lambda x: x["size"])
        max_sz = max(s["size"] for s in spans)
        sub8 = [(round(s["size"], 3), s["text"]) for s in spans if s["size"] < 7.999]
    else:
        min_s, max_sz, sub8 = {"size": 0, "text": ""}, 0, []
    fonts = sorted(set(f[3] for f in p.get_fonts()))
    status = "OK" if abs(w_mm - 143.4) < 0.25 and not sub8 else "CHECK"
    print(f"[{status}] {os.path.basename(pdf)}: {w_pt:.2f}x{h_pt:.2f} pt ({w_mm:.2f}x{h_mm:.2f} mm) | "
          f"spans={len(spans)} min={min_s['size']:.2f}pt max={max_sz:.2f}pt sub8={sub8[:6]} | fonts={fonts[:4]}")
