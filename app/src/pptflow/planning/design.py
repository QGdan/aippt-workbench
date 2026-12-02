"""A saved, model-authored visual direction before individual page authoring."""
from pydantic import Field
from typing import Literal
from ..contracts import Model
from ..design_library import STYLES,resources,summary
from ..providers.text import generate
from ..runtime import read_json,write_json


class PageDirection(Model):
    slideId:str
    layoutId:str
    pageJob:str=Field(min_length=1,max_length=400)
    relationship:str=Field(min_length=1,max_length=400)
    visualFocus:str=Field(min_length=1,max_length=400)


class DesignDirection(Model):
    style:Literal['cobalt','clay','forest']
    typography:Literal['modern','editorial','technical']='modern'
    rationale:str=Field(min_length=1,max_length=1000)
    pages:list[PageDirection]=Field(min_length=1)


def design_outline(ctx,directory,methods):
    folder=directory/'design';folder.mkdir(parents=True,exist_ok=True)
    outline=ctx.metadata['outlineSnapshot']['outline']
    ctx.bench.store.update(ctx.root,ctx.job['id'],'stage.design',stage='设计配色、字体层级与逐页构图',progress=dict(stageId='design',status='running',skills=[dict(ref=s['ref'],title=s['title']) for s in methods if s['skillId'] in ('ppt-visual-system','ppt-page-layout')]))
    def decide():
        _,catalog=resources()
        context=dict(goal=ctx.request.goal,brief=ctx.brief,outline=outline,styles=summary(),requestedStyle=ctx.request.designStyle,
            layouts={k:v['description'] for k,v in catalog['layouts'].items()},hasDatasets=bool(ctx.spec['datasets']),hasImages=bool(ctx.spec['assetManifest']['assets']),
            methods=[s for s in methods if s['skillId'] in ('ppt-visual-system','ppt-page-layout')])
        raw=generate(ctx.metadata['model'],'Return a DesignDirection JSON matching outputSchema. You are the presentation art director. Choose a coherent style and typography from context.styles, then map EACH exact outline slideId to an appropriate registered layout. Determine each page job, source-supported relationship and visual focus BEFORE choosing its layout. Preserve roster and meaning. Vary composition, emphasis, light/dark rhythm where the page jobs change; do not impose a diversity quota or decorate arbitrarily. A process needs real order, a comparison common dimensions, a number-focus actual sourced numbers. evidence-chart requires datasets; photo-story requires an appropriate supplied image. Do not select these merely to fill a visual quota. Cover and closing have distinct roles. Do not return a deck of split-editorial pages. Use the provided stage methods.',context,DesignDirection.model_json_schema(),folder/'model',api_key=ctx.key_for(folder/'model'),resume=True)
        value=DesignDirection.model_validate(raw)
        if ctx.request.designStyle!='auto':value.style=ctx.request.designStyle
        if [p.slideId for p in value.pages]!=[p['slideId'] for p in outline['pages']]:raise ValueError('视觉设计的页面顺序或ID与大纲不一致')
        if any(p.layoutId not in catalog['layouts'] for p in value.pages):raise ValueError('视觉设计引用了未登记的版式')
        theme,chosen=resources(value.style,value.typography)
        write_json(folder/'direction.json',value.model_dump(mode='json'));write_json(folder/'theme.json',theme);write_json(folder/'layouts.json',chosen)
        return dict(status='design_ready',direction=str(folder/'direction.json'),theme=str(folder/'theme.json'),catalog=str(folder/'layouts.json'))
    return ctx.step('art-direction','设计配色、字体层级与逐页构图',decide,lambda r:[folder/'direction.json',folder/'theme.json',folder/'layouts.json'])
