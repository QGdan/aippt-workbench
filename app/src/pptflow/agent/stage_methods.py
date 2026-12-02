"""Select only relevant methods from a replaceable workflow, then freeze them."""
from .skills import load_bundle


def method_context(stage,workflow='presentation@10'):
    bundle=load_bundle(workflow)
    selected=next(s for s in bundle.workflow.stages if s.stageId==stage)
    return dict(workflowRef=workflow,stageId=stage,goal=selected.goal,
        skills=[dict(ref=s.ref,**s.model_dump(mode='json')) for s in bundle.skills if s.ref in selected.skills])


def production_bundle(workflow):
    bundle=load_bundle(workflow).model_dump(mode='json')
    bundle['workflow']['stages']=[s for s in bundle['workflow']['stages'] if s['stageId'] not in ('intake','outline','outline-refine')]
    refs={ref for stage in bundle['workflow']['stages'] for ref in stage['skills']}
    bundle['skills']=[s for s in bundle['skills'] if f"{s['skillId']}@{s['revision']}" in refs]
    return bundle
