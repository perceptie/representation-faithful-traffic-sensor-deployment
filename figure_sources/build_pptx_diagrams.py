"""Native PowerPoint graph and flowchart. One slide per print figure.
The two layouts use a comparison row and a branching workflow.
Run from the repository root. LibreOffice exports the editable sources.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import run
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE as Shape, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Pt, Mm

ROOT = Path(__file__).resolve().parents[1]
INK, BLUE, TEAL, ORANGE = "162A3B", "204979", "007668", "B74613"
PALE, MINT, GREY, WHITE = "EBF2F8", "E6F4F1", "536779", "FFFFFF"
rgb = RGBColor.from_string


def new(height):
    global prs, slide
    prs = Presentation()
    prs.slide_width, prs.slide_height = Mm(143.4), Pt(height)
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    props = prs.core_properties
    props.author = props.last_modified_by = props.comments = ""
    props.title = "Road network representation"


def flat(obj):
    obj.shadow.inherit=False
    for el in obj._element.iter():
        if el.tag.endswith("effectRef"):
            el.set("idx","0")


def box(s,x,y,w,h,fill=None,stroke=None,colour=INK,size=8.6,bold=False,
        shape=Shape.RECTANGLE,left=False):
    obj = slide.shapes.add_shape(shape,Pt(x),Pt(y),Pt(w),Pt(h))
    obj.name = s.replace("\n"," ") or "Node"
    flat(obj)
    if fill:
        obj.fill.solid()
        obj.fill.fore_color.rgb = rgb(fill)
    else:
        obj.fill.background()
    if stroke:
        obj.line.color.rgb = rgb(stroke)
        obj.line.width = Pt(.85)
    else:
        obj.line.fill.background()
    tf = obj.text_frame
    tf.auto_size=MSO_AUTO_SIZE.NONE
    tf.word_wrap=False
    tf.vertical_anchor=MSO_ANCHOR.MIDDLE
    tf.margin_top=tf.margin_bottom=tf.margin_left=tf.margin_right=0
    for j,line in enumerate(s.split("\n")):
        p = tf.add_paragraph() if j else tf.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT if left else PP_ALIGN.CENTER
        p.space_before=p.space_after=Pt(0)
        p.line_spacing=Pt(size*1.18)
        r = p.add_run()
        r.text=line
        r.font.name="Arial"
        r.font.size=Pt(size)
        r.font.color.rgb=rgb(colour)
        r.font.bold=bold
    return obj


def line(x,y,u,v,c=GREY,arrow=True,dash=False,lw=.95):
    ln=slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,Pt(x),Pt(y),Pt(u),Pt(v))
    ln.name="Transfer" if dash else "Connection"
    flat(ln)
    ln.line.color.rgb=rgb(c)
    ln.line.width=Pt(lw)
    node=ln.line._get_or_add_ln()
    if dash:
        d=OxmlElement("a:prstDash")
        d.set("val","dash")
        node.append(d)
    if arrow:
        t=OxmlElement("a:tailEnd")
        t.set("type","triangle")
        t.set("w","med")
        t.set("len","med")
        node.append(t)


def path(points,c=GREY,dash=False):
    for k,(a,b) in enumerate(zip(points,points[1:])):
        line(*a,*b,c,k==len(points)-2,dash,1.15)


def title(x,y,w,s):
    box(s,x,y,w,15,size=9.4,bold=True,left=True).name="Panel heading"


def node(x,y,s,c=BLUE,fill=WHITE):
    box(s,x-8,y-8,16,16,fill,c,c,8.6,True,Shape.OVAL)


def export(stem):
    p=ROOT/"figure_sources"/"pptx_sources"/(stem+".pptx")
    p.parent.mkdir(exist_ok=True)
    prs.save(p)
    with TemporaryDirectory() as folder:
        run(["soffice","-env:UserInstallation="+Path(folder).as_uri(),"--headless",
             "--convert-to","pdf","--outdir",str(ROOT/"figures"),str(p)],check=True)


def merges():
    new(142)
    title(2,0,142,"a   A private round trip")
    title(155,0,249,"b   Two individually safe merges")
    line(144,3,144,138,"CEDAE2",False)
    for x,y,u,v in [(26,61,59,38),(76,38,111,61),(111,73,76,96),(59,96,26,73)]:
        line(x,y,u,v,BLUE,True,False,1.1)
    for x in (19,118):
        node(x,67,"a",TEAL,MINT)
    for y in (33,101):
        node(68,y,"–",GREY)
    box("Unowned junctions",1,117,137,17,colour=GREY)
    for y,L in ((31,"g"),(104,"h")):
        path([(166,58 if y==31 else 76),(166,y),(270,y)],BLUE)
        path([(288,y),(392,y),(392,58 if y==31 else 76)],BLUE)
        node(279,y,L,ORANGE,"FFF2E8")
    xs=[166,199,231,263,295,327,359,392]
    for x,u in zip(xs,xs[1:]):
        line(x+8,67,u-8,67,BLUE,True,False,1.1)
    for x,s in zip(xs,"sagabhbt"):
        if s in "gh":
            node(x,67,s,ORANGE,"FFF2E8")
        elif s in "st":
            node(x,67,s,INK,PALE)
        else:
            node(x,67,s)
    path([(199,59),(199,47),(263,47),(263,59)],ORANGE,True)
    path([(295,75),(295,87),(359,87),(359,75)],ORANGE,True)
    box("Merge a",204,33,54,12,colour=ORANGE)
    box("Merge b",300,89,54,12,colour=ORANGE)
    box("Buy g and h. The joint shortcut still reaches t.",150,117,254,17,colour=GREY)
    export("fig02_merges")


def process():
    new(235)
    title(2,0,265,"a   Optimize on the chosen network")
    title(282,0,122,"b   Audit a fixed plan")
    line(272,3,272,232,"CEDAE2",False)
    box("Safe contractions and mandatory sites",9,21,244,20,PALE,BLUE,BLUE,8.6,True)
    for x in (65,197):
        line(x,41,x,53,BLUE)
    box("Valid cuts and dual\nLower bound",9,53,112,29,WHITE,BLUE)
    box("Verified candidate\nUpper bound",141,53,112,29,WHITE,BLUE)
    path([(65,82),(65,107),(90,107)],BLUE)
    path([(197,82),(197,107),(172,107)],BLUE)
    box("Equal?",90,89,82,36,PALE,BLUE,BLUE,8.6,True,Shape.DIAMOND)
    line(131,125,131,139,TEAL)
    box("Yes",135,125,22,12,colour=TEAL)
    box("Optimum certified",85,139,92,21,MINT,TEAL,TEAL,8.5,True)
    path([(110,116),(11,116),(11,166),(59,166),(59,181)],ORANGE)
    box("No",28,117,20,14,colour=ORANGE)
    box("Solve integer master",8,181,106,21,PALE,BLUE)
    path([(37,202),(37,222),(261,222),(261,128),(161,128),(161,139)],TEAL)
    box("No cheaper plan exists",77,207,118,13,colour=TEAL)
    line(114,191,154,191,BLUE)
    box("Exact separation",154,181,105,21,PALE,BLUE)
    path([(206,181),(206,150),(177,150)],TEAL)
    box("Pass",210,143,43,14,colour=TEAL)
    path([(179,181),(179,171),(78,171),(78,181)],ORANGE)
    box("Add a violated cut",81,159,94,12,colour=ORANGE)
    box("Returned sites",284,21,118,20,PALE,BLUE,BLUE,8.6,True)
    line(343,41,343,53,BLUE)
    box("Replay each trip on\nthe physical network",284,53,118,29,WHITE,BLUE)
    line(343,82,343,94,BLUE)
    box("Any missed trip?",284,94,118,22,WHITE,BLUE,BLUE,8.55,True)
    line(315,116,315,139,ORANGE)
    box("Yes",317,119,24,14,colour=ORANGE)
    box("Fix purchases and\nminimize additions",284,139,92,29,"FFF3E9",ORANGE)
    path([(390,116),(390,181)],TEAL)
    box("No",379,119,22,14,WHITE,None,TEAL)
    line(330,168,330,181,TEAL)
    box("Feasible total cost",284,181,118,21,MINT,TEAL,TEAL,8.6,True)
    export("fig03_audit")


if __name__=="__main__":
    merges()
    process()
