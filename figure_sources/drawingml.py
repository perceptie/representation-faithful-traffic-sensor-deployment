"""Small, deterministic DrawingML writer for single-panel PowerPoint figures.

One presentation per printed figure. Text is editable text, graph edges are
native freeform paths, and an optional PNG is a replaceable embedded picture.
All units are PostScript points. No project paths are stored in the output.
"""
from contextlib import contextmanager
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from tempfile import TemporaryDirectory
import subprocess

DIR = Path(__file__).resolve().parent
WIDTH = 143.4/25.4*72
DOC = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PRE = "http://schemas.openxmlformats.org/presentationml/2006/main"
DML = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS = f'xmlns:a="{DML}" xmlns:p="{PRE}" xmlns:r="{DOC}"'
HEADER = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
ROOT = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
COLOURS = ["172837","FFFFFF","334A61","F1F5FA","22558A","C64D32","147F78","7464AD",
           "E4A342","617285","22558A","7464AD"]


def pt(x):
    return round(x*12700)


def xfrm(x,y,w,h,group=False):
    bounds = f'<a:off x="{pt(x)}" y="{pt(y)}"/><a:ext cx="{pt(w)}" cy="{pt(h)}"/>'
    inside = bounds.replace("a:off","a:chOff").replace("a:ext","a:chExt") if group else ""
    return f'<a:xfrm>{bounds}{inside}</a:xfrm>'


def colour(c):
    return f'<a:solidFill><a:srgbClr val="{c.lstrip("#")}"/></a:solidFill>' if c else '<a:noFill/>'


def line(c=None,w=.8,dash=None,tip=None):
    style = f'<a:prstDash val="{dash}"/>' if dash else ""
    end=''
    if tip:
        size,both=tip
        head=f'type="triangle" w="{size}" len="{size}"'
        end=(f'<a:headEnd {head}/>' if both else '')+f'<a:tailEnd {head}/>'
    return f'<a:ln w="{pt(w)}" cap="rnd">{colour(c)}{style}<a:round/>{end}</a:ln>'


def relationships(*items):
    return ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+
            ''.join(f'<Relationship Id="rId{i}" Type="{DOC}/{kind}" Target="{target}"/>'
                    for i,(kind,target) in enumerate(items,1))+'</Relationships>')


def theme():
    keys = "dk1 lt1 dk2 lt2 accent1 accent2 accent3 accent4 accent5 accent6 hlink folHlink".split()
    cs = ''.join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k,v in zip(keys,COLOURS))
    face = '<a:latin typeface="Arial"/><a:ea typeface=""/><a:cs typeface=""/>'
    fills = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'*3
    lines = ''.join(f'<a:ln w="{pt(t)}">{colour("334A61")}</a:ln>' for t in (.5,1,1.5))
    effects = '<a:effectStyle><a:effectLst/></a:effectStyle>'*3
    return (f'<a:theme xmlns:a="{DML}" name="Roads"><a:themeElements>'
            f'<a:clrScheme name="Roads">{cs}</a:clrScheme><a:fontScheme name="Arial">'
            f'<a:majorFont>{face}</a:majorFont><a:minorFont>{face}</a:minorFont></a:fontScheme>'
            f'<a:fmtScheme name="Print"><a:fillStyleLst>{fills}</a:fillStyleLst>'
            f'<a:lnStyleLst>{lines}</a:lnStyleLst><a:effectStyleLst>{effects}</a:effectStyleLst>'
            f'<a:bgFillStyleLst>{fills}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>')


