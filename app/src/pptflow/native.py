"""Small python-pptx toolbox for interchangeable Skill and workflow runners.

All coordinates and text sizes use points. Saving is explicit; importing this
module does not create tasks, impose a workflow, or modify a workbench project.
"""
from pathlib import Path
from pptx import Presentation
from pptx.util import Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE


def create(width=960,height=540):
    deck=Presentation();deck.slide_width=Pt(width);deck.slide_height=Pt(height)
    return deck


def open_deck(path):
    return Presentation(str(path))


def add_slide(deck):
    return deck.slides.add_slide(deck.slide_layouts[6])


def add_text(slide,text,box,*,font='Microsoft YaHei',size=24,color='18212B',bold=False):
    shape=slide.shapes.add_textbox(*[Pt(v) for v in box])
    paragraph=shape.text_frame.paragraphs[0];paragraph.text=text
    paragraph.font.name=font;paragraph.font.size=Pt(size);paragraph.font.bold=bold
    paragraph.font.color.rgb=RGBColor.from_string(color.lstrip('#'))
    return shape


def add_shape(slide,box,*,kind='rect',fill='3156E4'):
    shape=slide.shapes.add_shape({'rect':MSO_SHAPE.RECTANGLE,'ellipse':MSO_SHAPE.OVAL,'roundRect':MSO_SHAPE.ROUNDED_RECTANGLE}[kind],*[Pt(v) for v in box])
    shape.fill.solid();shape.fill.fore_color.rgb=RGBColor.from_string(fill.lstrip('#'))
    return shape


def add_image(slide,path,box):
    return slide.shapes.add_picture(str(path),*[Pt(v) for v in box])


def add_table(slide,rows,box):
    table=slide.shapes.add_table(len(rows),len(rows[0]),*[Pt(v) for v in box]).table
    for r,row in enumerate(rows):
        for c,value in enumerate(row):table.cell(r,c).text=str(value)
    return table


def save(deck,path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);deck.save(str(path))
    return path


def inspect(path):
    deck=open_deck(path)
    return dict(widthPt=deck.slide_width.pt,heightPt=deck.slide_height.pt,
        slides=[dict(index=i+1,objects=[dict(id=s.shape_id,name=s.name,type=str(s.shape_type),
            boxPt=dict(x=s.left.pt,y=s.top.pt,w=s.width.pt,h=s.height.pt),text=s.text if s.has_text_frame else None)
            for s in page.shapes]) for i,page in enumerate(deck.slides)])
