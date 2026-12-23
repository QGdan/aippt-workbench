"""在本地原版副本上比较图文页，按需填充一页原生文字和照片。"""
import argparse
import base64
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
from unicodedata import east_asian_width

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Pt
from pptx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app/src'))
from pptflow.agent.template_adaptation import compose
from pptflow.office_bridge import walk_native_shapes
from pptflow.runtime import read_json, write_json
from pptflow.template_library import snapshot


def crop_for_frame(size, frame):
    aspect = (size[0] / size[1]) / (frame.width / frame.height)
    horizontal = max(0, (1 - 1 / aspect) / 2)
    vertical = max(0, (1 - aspect) / 2)
    return horizontal, vertical, 1 - horizontal, 1 - vertical


def fits(shape, bounds, text):
    # Capacity estimate for an explicitly sized Chinese text frame. Office is authoritative.
    frame = shape.text_frame
    font = frame.paragraphs[0].runs[0].font.size.pt
    width = bounds[2] - frame.margin_left.pt - frame.margin_right.pt
    height = bounds[3] - frame.margin_top.pt - frame.margin_bottom.pt
    lines = text.splitlines()
    props = frame.paragraphs[0].runs[0]._r.rPr
    spacing = int(props.get('spc', 0))/100 if props is not None else 0

    def line_width(line):
        units = sum(1 if east_asian_width(c) in 'WF' else 0.56 for c in line)
        return units*font + len(line)*spacing

    return bool(lines) and max(map(line_width, lines)) <= width and len(lines)*font <= height


def evaluate(slide, profile, brief, size):
    page = profile['sourceSlide']
    objects = {s.shape_id: (s, box) for s, _, _, box in walk_native_shapes(slide.shapes)}
    photo = next(s for s in slide.shapes if s.shape_id == profile['photo'])
    if photo.shape_type != MSO_SHAPE_TYPE.PICTURE:
        raise ValueError('图框声明与原件不匹配')
    crop = crop_for_frame(size, photo)
    x, y, right, bottom = brief['subjectBox']
    reasons = []
    if not (crop[0] <= x < right <= crop[2] and crop[1] <= y < bottom <= crop[3]):
        reasons.append('居中裁切会损失图片主体')
    if brief['relation'] != profile['relation']:
        reasons.append('内容关系不匹配')
    blocks = list(brief['items'])
    pairs = profile['pairs']
    context_on_slide = bool(brief.get('context')) and len(pairs) == len(blocks) + 1
    if context_on_slide:
        blocks.insert(0, brief['context'])
    if len(pairs) != len(blocks):
        reasons.append('分组数量不匹配')
    values = {profile['title']: brief['shortTitle']}
    for (heading, body), (title, text) in zip(pairs, blocks):
        values[heading] = title
        # Preserve supplied line breaks when possible, including in a page with no context block.
        shape, bounds = objects[body]
        values[body] = text if fits(shape, bounds, text) else ''.join(text.splitlines())
    values.update({key: f'{i:02}' for i, key in enumerate(profile.get('numbers', []), 1)})
    for key, text in values.items():
        shape, bounds = objects[key]
        if key == profile['title'] and profile.get('titleWidthPt'):
            bounds = (*bounds[:2], profile['titleWidthPt'], bounds[3])
        if not fits(shape, bounds, text):
            reasons.append(f'文字框 {key} 预计容纳不下')
    if {k for k, (s, _) in objects.items() if s.has_text_frame and s.text.strip()} != set(values):
        reasons.append('尚有未绑定的样例文字')
    return dict(sourceSlide=page, layout=profile['layout'], photo=photo.shape_id,
                contextOnSlide=context_on_slide, crop=crop,
                retainedArea=round((crop[2]-crop[0])*(crop[3]-crop[1]), 4),
                reasons=reasons, texts=[dict(shapeId=k, text=v) for k, v in values.items()])


