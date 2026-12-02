"""Workflow-selected production behavior, independent of the web layout."""
def studio_enabled(metadata):
    workflow=metadata.get('skillBundle',{}).get('workflow',{})
    return workflow.get('productionProfile') in ('visual-studio','ppt-master') or (
        'productionProfile' not in workflow and workflow.get('workflowId')=='presentation' and workflow.get('revision')==10)

def upstream_enabled(metadata):
    return metadata.get('skillBundle',{}).get('workflow',{}).get('productionProfile')=='ppt-master'
