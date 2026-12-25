"""Estimate local contrast for the TeX labels in a complete PDF build.

Usage: python3 -B checks/contrast.py ../rendered > ../contrast.json
No PDF is modified on disk. A second render removes filled text in memory
but leaves dark outlines, colored panels and photographs in place.
"""
from pathlib import Path
import json
import re
import sys
import numpy as np
import pymupdf as fitz

if not __debug__:
    raise RuntimeError("Run without -O to enable validation.")
here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
import build
edition = json.loads((here / 'edition.json').read_bytes())
directory = Path(sys.argv[1]).resolve()
coeffs = np.array([.2126, .7152, .0722])
linear = np.array([((k/255+.055)/1.055)**2.4 if k > 10 else k/3294.6 for k in range(256)])

def pixels(page):
    pix = page.get_pixmap(dpi=300, alpha=False, colorspace=fitz.csRGB)
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3)

def analyze(n, pdf):
    page = pdf[0]
    factor = edition[n]['mm'] * 72 / 25.4 / page.rect.width
    runs = page.get_texttrace()
    normal = pixels(page)
    for obj in page.get_contents():
        buf = pdf.xref_stream(obj)
        # The map labels have a second, darker, outline-only pass (Tr=1).
        assert not re.search(rb'[2-7] Tr', buf)
        pdf.update_stream(obj, b'BT 3 Tr ET\n' + buf.replace(b'0 Tr', b'3 Tr'))
    back = pixels(pdf.reload_page(page))
    change = np.max(np.abs(normal.astype(np.int16) - back), axis=-1)
    samples, halos = [], 0
    for run in runs:
        rgb = tuple(round(t * 255) for t in run['color'])
        if len(rgb) == 1:
            rgb *= 3
        if run['type'] == 1:
            assert build.journal == 'TA' and n in ['1', '2'] and rgb == (14, 27, 46)
            chars = [q[0] for q in run['chars']]
            assert any(s['type'] == 0 and min(s['color']) > .99 and
                       [q[0] for q in s['chars']] == chars for s in runs)
            halos += 1
            continue
        assert len(rgb) == 3 and run['opacity'] >= .99 and run['type'] == 0
        ink = np.array(rgb)
        x, y, x1, y1 = (fitz.Rect(run['bbox']) * fitz.Matrix(300/72, 300/72)).irect
        region = np.s_[max(0, y):y1, max(0, x):x1]
        dominant = np.abs(normal[region].astype(np.int16) - ink).max(axis=2) < 38
        background = back[region][dominant & (change[region] > 12)]
        assert len(background), (n, run['bbox'])
        fg = linear[ink] @ coeffs
        bg = linear[background] @ coeffs
        ratio = (np.maximum(fg, bg) + .05) / (np.minimum(fg, bg) + .05)
        samples.append(dict(sRGB='#'+bytes(rgb).hex().upper(),
                            pt=round(run['size'] * factor, 3),
                            bbox_bp=[round(v, 2) for v in run['bbox']],
                            median=round(float(np.median(ratio)), 3),
                            p05=round(float(np.percentile(ratio, 5)), 3)))
    assert samples and len(samples) + halos == len(runs)
    colors = sorted(set(s['sRGB'] for s in samples))
    return dict(text_spans=len(runs), halo_strokes=halos, sampled=len(samples),
                white_spans=sum(s['sRGB'] == '#FFFFFF' for s in samples),
                lowest_median=min(s['median'] for s in samples),
                lowest_p05=min(s['p05'] for s in samples),
                review=[s for s in samples if s['median'] < 4.5],
                colors={c:min(s['median'] for s in samples if s['sRGB'] == c) for c in colors})

method = """Render PDF at 300 dpi twice, with and without filled text via Tr=3 in a separate in-memory copy. Preserve the map labels with their dark outline backing. Per span, sample pixels with max-channel change > 12 and rendered RGB within 37 levels of the declared ink. Compare declared sRGB luminance to local background using (L1+0.05)/(L2+0.05). Screening only, not an accessibility or physical print claim."""
figures = {}
for number, (_, filename) in build.spec.items():
    with fitz.open(directory / filename) as doc:
        figures[number] = analyze(number, doc)
print(json.dumps(dict(method=method, figures=figures), indent=2))
