"""Workflow-selected production behavior, independent of the web layout."""

DESIGN_POLICY='''User design requirement: NEVER add large opaque solid-color panels over template imagery or original design, or use generic filled title bands/cards/footer plates to conceal or replace the template. Preserve original composition, gradients, image crops, typography and native graphics when a template is selected. Adapt and shorten content to its intended text fields. Keep purposeful original template graphics; this rule prohibits added masking blocks, not original meaningful diagrams. Refinement must not redesign the template into flat colored boxes.'''
def studio_enabled(metadata):
    workflow=metadata.get('skillBundle',{}).get('workflow',{})
    return workflow.get('productionProfile') in ('visual-studio','ppt-master') or (
        'productionProfile' not in workflow and workflow.get('workflowId')=='presentation' and workflow.get('revision')==10)

def upstream_enabled(metadata):
    return metadata.get('skillBundle',{}).get('workflow',{}).get('productionProfile')=='ppt-master'
