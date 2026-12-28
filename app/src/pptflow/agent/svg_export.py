"""Launch the pinned SVG exporter with local YaHei glyph advances when available."""
import json
import os
from pathlib import Path
import runpy
import sys

from PIL import ImageFont

SCRIPTS = Path(__file__).resolve().parents[3] / 'vendor' / 'ppt-master' / 'scripts'
sys.path.insert(0, str(SCRIPTS))
from svg_to_pptx.drawingml import utils


def local_yahei_advances(font_dir):
    styles = {}
    for style, filename in (('regular', 'msyh.ttc'), ('bold', 'msyhbd.ttc')):
        path = Path(font_dir) / filename
        if not path.is_file():
            continue
        font = ImageFont.truetype(str(path), 256)
        chars = ''.join(chr(n) for n in range(32, 256)) + '≥≤≈≠±−×÷'
        # PowerPoint 16 BoundWidth for YaHei Bold ≥90% exceeded Pillow advance by about 1.5%; reserve 2% for this face.
        margin = 1.02 if style == 'bold' else 1.0
        styles[style] = {'face': 'Microsoft YaHei ' + style, 'advances': {char: font.getlength(char) / 256 * margin for char in chars}}
    return styles


def install_text_frames(precise=False):
    """Adapt the pinned converter in this subprocess, before it calculates group bounds."""
    import re
    from svg_to_pptx.drawingml import converter, elements
    original = elements.convert_text

    def anchored(elem, ctx):
        result = original(elem, ctx)
        if not result or not result.bounds_emu or elem.get('data-pptx-frame') is not None:
            return result
        xml = result.xml
        if ('<a:xfrm>' not in xml or 'wrap="none"' not in xml or xml.count('<a:p>') != 1
                or 'AlternateContent' in xml or '<a:br' in xml):
            return result
        sizes = set(re.findall(r'<a:rPr[^>]*? sz="(\d+)"', xml))
        if len(sizes) != 1:
            return result
        size = int(sizes.pop()) / 75  # hundredths of points to logical pixels
        # The native font is rounded to 0.01 pt; the original frame uses SVG px.
        # Recover that precision only for explicit, unscaled sizes on a single line.
        raw = elem.get('font-size','').removesuffix('px')
        if precise and re.fullmatch(r'[0-9]+[.][0-9]+',raw) and abs(float(raw)-size)<=.5/75+1e-9:
            size = float(raw)
        pad = round(elements._textbox_padding(size) * 9525)
        left, top, right, bottom = result.bounds_emu
        width = right - left
        # Keep slack on the trailing side only. For centered labels retain
        # the center and allow for PowerPoint's wider bold CJK advances.
        if 'algn="ctr"' in xml:
            extra = round(size * .18 * 9525)
            x, w = left - extra, width + 2 * extra
        elif 'algn="r"' in xml:
            x, w = left - pad, width
        else:
            x, w = left + pad, width
        off, ext = f'<a:off x="{left}"', f'<a:ext cx="{width}"'
        if off not in xml or ext not in xml:
            return result
        result.xml = xml.replace(off, f'<a:off x="{x}"', 1).replace(ext, f'<a:ext cx="{w}"', 1)
        # Upstream reserves 1.5 em plus padding even for a single
        # top-anchored line. Keep the baseline and a 0.30 em descent.
        # Preserve imported, shifted, multiline and nonstandard frames.
        height = bottom - top
        if ('anchor="t"' in xml and 'baseline=' not in xml
                and abs(height - round(size * 1.5 * 9525) - pad) <= 1):
            h = min(height, round((max(size * .95, 12) + size * .30) * 9525))
            extent = f'<a:ext cx="{w}" cy="{height}"'
            if extent in result.xml:
                result.xml = result.xml.replace(extent, f'<a:ext cx="{w}" cy="{h}"', 1)
                bottom = top + h
        result.bounds_emu = (x, top, x + w, bottom)
        return result

    def line(elem, ctx):
        result = elements.convert_line(elem, ctx)
        # SVG defaults to butt caps. Serialize this explicitly so that
        # native path inspection can distinguish them from projecting caps.
        if result and elem.get('stroke-linecap', 'butt') == 'butt' and 'stroke-linecap' not in elem.get('style', ''):
            result.xml = re.sub(r'<a:ln (?![^>]*\bcap=)', '<a:ln cap="flat" ', result.xml, count=1)
        return result

    converter._CONVERTERS['line'] = line
    converter._CONVERTERS['text'] = anchored
    converter.convert_text = anchored


def main():
    with Path(utils.__file__).with_name('font_advances.json').open(encoding='utf-8') as handle:
        utils._FONT_ADVANCES_CACHE = json.load(handle)['families']
    fonts = local_yahei_advances(Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts')
    if fonts:
        utils._FONT_ADVANCES_CACHE['microsoft yahei'] = fonts
    if '--anchor-text-frames' in sys.argv:
        sys.argv.remove('--anchor-text-frames')
        precise = '--precise-text-frames' in sys.argv
        if precise:
            sys.argv.remove('--precise-text-frames')
        install_text_frames(precise)
    sys.argv[0] = str(SCRIPTS / 'svg_to_pptx.py')
    runpy.run_path(sys.argv[0], run_name='__main__')


if __name__ == '__main__':
    main()
