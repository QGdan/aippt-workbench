"""Instantiate versioned role templates into the existing DeckSpec contract."""
from copy import deepcopy
from pathlib import Path
from typing import Literal
from pydantic import Field, TypeAdapter
from .contracts import Model, Id, Box, Canvas, Element, Project, ThemeSpec, load_project
from .runtime import APP, read_json, write_json, sha256
from .agent.mutation import project_write, commit_project, encoded

ELEMENT = TypeAdapter(Element)


class Capacity(Model):
    maxChars: int | None = Field(default=None, gt=0)
    maxLines: int | None = Field(default=None, gt=0)
    maxRows: int | None = Field(default=None, ge=2)
    maxColumns: int | None = Field(default=None, gt=0)
    maxCellChars: int | None = Field(default=None, gt=0)
    maxCategories: int | None = Field(default=None, gt=0)
    maxSeries: int | None = Field(default=None, gt=0)
    maxLabelChars: int | None = Field(default=None, gt=0)


class Slot(Model):
    boxPt: Box
    types: list[Literal['text', 'shape', 'chart', 'table', 'image', 'svg']] = Field(min_length=1)
    defaults: dict = Field(default_factory=dict)
    capacity: Capacity = Field(default_factory=Capacity)


class RoleLayout(Model):
    description: str = Field(default='',exclude_if=lambda value:not value)
    role: Literal['cover', 'section', 'method', 'results', 'comparison', 'summary']
    background: str = 'paper'
    elements: list[Element] = Field(default_factory=list)
    slots: dict[Id, Slot]


class LayoutCatalog(Model):
    schemaVersion: Literal[1] = 1
    footnotePolicy: Literal['preserve','compact'] = Field(default='preserve',exclude_if=lambda value:value=='preserve')
    catalogId: Id
    revision: int = Field(ge=1)
    themeRef: str
    canvas: Canvas
    overflowPolicy: Literal['rewrite-or-split']
    layouts: dict[Id, RoleLayout]


class ContentPage(Model):
    slideId: Id
    layoutId: Id
    headline: str = Field(min_length=1)
    label: str = Field(default='', max_length=40)
    footer: str = Field(default='', max_length=80)
    notes: str = ''
    claimIds: list[Id] = Field(default_factory=list)
    slots: dict[Id, dict]


class LayoutContent(Model):
    schemaVersion: Literal[1] = 1
    catalogRef: str
    slides: list[ContentPage] = Field(min_length=1)


def check_capacity(value, slot, datasets, at):
    c = slot.capacity
    def require(ok, message):
        if not ok:
            raise ValueError(f'{at}: {message}; 请先改写措辞或拆页，模板不会自动缩字或截断')
    text = value.get('text') or ''
    if c.maxChars is not None: require(len(text) <= c.maxChars, f'超过 {c.maxChars} 字符容量')
    if c.maxLines is not None: require(len(text.split('\n')) <= c.maxLines, f'超过 {c.maxLines} 个显式行')
    if value['type'] == 'table':
        rows = value.get('rows', [])
        if c.maxRows is not None: require(len(rows) <= c.maxRows, f'超过 {c.maxRows} 行表格容量')
        if c.maxColumns is not None: require(all(len(r) <= c.maxColumns for r in rows), f'超过 {c.maxColumns} 列表格容量')
        if c.maxCellChars is not None: require(all(len(str(v)) <= c.maxCellChars for r in rows for v in r), '表格单元格文字超量')
    if value['type'] == 'chart':
        data = datasets.get(value.get('dataRef'))
        require(data is not None, '图表 dataRef 不存在')
        if c.maxCategories is not None: require(len(data['categories']) <= c.maxCategories, '图表类别超量')
        if c.maxSeries is not None: require(len(data['series']) <= c.maxSeries, '图表系列超量')
        if c.maxLabelChars is not None:
            require(all(len(t) <= c.maxLabelChars for t in [*data['categories'], *(s['name'] for s in data['series'])]), '图表标签超量')