class Plate:
    def __init__(self,height):
        self.height=height
        self.parts=[]
        self.pictures=[]
        self.counter=1

    def prop(self,name):
        self.counter+=1
        return f'<p:cNvPr id="{self.counter}" name={quoteattr(name)}/>'

    @contextmanager
    def panel(self,name,x,y,w,h):
        self.parts.append(f'<p:grpSp><p:nvGrpSpPr>{self.prop(name)}<p:cNvGrpSpPr/>'
                          f'<p:nvPr/></p:nvGrpSpPr><p:grpSpPr>{xfrm(x,y,w,h,True)}</p:grpSpPr>')
        yield self
        self.parts.append('</p:grpSp>')

    def shape(self,name,bounds,kind,fill=None,stroke=None,lw=.7,dash=None,body='',tip=None):
        geom=kind if kind.startswith('<') else f'<a:prstGeom prst="{kind}"><a:avLst/></a:prstGeom>'
        self.parts.append(f'<p:sp><p:nvSpPr>{self.prop(name)}<p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
                          f'<p:spPr>{xfrm(*bounds)}{geom}{colour(fill)}{line(stroke,lw,dash,tip)}'
                          f'</p:spPr>{body}</p:sp>')

    def text(self,x,y,w,h,s,size=9,bold=False,c="172837",align="ctr",italic=False,name=None):
        opts = f'sz="{round(100*size)}" b="{int(bold)}" i="{int(italic)}"'
        run = (f'<a:p><a:pPr algn="{align}"><a:buNone/></a:pPr><a:r><a:rPr lang="en-US" {opts}>'
               f'{colour(c)}<a:latin typeface="Arial"/></a:rPr><a:t>{escape(s)}</a:t></a:r></a:p>')
        body = ('<p:txBody><a:bodyPr wrap="none" anchor="ctr" lIns="0" tIns="0" rIns="0" bIns="0">'
                f'<a:noAutofit/></a:bodyPr><a:lstStyle/>{run}</p:txBody>')
        self.shape(name or s,(x,y,w,h),'rect',body=body)

    def path(self,pts,stroke,lw=1,fill=None,dash=None,closed=False,name='Path',tip=None):
        x,y=map(min,zip(*pts))
        w,h=[max(max(p)-min(p),.01) for p in zip(*pts)]
        geo=('<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/>'
             f'<a:rect l="l" t="t" r="r" b="b"/><a:pathLst><a:path w="{pt(w)}" h="{pt(h)}">')
        for i,(a,b) in enumerate(pts):
            k='lnTo' if i else 'moveTo'
            geo+=f'<a:{k}><a:pt x="{pt(a-x)}" y="{pt(b-y)}"/></a:{k}>'
        geo+=('<a:close/>' if closed else '')+'</a:path></a:pathLst></a:custGeom>'
        self.shape(name,(x,y,w,h),geo,fill,stroke,lw,dash,tip=tip)

    def image(self,x,y,w,h,path,name):
        self.pictures.append(path)
        self.parts.append(f'<p:pic><p:nvPicPr>{self.prop(name)}<p:cNvPicPr/><p:nvPr/></p:nvPicPr>'
                          f'<p:blipFill><a:blip r:embed="rId{1+len(self.pictures)}"/><a:stretch>'
                          f'<a:fillRect/></a:stretch></p:blipFill><p:spPr>{xfrm(x,y,w,h)}'
                          '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>')

    def save(self,stem):
        out = DIR/'pptx_sources'/(stem+'.pptx')
        out.parent.mkdir(exist_ok=True)
        background='<p:bg><p:bgPr>'+colour("FFFFFF")+'<a:effectLst/></p:bgPr></p:bg>'
        full = f'<p:cSld>{background}<p:spTree>{ROOT}{"".join(self.parts)}</p:spTree></p:cSld>'
        empty = f'<p:cSld><p:spTree>{ROOT}</p:spTree></p:cSld>'
        inherit = '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
        base = "application/vnd.openxmlformats-officedocument."
        content = {'ppt/presentation.xml':'presentationml.presentation.main',
                   'ppt/slides/slide1.xml':'presentationml.slide',
                   'ppt/slideLayouts/slideLayout1.xml':'presentationml.slideLayout',
                   'ppt/slideMasters/slideMaster1.xml':'presentationml.slideMaster',
                   'ppt/theme/theme1.xml':'theme'}
        files = {
            '[Content_Types].xml': ('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
              '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
              '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>'
              +''.join(f'<Override PartName="/{k}" ContentType="{base}{v}+xml"/>' for k,v in content.items())+'</Types>'),
            '_rels/.rels':relationships(('officeDocument','ppt/presentation.xml')),
            'ppt/presentation.xml':(f'<p:presentation {NS}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/>'
             '</p:sldMasterIdLst><p:sldIdLst><p:sldId id="256" r:id="rId2"/></p:sldIdLst>'
             f'<p:sldSz cx="{pt(WIDTH)}" cy="{pt(self.height)}" type="custom"/>'
             '<p:notesSz cx="6858000" cy="9144000"/></p:presentation>'),
            'ppt/_rels/presentation.xml.rels':relationships(('slideMaster','slideMasters/slideMaster1.xml'),
                                                           ('slide','slides/slide1.xml')),
            'ppt/theme/theme1.xml':theme(),
            'ppt/slideMasters/slideMaster1.xml':(f'<p:sldMaster {NS}>{empty}'
               '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
               'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
               '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>'),
            'ppt/slideMasters/_rels/slideMaster1.xml.rels':relationships(('slideLayout','../slideLayouts/slideLayout1.xml'),
                                                                         ('theme','../theme/theme1.xml')),
            'ppt/slideLayouts/slideLayout1.xml':f'<p:sldLayout {NS} type="blank" preserve="1">{empty}{inherit}</p:sldLayout>',
            'ppt/slideLayouts/_rels/slideLayout1.xml.rels':relationships(('slideMaster','../slideMasters/slideMaster1.xml')),
            'ppt/slides/slide1.xml':f'<p:sld {NS}>{full}{inherit}</p:sld>',
            'ppt/slides/_rels/slide1.xml.rels':relationships(('slideLayout','../slideLayouts/slideLayout1.xml'),
                                          *(('image',f'../media/img{i}.png') for i,_ in enumerate(self.pictures)))}
        with ZipFile(out,'w') as z:
            for name,data in files.items():
                z.writestr(ZipInfo(name),HEADER+data,compress_type=ZIP_DEFLATED)
            for i,path in enumerate(self.pictures):
                z.writestr(ZipInfo(f'ppt/media/img{i}.png'),path.read_bytes(),compress_type=ZIP_DEFLATED)
        return out


def export(outputs):
    dest=DIR.parent/'figures'
    dest.mkdir(exist_ok=True)
    with TemporaryDirectory() as folder:
        profile=(Path(folder)/'profile').as_uri()
        subprocess.run(['soffice',f'-env:UserInstallation={profile}','--headless','--convert-to',
                        'pdf:impress_pdf_Export:{"UseLosslessCompression":{"type":"boolean","value":"true"},'
                        '"ReduceImageResolution":{"type":"boolean","value":"false"}}',
                        '--outdir',folder,*outputs], check=True)
        for f in outputs:
            pdf=Path(folder)/f.with_suffix('.pdf').name
            if not pdf.is_file():
                raise RuntimeError(f'Export failed for {f.name}')
            (dest/pdf.name).write_bytes(pdf.read_bytes())
