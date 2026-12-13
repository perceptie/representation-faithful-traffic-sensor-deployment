"""Check final-size PDF plates, embedded fonts and editable PowerPoint sources."""
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile
import pymupdf as pdf

DIR=Path(__file__).resolve().parent
EXPECTED=143.4/25.4*72
files=sorted((DIR.parent/"figures").glob("*.pdf"))
if not __debug__:
    raise SystemExit("Run with assertions enabled")
assert len(files)==11
for i,path in enumerate(files,1):
    assert path.name.startswith(f"fig{i:02}_")
    with pdf.open(path) as doc:
        assert len(doc)==1
        page=doc[0]
        box=page.rect
        assert abs(box.width-EXPECTED)<.04
        fonts=page.get_fonts()
        for ref,ext,kind,name,*rest in fonts:
            assert kind!="Type3" and doc.extract_font(ref)[3], (path,name)
        spans=[s for b in page.get_text("dict",flags=pdf.TEXTFLAGS_TEXT,clip=pdf.INFINITE_RECT())["blocks"]
               for line in b["lines"] for s in line["spans"] if s["text"].strip()]
        low=min(s["size"] for s in spans)*EXPECTED/box.width
        assert low>=8.0
        for s in spans:
            assert box.contains(pdf.Rect(s["bbox"])),(path,s["text"],s["bbox"])
        assert len(page.get_drawings())>10
        rasters=page.get_image_info()
        assert len(rasters)==int(i==1)
        if rasters:
            r=rasters[0]
            rbox=pdf.Rect(r["bbox"])
            assert min(r["width"]/rbox.width,r["height"]/rbox.height)*72>=300
        print(path.stem,f"{box.width:.2f} x {box.height:.2f} bp, min {low:.2f} pt,"
              f" {len(rasters)} raster, {len(spans)} text spans inside page")
    pptx=DIR/"pptx_sources"/(path.stem+".pptx")
    assert pptx.exists()==(i in (1,3,4))
    if pptx.exists():
        with ZipFile(pptx) as f:
            assert f.testzip() is None
            for member in f.namelist():
                if member.endswith((".xml",".rels")):
                    ET.fromstring(f.read(member))
            slide=ET.fromstring(f.read("ppt/slides/slide1.xml"))
            assert len(slide.findall(".//{*}sp"))>=25
            assert len(slide.findall(".//{*}grpSp"))>=2
            assert len(slide.findall(".//{*}t"))>=8
            if i==1:
                assert f.read("ppt/media/img0.png")==(DIR/"gantry.png").read_bytes()
