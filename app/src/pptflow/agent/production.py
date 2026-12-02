"""Workflow-selected production behavior, independent of the web layout."""
def studio_enabled(metadata):
    workflow=metadata.get('skillBundle',{}).get('workflow',{})
    return workflow.get('productionProfile')=='visual-studio' or (
        'productionProfile' not in workflow and workflow.get('workflowId')=='presentation' and workflow.get('revision')==10)
