"""Workflow-selected production behavior, independent of the web layout."""

DESIGN_POLICY='''Design reconstruction is permitted and encouraged when it improves communication. SVG is an editable authoring medium, not a visual style: avoid repeating flat colored rectangles, generic cards, thick title bands and footer plates as a substitute for composition. Use a clear typographic hierarchy, open space, content-led diagrams/charts, purposeful imagery/crops and varied page rhythm. Each major graphic needs a communication purpose. Do not conceal a template image with an unrelated opaque panel. When using the original-PPTX fill mode preserve its objects; in the SVG design/reconstruction mode deliberately redesign the composition rather than merely recoloring boxes. Judge actual rendered slides and cross-page rhythm, not successful compilation. Preserve facts and distinguish source fidelity from aesthetic quality. Citation rule: host-provided sources/sourceContext/materials maps sourceId to verified sourceName. A correct sourceName must not be rejected because an outline lists only an internal sourceId. Keep verified sourceName, locators and audit explanations in speaker notes and review records. Final slides must not carry production labels, source footers, page-role eyebrows or internal IDs unless the user explicitly requests visible citations. Keep substantive units, sample sizes, proposal status and other material qualifications in the main content. A paragraph locator is not a page number.'''
def studio_enabled(metadata):
    workflow=metadata.get('skillBundle',{}).get('workflow',{})
    return workflow.get('productionProfile') in ('visual-studio','ppt-master') or (
        'productionProfile' not in workflow and workflow.get('workflowId')=='presentation' and workflow.get('revision')==10)

def upstream_enabled(metadata):
    return metadata.get('skillBundle',{}).get('workflow',{}).get('productionProfile')=='ppt-master'
