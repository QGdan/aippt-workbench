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


def main():
    with Path(utils.__file__).with_name('font_advances.json').open(encoding='utf-8') as handle:
        utils._FONT_ADVANCES_CACHE = json.load(handle)['families']
    fonts = local_yahei_advances(Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts')
    if fonts:
        utils._FONT_ADVANCES_CACHE['microsoft yahei'] = fonts
    sys.argv[0] = str(SCRIPTS / 'svg_to_pptx.py')
    runpy.run_path(sys.argv[0], run_name='__main__')


if __name__ == '__main__':
    main()
