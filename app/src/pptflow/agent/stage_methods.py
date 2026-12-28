"""Select only relevant methods from a replaceable workflow, then freeze them."""
from .skills import load_bundle
from ..runtime import APP,sha256
from .routes import DEFAULT_WORKFLOW


def method_context(stage,workflow=DEFAULT_WORKFLOW):
    bundle=load_bundle(workflow)
    if bundle.workflow.productionProfile=='ppt-master':
        stage={'intake':'planning','outline':'planning','outline-refine':'planning','draft':'production','visual':'production','refine':'refinement','polish':'refinement','review':'refinement','check':'refinement','deliver':'delivery','office':'delivery'}.get(stage,stage)
    selected=next(s for s in bundle.workflow.stages if s.stageId==stage)
    value=dict(workflowRef=workflow,stageId=stage,goal=selected.goal,
        skills=[dict(ref=s.ref,**s.model_dump(mode='json')) for s in bundle.skills if s.ref in selected.skills])
    if stage=='planning' and bundle.workflow.productionProfile=='ppt-master':
        base=APP/'vendor/ppt-master/references'
        value['upstreamReferences']=[dict(path='references/'+name,sha256=sha256(base/name),text=(base/name).read_text(encoding='utf-8')) for name in ('plan-core.md','strategist.md')]
        value['executionMode']='Automatic content planning; upstream confirmation servers and approval steps do not apply.'
    return value


def production_bundle(workflow):
    bundle=load_bundle(workflow).model_dump(mode='json')
    if workflow in ('presentation@71','presentation@72'):
        bundle['workflow']['productionInstructions']=(APP/'agent-skills/workflows/production-v71.md').read_text(encoding='utf-8-sig')
    bundle['workflow']['stages']=[s for s in bundle['workflow']['stages'] if s['stageId'] not in ('intake','outline','outline-refine','planning')]
    refs={ref for stage in bundle['workflow']['stages'] for ref in stage['skills']}
    bundle['skills']=[s for s in bundle['skills'] if f"{s['skillId']}@{s['revision']}" in refs]
    return bundle
