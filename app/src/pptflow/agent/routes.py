"""Creation routes and rule provenance, independent from the selected agent driver."""
from hashlib import sha256
import json
from functools import lru_cache

PRESENTATION_REVISION = 85
DEFAULT_WORKFLOW = f'presentation@{PRESENTATION_REVISION}'


@lru_cache(maxsize=None)
def presentations(start, *excluded):
    """Versioned feature ranges. Keep explicit historical gaps and exclude custom IDs."""
    return frozenset(f'presentation@{n}' for n in range(start,PRESENTATION_REVISION+1) if n not in excluded)


def default_workflow(config):
    return config.get('defaultWorkflow') or DEFAULT_WORKFLOW


ROUTES = [
    dict(id='auto', title='设计优先（自动）', available=True),
    dict(id='template-fill', title='原生模板内容适配', available=True),
    dict(id='svg-native', title='SVG 原生制作', available=True),
    dict(id='hybrid', title='原生背景 + SVG 前景（蓝金）', available=True),
    dict(id='image-slide', title='整页图像与可编辑化', available=False),
]


def template_rules(pack):
    """Only the frozen pack declares sample/protected roles; never guess from names."""
    value = dict(templateId=pack['id'], revision=pack['revision'], resourceHash=pack.get('resourceHash'),
                 source='pack.json: rules / adaptation.pages', rules=pack.get('rules', []),
                 pages=pack.get('adaptation', {}).get('pages', []))
    value['sha256'] = sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return value


def resolve_route(request, packs=()):
    selected = request.route
    if request.mode != 'create':
        return dict(id='native-edit', title='当前文稿定向修改', ruleSources=[], automaticModelRepairs=False)
    if selected == 'image-slide':
        raise ValueError('整页图像路线尚未接入；本次未发出生图或转换请求')
    native = [p for p in packs if p.get('mode') == 'native-pptx']
    actual = 'template-fill' if native else 'svg-native'
    if selected=='hybrid':
        if len(native)!=1 or native[0]['id']!='blue-gold-sail':
            raise ValueError('混合路线需要已核验的蓝金背景')
        actual='hybrid'
    # A user may opt out of every original page after choosing a native family.
    if selected == 'template-fill' and getattr(request, 'layoutOverrides', None) and not native and all(
            slide is None for slide in request.layoutOverrides.values()):
        selected = 'auto'
    if selected != 'auto' and selected != actual:
        raise ValueError('制作路线与所选模板不匹配；原生模板内容适配需明确选择原版 PPTX 模板')
    if native and request.driver == 'codex' and any(not p.get('adaptation') for p in native):
        raise ValueError('该原版模板尚未声明 Codex 内容适配能力，请选择已适配模板')
    title = next(r['title'] for r in ROUTES if r['id'] == actual)
    return dict(id=actual, title=title, ruleSources=[template_rules(p) for p in packs], automaticModelRepairs=False)


def tool_stage(name, mode, current='production', declared=None):
    if name == 'ppt_record_review':
        return declared if declared in ('planning', 'design', 'production', 'refinement', 'delivery') else current
    if name in ('ppt_publish', 'ppt_check'):
        return 'delivery'
    if mode != 'create':
        return 'refinement'
    return {'ppt_prepare_resource':'design','ppt_compose':'design','ppt_study_page':'design','ppt_template_view': 'design', 'ppt_save_design': 'design',
            'ppt_map_data': 'planning', 'ppt_patch': 'refinement'}.get(name,
            current if name in ('ppt_context', 'ppt_view') else 'production')
