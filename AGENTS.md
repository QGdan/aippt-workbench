# Project instructions

## Skills

- Do not invoke Superpowers skills automatically.
- Invoke using-superpowers, brainstorming, systematic-debugging or another Superpowers skill only when the user explicitly requests Superpowers or names that exact skill.
- This preference overrides automatic-trigger language inside those skill files.

## Delivery

- Prioritize the project and a working deliverable. Avoid speculative defensive gates, fixed test quotas, repeated approval stages and redundant tests.
- Verify in proportion to the concrete changes and risks. Broad regression and independent review are not default delivery gates.
- Before delivery, reconcile code, scripts, configuration, documentation, startup instructions and artifacts.
- Archive replaced approaches and artifacts in archive/, or remove them when unnecessary. Keep one clear current workflow.

## Model testing

- Use the models configured in the running web workbench for real business-flow validation.
- Test scripts should use the workbench API and its in-memory connection, without reading credentials or substituting a local model fixture.
- Local fixtures remain useful for targeted fault injection; distinguish those results from real-model verification.
