"""Compile the vector figures and produce 300 dpi proofs."""
from pathlib import Path
import hashlib, os, re, shutil, subprocess, sys, tempfile
import pymupdf as fitz
SRC=Path(__file__).resolve().parent
def run(argv,cwd,extra=None):
    env={**os.environ,'SOURCE_DATE_EPOCH':'1796083200','FORCE_SOURCE_DATE':'1','TZ':'UTC',
         'PYTHONDONTWRITEBYTECODE':'1','TEXINPUTS':'.:','PYTHONPATH':str(SRC),**(extra or {})}
    result=subprocess.run(list(map(str,argv)),cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    msg=result.stdout.decode(errors='replace')
    if result.returncode:raise RuntimeError(str(argv)+'\n'+msg[-2350:])
    return msg
def tex(folder,stem,reps=1):
    for _ in range(reps):
        run(['pdflatex','-shell-restricted','-interaction=nonstopmode','-file-line-error','-halt-on-error',stem+'.tex'],folder)
    lines=(folder/(stem+'.log')).read_text(errors='replace').splitlines()
    issues=[l for l in lines if re.search(r"(?i)\bwarning(?=:|--| \()|^! |^Overfull |^Underfull |^Missing character:",l)]
    if issues:raise RuntimeError((stem,issues[:10]))
    return folder/(stem+'.pdf')
def publish(pdf,target):
    target.parent.mkdir(exist_ok=True,parents=True)
    if target.name=='fig05_reductions.pdf':
        # pdfTeX wraps imported, opaque road-only subfigures in nonisolating groups.
        # Remove only these grouping instructions. Do not alter map paths or colors.
        with fitz.open(pdf) as doc:
            page=doc[0]; forms=page.get_xobjects()
            assert len(forms)==5 and doc.xref_get_key(page.xref,'Group')[0]=='null'
            # Grouped and direct compositing use different final RGB rounding.
            # Compare every vector operator, text glyph and the exact coverage plane.
            drawings=page.get_drawings()
            text=page.get_text('dict',flags=0)
            coverage=[page.get_pixmap(dpi=res,alpha=True).samples[3::4] for res in (300,600)]
            streams={i:doc.xref_stream(i) for i,*_ in forms}
            for i,stream in streams.items():
                typ,g=doc.xref_get_key(i,'Group')
                assert b' gs' not in stream and b' Do' not in stream
                if typ!='null':
                    assert typ=='dict' and '/S/Transparency' in g and 'true' not in g and '/CS' not in g
                    # Delete the key itself. /Group null can fail strict PDF interpreters.
                    handle=fitz.mupdf.pdf_document_from_fz_document(doc.this)
                    obj=fitz.mupdf.pdf_load_object(handle,i)
                    fitz.mupdf.pdf_dict_dels(obj,'Group')
                    assert 'Group' not in doc.xref_get_keys(i)
            doc.save(target,no_new_id=True)
            with fitz.open(target) as checked:
                assert all(checked.xref_stream(i)==stream for i,stream in streams.items())
                assert checked[0].get_drawings()==drawings and checked[0].get_text('dict',flags=0)==text
                assert [checked[0].get_pixmap(dpi=res,alpha=True).samples[3::4] for res in (300,600)]==coverage
    elif pdf!=target:shutil.copyfile(pdf,target)
    if shutil.which('qpdf'):run(['qpdf','--check',target],target.parent)
    if shutil.which('gs'):run(['gs','-q','-dSAFER','-dBATCH','-dNOPAUSE','-dPDFSTOPONERROR','-sDEVICE=nullpage',target],target.parent)
    with fitz.open(target) as doc:
        assert len(doc)==1
        page=doc[0]
        for font in page.get_fonts(full=True):
            assert font[2]!='Type3' and doc.extract_font(font[0])[3],font
        assert page.get_text().strip() and page.get_drawings()
        pix=page.get_pixmap(dpi=300,alpha=False)
        pix.save(target.with_suffix('.png'))
        print(f'{target.name}: {page.rect.width:.3f} x {page.rect.height:.3f} bp, {pix.width} x {pix.height} px',flush=True)
def verify_frozen():
    if not __debug__ or os.getenv("PYTHONOPTIMIZE"):raise RuntimeError('Use Python with assertions enabled')
    for line in (SRC/'inputs.sha256').read_text().splitlines():
        h,f=line.split('  ',1)
        if hashlib.sha256((SRC/f).read_bytes()).hexdigest()!=h:raise ValueError('Frozen input changed: '+f)
