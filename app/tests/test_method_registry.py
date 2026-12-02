import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from pptflow.agent.skills import WORKFLOWS,SKILLS,register_skill_pack,load_bundle,SkillRuntime,VisualSkillInvocation


class MethodRegistry(unittest.TestCase):
    def test_external_method_is_loaded_without_changing_host_tools(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'SKILL.md').write_text('Use native tools to create and edit the deck.',encoding='utf-8')
            workflow=dict(schemaVersion=1,workflowId='external',revision=1,title='External method',guidance='Choose only useful tools.',stages=[dict(stageId='make',goal='Make the deck',skills=['external-method@1'])])
            registry=dict(defaultWorkflow='external@1',workflows={'external@1':workflow},skills={'external-method@1':dict(directory='.',instructions=['SKILL.md'],metadata=dict(skillId='external-method',revision=1,title='External method',description='Replaceable method package',tools=['read_slide','create_deck','revise_slide','build_preview','render_office']))})
            path=root/'registry.json';path.write_text(json.dumps(registry),encoding='utf-8')
            with patch.dict(WORKFLOWS),patch.dict(SKILLS):
                self.assertEqual(register_skill_pack(path),'external@1')
                bundle=load_bundle('external@1');self.assertIn('native tools',bundle.skills[0].instructions)
                action=VisualSkillInvocation.model_validate(dict(tool='invoke_skill',stageId='make',skillRef='external-method@1',action=dict(tool='build_preview')))
                self.assertEqual(SkillRuntime(bundle).resolve(action,'create').tool,'build_preview')
