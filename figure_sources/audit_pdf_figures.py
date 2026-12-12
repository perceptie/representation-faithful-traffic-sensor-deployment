"""Check the nine print figures at their final, unscaled width."""
from pathlib import Path
import sys
import pymupdf

folder = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/"figures"
files=sorted(folder.glob("fig*.pdf"))
if [f.name[:5] for f in files] != [f"fig{i:02d}" for i in range(1,10)]:
    raise SystemExit("Expected exactly one file for each figure, 01 to 09")
issues=[]
for file in files:
    with pymupdf.open(file) as doc:
        page=doc[0]
        spans=[s for b in page.get_text("dict")["blocks"] for line in b.get("lines",[])
               for s in line["spans"] if s["text"].strip()]
        small=[s["text"] for s in spans if s["size"]<8]
        outside=[s["text"] for s in spans if not page.rect.contains(pymupdf.Rect(s["bbox"]))]
        missing=[f[3] for f in page.get_fonts() if not doc.extract_font(f[0])[3]]
        w=page.rect.width
        font=min((s["size"] for s in spans),default=0)
        print(f"{file.name}  width={w:.3f} bp  minimum={font:.3f} pt  "
              f"unembedded={missing}  sub8={small}  outside={outside}")
        if len(doc)!=1 or abs(w-143.4*72/25.4)>.04 or not spans or small or outside or missing:
            issues.append(file.name)
if issues:
    raise SystemExit("Inspect "+", ".join(issues))
