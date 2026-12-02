"""Build an offline browser preview from a frozen, hash-checked build."""
from pathlib import Path
import base64
from lxml import etree as E
from .compiler import find_build
from .contracts import Project, contained
from .runtime import APP, read_json, write_json, sha256, run
from .adapters.pptx_import import source_viewport
from .agent.mutation import project_write


@project_write
def preview_project(project, config, build_id=None):
    dest = find_build(project, build_id)
    manifest = read_json(dest / 'build.json')
    if manifest['status'] not in ('built', 'rendered', 'audited'): raise ValueError('Preview requires a successful build')
    for name, expected in {**manifest['fileHashes'], 'project.json': manifest['inputSha256'], 'deck.pptx': manifest['outputSha256']}.items():
        if sha256(contained(dest, name)) != expected: raise ValueError('Preview build hash mismatch: ' + name)
    spec = Project.model_validate(read_json(dest / 'project.json')).model_dump(mode='json')
    resources = read_json(dest / 'resources.json')
    for item in resources:
        if sha256(contained(dest, item['path'])) != item['sha256']: raise ValueError('Preview resource hash mismatch: ' + item['path'])
    def uri(data, mime): return f'data:{mime};base64,' + base64.b64encode(data).decode('ascii')
    assets, modules = {}, {}
    mapping=read_json(dest/'object-map.json')
    source_fitted={entry['module']['reportSha256'] for slide in mapping['slides'] for entry in slide['elements'].values()
                   if entry['type']=='svg' and entry.get('sourceViewportEmu')}
    for item in resources:
        path = dest / item['path']
        if item['kind'] == 'asset':
            mime = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.svg': 'image/svg+xml'}.get(path.suffix.lower())
            if mime: assets[item['id']] = uri(path.read_bytes(), mime)
        if item['kind'] == 'svg-conversion' and path.name == 'conversion.json':
            report = read_json(path)
            svg = E.fromstring((path.parent / 'normalized.svg').read_bytes(), E.XMLParser(resolve_entities=False, no_network=True))
            # Match the page importer: omit the converter's unmapped white canvas.
            for rect in svg.xpath('//*[@id="pptflow-background"]'): rect.getparent().remove(rect)
            if item['sha256'] in source_fitted:
                measured=read_json(path.parent/'measured.json');canvas=measured['canvas']
                left,top,width,height=source_viewport(path.parent,canvas['width'],canvas['height'])
                svg.set('viewBox',' '.join(format(v,'.12g') for v in (left,top,width,height)))
                svg.set('width',format(width,'.12g'));svg.set('height',format(height,'.12g'))
            modules[item['sha256']] = uri(E.tostring(svg), 'image/svg+xml')
    missing = [e['id'] for s in spec['deck']['slides'] for e in s['elements'] if e['type'] == 'svg' and e['conversionRef']['sha256'].lower() not in modules]
    if missing: raise ValueError('Missing frozen normalized SVG: ' + ', '.join(missing))
    output = dest / 'preview'
    output.mkdir(exist_ok=True)
    payload = dict(spec=spec, assets=assets, modules=modules,
        provenance=dict(buildId=dest.name, specSha256=manifest['inputSha256'], pptxSha256=manifest['outputSha256']))
    write_json(output / 'preview-input.json', payload)
    result = run([config['node'], APP / 'node/preview/build.cjs', output / 'preview-input.json', output / 'index.html'], cwd=APP, timeout=30)
    write_json(output / 'preview.json', dict(schemaVersion=1, status='generated', **payload['provenance'],
        htmlSha256=sha256(output / 'index.html'),
        sourceHashes={p.name: sha256(p) for p in (APP / 'node/preview/build.cjs', APP / 'node/preview/viewer.js', APP / 'node/preview/viewer.css', Path(__file__))},
        limitations=['浏览器预览；原生图表在浏览器按真实数据示意绘制，最终显示以 PowerPoint 导图为准。', 'SVG 使用同版规范化素材；Office 字体度量可能不同。']))
    return dict(status='generated', buildId=dest.name, file=str(output / 'index.html'))
