"""Native photo crop planning. Coordinates refer to the registered image, not the slide."""
from io import BytesIO
from typing import Annotated
from math import floor, ceil
from PIL import Image
from pydantic import Field, model_validator

from .contracts import Model, Id, contained
from .runtime import sha256


class PhotoSubject(Model):
    assetId: Id
    sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    subjectBox: tuple[float, float, float, float]
    zoom: bool = Field(default=False,strict=True,exclude_if=lambda v:not v)

    @model_validator(mode='after')
    def ordered(self):
        x, y, right, bottom = self.subjectBox
        if not (0 <= x < right <= 1 and 0 <= y < bottom <= 1):
            raise ValueError('请在照片内标出有宽度和高度的区域。')
        return self


PhotoSubjects = Annotated[dict[Id, PhotoSubject], Field(max_length=80)]


def linked_subjects(outline, spec, subjects, *, discard_unlinked=False):
    """Keep a manual mark only on the same slide, image and source, never an AI guess."""
    pages = {p['slideId']:p for p in outline['pages']}
    images = {a['assetId']:a for a in spec['assetManifest']['assets'] if a['kind']=='image'}
    kept = {}
    for sid, value in subjects.items():
        mark = PhotoSubject.model_validate(value)
        asset = images.get(mark.assetId)
        if (not asset or asset.get('sourceId') not in pages.get(sid,{}).get('sourceIds',[])
                or (asset.get('sha256') or '').lower()!=mark.sha256):
            if discard_unlinked:
                continue
            raise ValueError(f'{sid}：照片已变化或不属于本页，请重新标记主体。')
        kept[sid] = mark.model_dump(mode='json')
    return kept


def preview(root, spec, asset_id):
    asset = next((a for a in spec['assetManifest']['assets'] if a['assetId']==asset_id
                  and a['kind']=='image' and a.get('sourceId') in {s['sourceId'] for s in spec['sources']}),None)
    if not asset or not asset.get('sha256'):
        raise ValueError('无可标记的来源图片。')
    path = contained(root,asset['path'])
    if sha256(path)!=asset['sha256'].lower():
        raise ValueError('图片内容已变化，请重新导入。')
    with Image.open(path,formats=('JPEG','PNG')) as image:
        # PowerPoint uses the stored pixel axes. Strip EXIF when producing the preview.
        image.thumbnail((1200,900))
        buf = BytesIO()
        image.convert('RGBA').save(buf,format='PNG',exif=b'')
        return buf.getvalue()


def centered_crop(size, frame):
    aspect = (size[0]/size[1]) / (frame[0]/frame[1])
    x = max(0,(1-1/aspect)/2)
    y = max(0,(1-aspect)/2)
    return x,y,1-x,1-y


def crop_plan(size, frame, subject=None, *, zoom=False):
    """Pan the smallest distance that preserves the box. Work in OOXML 1/100000 units."""
    center = centered_crop(size,frame)
    unit = 100000
    bounds = [round(n*unit) for n in center]
    sides = []
    if subject is not None:
        for i, names in enumerate((('左','右'),('上','下'))):
            start, end = bounds[i], bounds[i+2]
            low = floor(subject[i]*unit+1e-8)
            high = ceil(subject[i+2]*unit-1e-8)
            if low < start:sides.append(names[0])
            if high > end:sides.append(names[1])
            if high-low > end-start:
                return dict(status='incompatible',centerCuts=sides,visibleBox=list(center))
            shift = min(low-start,max(high-end,0))
            bounds[i], bounds[i+2] = start+shift, end+shift
    if subject is not None and zoom:
        # Keep the original frame ratio, expand the selected rectangle on the short axis,
        # then clamp the window, not the subject, at the edge of the photograph.
        scale=max((ceil(subject[i+2]*unit-1e-8)-floor(subject[i]*unit+1e-8)) /
                  ((center[i+2]-center[i])*unit) for i in (0,1))
        for i in (0,1):
            span=min(unit,ceil((center[i+2]-center[i])*unit*scale))
            start=(floor(subject[i]*unit+1e-8)+ceil(subject[i+2]*unit-1e-8)-span)//2
            start=max(0,min(unit-span,start))
            bounds[i],bounds[i+2]=start,start+span
        return dict(status='detail',centerCuts=sides,visibleBox=[n/unit for n in bounds])
    return dict(status=('shifted' if sides else 'contained' if subject is not None else 'unmarked'),
                centerCuts=sides,visibleBox=[n/unit for n in bounds])


def title_tracking(text, width_pt, rule):
    """Reduce only positive letter spacing. The declared native frame and font stay fixed."""
    if not text or not rule or len(text.splitlines())!=1:
        return None
    original=rule['trackingPt']
    # Reserve the profile-specific allowance for ink overhang and the flanking rules.
    budget=(width_pt-rule['reservePt'])/len(text)-rule['fontPt']
    return max(0,min(original,floor(budget*100)/100))