def bind_photo(slide, choice, image):
    shape = next(s for s in slide.shapes if s.shape_id == choice['photo'])
    blip = shape._element.find('p:blipFill/a:blip', shape._element.nsmap)
    embed = qn('r:embed')
    old = {node.get(embed) for node in blip.iter() if node.get(embed)}
    _, rid = slide.part.get_or_add_image_part(BytesIO(image))
    # Drop the original image's WDP editing layer, effects and mirrored orientation.
    for child in list(blip):
        blip.remove(child)
    blip.set(embed, rid)
    for name in ('flipH', 'flipV'):
        shape._element.spPr.xfrm.attrib.pop(name, None)
    shape._element.nvPicPr.cNvPr.set('descr', choice['altText'])
    x, y, right, bottom = choice['crop']
    shape.crop_left, shape.crop_top = x, y
    shape.crop_right, shape.crop_bottom = 1-right, 1-bottom
    for key in old:
        if not any(key in node.attrib.values() for node in slide._element.iter()):
            slide.part.drop_rel(key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', type=Path, default=ROOT/'app/template-packs/green-gold-photo.json')
    parser.add_argument('--brief', type=Path, default=ROOT/'workflow/fixtures/earth-photo/visual-brief.json')
    parser.add_argument('--exclude-page', type=int, action='append', default=[],
                        help='Exclude an original page from this selection, e.g. --exclude-page 7')
    parser.add_argument('--output', type=Path, help='Omit to rank only. Writes a new directory.')
    args = parser.parse_args()
    profile, brief = read_json(args.profile), read_json(args.brief)
    case = read_json(args.brief.with_name('case.json'))
    outline = case['outline']
    page = next(p for p in outline['pages'] if p['slideId'] == brief['slideId'])
    source = next(s for s in case['sources'] if s['sourceId'] == brief['imageSource'] and s['sourceId'] in page['sourceIds'])
    image = (args.brief.parent/source['file']).read_bytes()
    pack = snapshot(profile['family'])[0]
    data = base64.b64decode(pack['nativePptxData'])
    if (pack['revision'] != profile['revision'] or sha256(data).hexdigest() != profile['sha256']
            or sha256(image).hexdigest() != source['sha256']):
        parser.error('输入文件已经变化，需要重新核对原页和图片范围')
    deck = Presentation(BytesIO(data))
    with Image.open(BytesIO(image)) as photo:
        choices = [evaluate(deck.slides[p['sourceSlide']-1], p, brief, photo.size) for p in profile['pages']]
    for candidate in choices:
        if candidate['sourceSlide'] in args.exclude_page:
            candidate['reasons'].append('本次要求更换该版式')
    usable = [c for c in choices if not c['reasons']]
    usable.sort(key=lambda c: (c['contextOnSlide'], c['retainedArea']), reverse=True)
    choice = usable[0] if usable else None
    report = dict(family=profile['family'], sourceSha256=profile['sha256'], slideId=page['slideId'],
                  candidates=choices, ranked=[c['sourceSlide'] for c in usable], modelCalls=0)
    print(json.dumps(dict(ranked=report['ranked'], candidates=[{k:v for k,v in c.items() if k!='texts'} for c in choices]), ensure_ascii=False))
    if not choice:
        if args.output:
            parser.error('没有适合当前内容的原页，已保留原稿')
        return
    if not args.output:
        return
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    n = choice['sourceSlide']
    choice['altText'] = brief.get('altText', brief['shortTitle'])
    chosen = next(row for row in profile['pages'] if row['sourceSlide'] == n)
    report['profile'] = chosen
    # Work only on the exact local original specified in this separate pilot profile.
    pack = dict(pack, adaptation={'pages': profile['pages']})
    fill = dict(sourceSlide=n, texts=choice['texts'], replaceShapeIds=[])
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        draft = compose(pack, [fill], Path(scratch))
        result = Presentation(draft)
        slide = result.slides[0]
        bind_photo(slide, choice, image)
        for shape, _, _, _ in walk_native_shapes(slide.shapes):
            if shape.shape_id == chosen['title'] and chosen.get('titleWidthPt'):
                center = shape.left + shape.width // 2
                shape.width = Pt(chosen['titleWidthPt'])
                shape.left = center - shape.width // 2
            ink = chosen.get('bodyInk', {}).get(str(shape.shape_id))
            if ink:
                for paragraph in shape.text_frame.paragraphs:
                    for run in paragraph.runs:
                        run.font.color.rgb = RGBColor.from_string(ink)
        notes = [page['title'], page['notes'], *outline.get('limitations', []), source['origin']]
        if not choice['contextOnSlide'] and brief.get('context'):
            context = ''.join(brief['context'][1].splitlines())
            if context not in page['notes']:
                notes.append(context)
        slide.notes_slide.notes_text_frame.text = '\n\n'.join(dict.fromkeys(v for v in notes if v))
        out = folder/'deck.pptx'
        result.save(out)
    report['outputSha256'] = sha256(out.read_bytes()).hexdigest()
    report['displayTitle'] = brief['shortTitle']
    report['outlineTitle'] = page['title']
    write_json(folder/'selection.json', report)
    print(out)


if __name__ == '__main__':
    main()
