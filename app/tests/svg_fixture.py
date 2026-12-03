"""Generate small SVG conversion fixtures in a temporary project, without old work/ artifacts."""
from pathlib import Path
import base64
import io
from PIL import Image
from pptflow.runtime import APP, init_project, read_json, write_json, runtime
from pptflow.adapters.svg import convert_svg


def svg_project(folder):
    root = Path(folder) / 'project'
    init_project(root, True)
    spec = read_json(root / 'project.json')
    image = io.BytesIO()
    Image.new('RGB', (16, 16), '#087e8b').save(image, format='PNG')
    encoded = base64.b64encode(image.getvalue()).decode()
    samples = {
        'svg-controlled': (APP / 'examples/svg/mixed-rotation.svg').read_text(encoding='utf-8'),
        'svg-picture': f'<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720"><image id="sample-picture" x="80" y="80" width="160" height="160" href="data:image/png;base64,{encoded}"/></svg>',
    }
    for ident, svg in samples.items():
        (root / f'{ident}.svg').write_text(svg, encoding='utf-8')
        spec['assetManifest']['assets'].append(dict(assetId=ident, kind='svg', path=f'{ident}.svg', provenance='项目生成的合成测试素材'))
    write_json(root / 'project.json', spec)
    for ident in samples:
        result = convert_svg(root, ident, runtime())
        if result['status'] != 'converted':
            raise AssertionError(result)
    return root, spec
