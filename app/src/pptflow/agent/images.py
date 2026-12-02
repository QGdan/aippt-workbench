"""Generate one illustration and publish its asset and scoped page patch together."""
from copy import deepcopy
from pathlib import Path

from ..revision import prepare_revision,revise_project
from ..providers.images import generate_image,ImageProviderFailure
from ..runtime import write_json


def image_patch(spec,action,asset_id):
    page=next((p for p in spec['deck']['slides'] if p['slideId']==action.slideId),None)
    if page is None:raise ValueError('请使用当前文稿的实际 slideId')
    element=next((e for e in page['elements'] if e['id']==action.elementId),None)
    if element:
        if element['type']!='image':raise ValueError('生图只能替换已有独立图片，不能覆盖文字、图表或 SVG 对象')
        if action.boxPt is not None:raise ValueError('替换图片时保留原位置，请省略 boxPt')
        operation=dict(op='replaceAsset',value=asset_id)
    else:
        if action.boxPt is None:raise ValueError('新增图片需要给出画布内的 boxPt')
        operation=dict(op='addElement',value=dict(type='image',assetRef=asset_id,fit='contain',boxPt=action.boxPt.model_dump(mode='json')))
    return dict(baseRevision=spec['deck']['revision'],operations=[dict(slideId=action.slideId,elementId=action.elementId,**operation)])


def generate_page_image(ctx,action):
    if not action.prompt.strip():raise ValueError('请提供有效的插图描述')
    config=ctx.metadata.get('imageModel')
    if not config or not config.get('enabled') or not config.get('model'):
        raise ValueError('本任务未启用生图模型；请在设置中配置后，从当前文稿提交新任务或下一轮')
    asset_id='generated-'+ctx.job['id']+'-'+ctx.name
    patch=image_patch(ctx.spec,action,asset_id)
    staged=deepcopy(ctx.spec)
    staged['assetManifest']['assets'].append(dict(assetId=asset_id,kind='image',path='pending-image.png',provenance='AI generated'))
    # Validate object scope and geometry before a potentially billable image request.
    prepare_revision(staged,patch,ctx.metadata['layouts'])
    folder=ctx.folder/'image'
    def key_for():
        session=ctx.bench.image_model
        if session is None:raise ImageProviderFailure('credentials','请配置原生图模型的密钥','在设置 → 生图模型填写后继续。')
        try:return session.credentials(config)
        except ValueError as exc:raise ImageProviderFailure('credentials',str(exc),'在设置 → 生图模型恢复原配置并填写密钥后继续。') from exc
    def candidate():
        output=generate_image(config,action.prompt,folder,key_for)
        asset=dict(assetId=asset_id,kind='image',path=Path(output['file']).relative_to(ctx.root).as_posix(),
            provenance='AI generated; model='+config['model']+'; request='+(folder/'request.json').relative_to(ctx.root).as_posix(),sha256=output['sha256'])
        return dict(asset=asset,width=output['width'],height=output['height'])
    saved=ctx.step('image-candidate','生成本次插图',candidate,
        lambda r:[ctx.root/r['asset']['path'],folder/'output.json'])
    patch_file=ctx.folder/'image-patch.json';write_json(patch_file,patch)
    published=ctx.step('image-publish','将插图保存到指定页面',
        lambda:revise_project(ctx.root,patch_file,ctx.catalog,new_assets=[saved['asset']]),mutates=True)
    return {**published,'image':dict(assetId=asset_id,slideId=action.slideId,elementId=action.elementId,
        step=ctx.name,width=saved['width'],height=saved['height'])}