def compose(spec, content, theme, catalog):
    """Pure operation: an invalid replacement never alters the existing project."""
    content = LayoutContent.model_validate(content)
    theme = ThemeSpec.model_validate(theme)
    catalog = LayoutCatalog.model_validate(catalog)
    if content.catalogRef != f'{catalog.catalogId}@{catalog.revision}':
        raise ValueError('Content catalogRef does not match the selected catalog')
    if catalog.themeRef != f'{theme.themeId}@{theme.revision}':
        raise ValueError('Layout catalog themeRef does not match the selected theme')
    result = deepcopy(spec)
    result.pop('officeSource',None)
    result['theme'] = theme.model_dump(mode='json')
    result['deck'].update(revision=spec['deck']['revision'] + 1, themeRef=catalog.themeRef, canvas=catalog.canvas.model_dump())
    datasets = {d['datasetId']: d for d in spec['datasets']}
    slides = []
    for number, page in enumerate(content.slides, 1):
        if page.layoutId not in catalog.layouts: raise ValueError(f'{page.slideId}: unknown layoutId {page.layoutId}')
        layout = catalog.layouts[page.layoutId]
        reserved = {'headline': {'type': 'text', 'text': page.headline},
                    'label': {'type': 'text', 'text': page.label},
                    'footer': {'type': 'text', 'text': page.footer},
                    'page': {'type': 'text', 'text': f'{number:02d} / {len(content.slides):02d}'}}
        expected = set(layout.slots) - set(reserved)
        if set(page.slots) != expected:
            raise ValueError(f'{page.slideId}: slots mismatch; missing={sorted(expected-set(page.slots))}, extra={sorted(set(page.slots)-expected)}')
        values = {**reserved, **page.slots}
        elements = [e.model_dump(mode='json') for e in layout.elements]
        for name, slot in layout.slots.items():
            value = values[name]
            if name in ('label','footer') and not value.get('text'):continue
            at = f'{page.slideId}/{name}'
            if value.get('type') not in slot.types: raise ValueError(f'{at}: allowed types: {slot.types}')
            # A content replacement may not override template geometry or typography.
            locked = ({'id', 'boxPt', 'textFrom', *slot.defaults.keys()} & value.keys()) - {'type'}
            if locked: raise ValueError(f'{at}: template-controlled fields: {sorted(locked)}')
            element = ELEMENT.validate_python({**slot.defaults, **value, 'id': name, 'boxPt': slot.boxPt.model_dump()}).model_dump(mode='json')
            check_capacity(element, slot, datasets, at)
            elements.append(element)
        slides.append(dict(slideId=page.slideId, role=layout.role, layoutId=page.layoutId, headline=page.headline,
                           background=layout.background, notes=page.notes, claimIds=page.claimIds, elements=elements))
    result['deck']['slides'] = slides
    return Project.model_validate(result).model_dump(mode='json')


@project_write
def compose_project(project, content_path, theme_path=None, catalog_path=None):
    project = Path(project).resolve()
    spec = load_project(project).model_dump(mode='json')
    theme_path = Path(theme_path) if theme_path else APP / 'themes/research-editorial.json'
    catalog_path = Path(catalog_path) if catalog_path else APP / 'layouts/research-editorial.json'
    content, theme, catalog = map(read_json, (content_path, theme_path, catalog_path))
    result = compose(spec, content, theme, catalog)
    return publish_composition(project,spec,result,content,theme,catalog)


@project_write
def publish_composition(project,spec,result,content,theme,catalog,extras=None,project_files=None,public_result=None):
    """Commit the same versioned composition artifacts for compose and evidence planning."""
    project=Path(project).resolve()
    # Validate project resources before publishing the replacement specification.
    from .contracts import contained
    for item in [*result['sources'], *result['assetManifest']['assets']]:
        source = contained(project, item['path'])
        if item.get('sha256') and sha256(source) != item['sha256'].lower(): raise ValueError('Resource hash mismatch: ' + item['path'])
    revision = project / 'revisions' / f"{result['deck']['revision']:04d}"
    if revision.exists(): raise ValueError('Revision already exists: ' + str(revision))
    if load_project(project).model_dump(mode='json') != spec:
        raise ValueError('Project changed during composition; retry')
    documents = dict([('layout-content.json', content), ('theme.json', theme), ('layouts.json', catalog), ('base-project.json', spec), ('project.json', result)])
    documents.update(extras or {})
    from hashlib import sha256 as hash_bytes
    documents['composition.json'] = dict(schemaVersion=1, revision=result['deck']['revision'],
        files={name:hash_bytes(encoded(value)).hexdigest() for name,value in documents.items()},
        composerSha256=sha256(Path(__file__)), overflowPolicy='rewrite-or-split')
    public = dict(status='composed', revision=result['deck']['revision'], slides=len(result['deck']['slides']), receipt=str(revision / 'composition.json'))
    if public_result is not None:
        public=public_result
    files = {str((revision/name).relative_to(project)):value for name,value in documents.items()}
    files.update(project_files or {})
    commit_project(project, sha256(project/'project.json'), result, files, public)
    return public
