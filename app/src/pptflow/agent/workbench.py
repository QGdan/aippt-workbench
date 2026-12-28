"""Durable execution of the workbench's existing actions."""
from contextlib import nullcontext
from hashlib import sha256 as hash_bytes
import json
import shutil
from copy import deepcopy
from pathlib import Path
from threading import Lock, Thread
import subprocess

from ..contracts import load_project
from ..compiler import build_project, render_project, find_build
from ..ingest import ingest_project
from ..planning import plan_project
from ..preview import preview_project
from ..revision import revise_project
from ..providers.text import ProviderFailure, saved_retryable_failure
from ..runtime import read_json, write_json, sha256
from ..workbench_ai import generate_plan_candidate, suggest_patch
from .mutation import ProjectConflict, EnvironmentBusy, FileLease, project_lock, operation, committed_result
from .store import TaskStore, TaskStopped
from .codex_context import SVG_TEMPLATE_CONTEXT_VERSION,freeze_first_draft_style

STAGES = {"upload":"解析资料", "plan":"生成大纲", "patch":"保存修改", "build":"编译 PPTX",
          "render":"PowerPoint 导图", "ai-plan":"AI 正在规划整稿", "ai-revise":"AI 正在分析框选区域",
          "ai-apply":"正在应用修改建议", "agent":"理解目标并选择行动"}
STAGES.update({'outline-create':'生成内容大纲','outline-chat':'与AI修改大纲','outline-save':'保存大纲','editor-undo':'撤销编辑','editor-redo':'重做编辑','slide-edit':'修改页面'})
STAGES['office-import']='导入PowerPoint/WPS修改稿'
STAGES['template-analyze']='标注外部模板预览'


FROZEN_DRIVER_MESSAGE = '原生Agent驱动已冻结，请新建本地 Codex 任务'


def require_active_driver(data):
    if json.loads(data).get('driver', 'studio') != 'codex':
        raise ValueError(FROZEN_DRIVER_MESSAGE)


class PersistentTasks:
    def init_tasks(self, directory=None):
        self.store = TaskStore(directory)
        self.lock = Lock()
        self.store.recover(self.root)

    @property
    def job(self):
        return self.store.latest(self.root)

    @property
    def proposal(self):
        return self.store.proposal(self.root)

    @proposal.setter
    def proposal(self, value):
        self.store.proposal(self.root, value)

    def submit(self, action, token, data, filename, source_id, origin, request_id=None, *, desktop_baseline_build_id=None):
        if action not in STAGES:
            raise ValueError("不支持的任务")
        if action == 'agent':
            from .goal import GoalRequest
            raw_request = json.loads(data)
            if raw_request.get('driver', 'codex') == 'studio':
                raise ValueError(FROZEN_DRIVER_MESSAGE)
            request = GoalRequest.model_validate(raw_request)
            if not request.workflowRef:
                from .routes import default_workflow
                workflow=default_workflow(self.config)
                request=request.model_copy(update={'workflowRef':workflow});raw_request['workflowRef']=workflow
            raw_request['driver'] = 'codex'
            data = json.dumps(raw_request, ensure_ascii=False).encode()
            if not request.goal.strip():
                raise ValueError('请描述要完成的目标')
            if not self.model:
                raise ValueError('请先在设置中配置主模型')
        if request_id is not None and (not isinstance(request_id,str) or not 1<=len(request_id)<=100):
            raise ValueError("请求 ID 需为 1–100 字")
        from uuid import uuid4
        request_id = request_id or uuid4().hex
        fingerprint_data=[action,token,filename,source_id,origin,hash_bytes(data).hexdigest()]
        if desktop_baseline_build_id is not None:
            if action!='office-import':raise ValueError('桌面基线仅适用于 Office 导入')
            fingerprint_data.append(desktop_baseline_build_id)
        fingerprint=hash_bytes(json.dumps(fingerprint_data,ensure_ascii=False).encode()).hexdigest()
        with self.lock, project_lock(self.root):
            previous=self.store.find_request(self.root,request_id)
            if previous:
                if previous[1]!=fingerprint:
                    raise ProjectConflict("同一请求 ID 的内容已改变")
                return previous[0]
            if sha256(self.spec_path)!=token:
                raise ProjectConflict("项目已更新。刷新后再提交操作")
            catalog,_=self.catalog(load_project(self.root))
            metadata=self.task_metadata(filename,source_id,origin,catalog)
            if desktop_baseline_build_id is not None:metadata['desktopBaselineBuildId']=desktop_baseline_build_id
            if action=='template-analyze':
                metadata['singlePreviewAttempt']=True
                ids=json.loads(data).get('ids')
                if not isinstance(ids,list) or not ids or len(ids)>100 or any(not isinstance(id,str) or len(id)!=32 for id in ids):raise ValueError('请选择1至100条预览索引')
                from ..template_index import TemplateIndex,directory
                index=TemplateIndex(directory(metadata['config']))
                metadata['templateEntries']=[index.get(id) for id in dict.fromkeys(ids)]
                if any(not entry.get('previewFile') and not entry.get('previewUrl') for entry in metadata['templateEntries']):raise ValueError('所选模板缺少预览图，请先同步对应图片')
            if action == 'agent':
                if request.reviewSlides:
                    ids={p.slideId for p in load_project(self.root).deck.slides}
                    if not set(request.reviewSlides)<=ids:raise ValueError('精修页面不存在，请刷新后重试')
                metadata.update(conversationVersion=1,toolsetVersion=6,decisionContextVersion=3,taskGoal=request.goal)
                if request.mode=='improve':
                    from ..planning.draft import read_outline
                    draft=read_outline(self.root)
                    if draft:
                        titles={p.slideId:p.headline for p in load_project(self.root).deck.slides}
                        metadata['reviewOutline']={p['slideId']:p for p in draft['outline']['pages'] if titles.get(p['slideId'])==p['title']}
                if request.automatic:metadata['decisionContextVersion']=4
                if request.outlineRevision is not None:
                    from ..planning.draft import read_outline
                    draft=read_outline(self.root)
                    if not draft or draft['revision']!=request.outlineRevision:raise ProjectConflict('大纲已更新，请刷新后按当前版本生成')
                    metadata['outlineSnapshot']=draft
            if action.startswith('outline-'):
                from ..planning.draft_models import OutlineGenerateRequest,OutlineChatRequest,OutlineSaveRequest
                from ..planning.draft import prepare_metadata
                cls={'outline-create':OutlineGenerateRequest,'outline-chat':OutlineChatRequest,'outline-save':OutlineSaveRequest}[action]
                outline_request=cls.model_validate_json(data)
                if action!='outline-save' and not self.model:raise ValueError('请先设置主模型')
                metadata.update(prepare_metadata(self,action,outline_request))
            if action=='ai-revise':
                from .stage_methods import method_context
                metadata['stageMethods']=method_context('refine')
            if action=='upload':
                from .stage_methods import method_context
                metadata['stageMethods']=method_context('intake')
            if action=='office-import':
                from .stage_methods import method_context
                metadata['stageMethods']=method_context('office')
            if action=='ai-revise':
                direct=json.loads(data).get('applyDirectly',False)
                if not isinstance(direct,bool):raise ValueError('applyDirectly 必须为布尔值')
                metadata['directRevision']=direct
            if action == 'agent' and request.workflowRef:
                from .skills import load_bundle
                metadata.update(decisionDriver='json-skills-v1', skillBundle=load_bundle(request.workflowRef).model_dump(mode='json'))
                if request.workflowRef in ('presentation@7','presentation@8','presentation@9','presentation@10','presentation@11','presentation@12','presentation@13','presentation@14','presentation@15','presentation@16','presentation@17','presentation@18','presentation@20','presentation@21','presentation@22','presentation@23','presentation@24','presentation@25','presentation@26','presentation@27','presentation@28','presentation@29','presentation@30','presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'):
                    from .stage_methods import production_bundle
                    metadata['skillBundle']=production_bundle(request.workflowRef)
                if metadata['skillBundle']['workflow'].get('templateThemes') and request.mode=='create':
                    from ..template_library import snapshot
                    outline=metadata.get('outlineSnapshot',{}).get('outline',{})
                    if request.workflowRef in ('presentation@25','presentation@26','presentation@27','presentation@28','presentation@29','presentation@30','presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'):
                        from ..template_match import freeze_layouts
                        choose = request.workflowRef=='presentation@68' and request.templateId=='auto'
                        if request.workflowRef in ('presentation@69','presentation@70','presentation@71','presentation@72') and request.driver=='codex':
                            choose = not request.layoutOverrides and (request.templateId=='auto' or request.templateId.startswith('quark-'))
                        plan = {} if choose and not request.layoutFamily and request.route in ('auto','template-fill') else None
                        metadata['templatePackages'], metadata['layoutSelections'] = freeze_layouts(self.root, outline, request, resource_plan=plan, config=metadata["config"])
                        if plan:
                            metadata['resourcePlan']=plan
                    else:
                        metadata['templatePackages']=snapshot(request.templateId,request.goal+' '+json.dumps(outline.get('brief',{}),ensure_ascii=False)+' '+outline.get('title',''))
                    if request.workflowRef in ('presentation@21','presentation@22','presentation@23','presentation@24','presentation@25','presentation@26','presentation@27','presentation@28','presentation@29','presentation@30','presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'):
                        from .library_tools import freeze_previews
                        freeze_previews(metadata['templatePackages'])
                    if request.workflowRef in ('presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'):
                        from .components import freeze
                        freeze(metadata,outline,adaptive=request.workflowRef in ('presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'),live_preview=request.workflowRef in ('presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'),whole=request.workflowRef in ('presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'),refine=request.workflowRef in ('presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'),priority=request.workflowRef in ('presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'),density=request.workflowRef in ('presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'),budget=request.workflowRef in ('presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'),regroup=request.workflowRef in ('presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'))
                        if request.workflowRef in ('presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72') and metadata.get('componentLibrary'):
                            from .evidence_panel import freeze_panels
                            freeze_panels(metadata,outline,load_project(self.root).model_dump(mode='json')['documents'])
                    if request.driver!='codex' and any(p.get('adaptation') for p in metadata['templatePackages']):raise ValueError('此原版内容适配包使用Codex驱动，请在设置切换后制作')
            if action=='agent' and (request.workflowRef in ('presentation@16','presentation@17','presentation@18','presentation@20','presentation@21','presentation@22','presentation@23','presentation@24','presentation@25','presentation@26','presentation@27','presentation@28','presentation@29','presentation@30','presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72') or request.route!='auto'):
                from .routes import resolve_route
                if metadata.get('resourcePlan'):
                    metadata['executionRoute']=dict(id='template-fill',title='待选同套原页' if metadata['resourcePlan'].get('fixedReference') else '待选夸克原版',selectionPending=True,ruleSources=[])
                else:
                    metadata['executionRoute']=resolve_route(request,metadata.get('templatePackages',[]))
                if metadata.get('layoutSelections'):
                    metadata['executionRoute']['pageLayouts'] = {
                        sid:dict(sourceSlide=item['sourceSlide'],locked=item['locked'])
                        for sid,item in metadata['layoutSelections'].items()}
                metadata['automaticModelRepairs']=request.workflowRef in ('presentation@17','presentation@18','presentation@20','presentation@21','presentation@22','presentation@23','presentation@24','presentation@25','presentation@26','presentation@27','presentation@28','presentation@29','presentation@30','presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72') and not (request.mode=='create' and request.firstDraftOnly)
                metadata['executionRoute']['automaticModelRepairs']=metadata['automaticModelRepairs']
            if action=='ai-apply':
                proposal=self.proposal
                if not proposal or proposal['token']!=token or json.loads(data).get('id')!=proposal['id']:
                    raise ProjectConflict('修改建议基于旧版本，请重新框选')
                metadata['proposal']=proposal
            if action=='agent' and request.driver=='codex':metadata.update(decisionDriver='codex-cli-v1',contextContractVersion=3,svgTemplateContextVersion=SVG_TEMPLATE_CONTEXT_VERSION)
            if action=='agent' and request.driver=='codex' and request.mode=='create':
                outline=metadata.get('outlineSnapshot',{}).get('outline',{})
                if request.workflowRef in ('presentation@23','presentation@24','presentation@25','presentation@26','presentation@27','presentation@28','presentation@29','presentation@30','presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72') and not metadata.get('templatePackages') and not metadata.get('resourcePlan'):
                    metadata['contextContractVersion'] = 4
                if (metadata.get('resourcePlan') or {}).get('pending'):
                    metadata['firstDraftStyle']={}
                else:
                    metadata['firstDraftStyle']=freeze_first_draft_style(metadata.get('templatePackages',[]),request.compositionStyle,
                        audience_notes=request.workflowRef in ('presentation@24','presentation@25','presentation@26','presentation@27','presentation@28','presentation@29','presentation@30','presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'),
                        content=dict(goal=request.goal,brief=request.brief.model_dump(mode='json') if request.brief else outline.get('brief',{}),title=outline.get('title','')))
                if request.workflowRef in ('presentation@26','presentation@27','presentation@28','presentation@29','presentation@30','presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'):
                    metadata['firstDraftStyle']['originalPolicy']='原件底图、母版及未授权对象不动。按实际获准的 reflowZones 重组可编辑前景；strict-region 保持局部。独立自由整页只走显式自由路径或无原套系时的既定路线。'
            if action=='agent' and request.workflowRef=='presentation@48' and request.mode=='create' and request.driver=='codex':
                from .design_knowledge import snapshot as design_snapshot
                metadata['designKnowledge']=design_snapshot()
            if action=='agent' and request.workflowRef in ('presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72') and request.mode=='create' and request.driver=='codex':
                from .reader_tasks import freeze as freeze_design
                brief=metadata.get('outlineSnapshot',{}).get('outline',{}).get('brief',{})
                metadata['designKnowledge']=freeze_design(brief, request.goal, separate_duties=request.workflowRef in ('presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), gallery=request.workflowRef=='presentation@50', editorial=request.workflowRef in ('presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), plain_data=request.workflowRef in ('presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), focus_review=request.workflowRef in ('presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), modular=request.workflowRef in ('presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), joint=request.workflowRef in ('presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), direction=request.workflowRef in ('presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), contour=request.workflowRef in ('presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), freeform=request.workflowRef in ('presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), fusion=request.workflowRef in ('presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), rhythm=request.workflowRef in ('presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), bands=request.workflowRef in ('presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), guided=request.workflowRef in ('presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), art=request.workflowRef in ('presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), studio=request.workflowRef in ('presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), references=request.workflowRef in ('presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'))
                if request.workflowRef in ('presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72') and len(metadata.get('outlineSnapshot',{}).get('outline',{}).get('pages',[]))==1:
                    from .layout_system import enrich
                    enrich(metadata,editorial=request.workflowRef in ('presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), plain_data=request.workflowRef in ('presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), focus_review=request.workflowRef in ('presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), modular=request.workflowRef in ('presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), joint=request.workflowRef in ('presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), direction=request.workflowRef in ('presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), contour=request.workflowRef in ('presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), freeform=request.workflowRef in ('presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), fusion=request.workflowRef in ('presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), rhythm=request.workflowRef in ('presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), bands=request.workflowRef in ('presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), guided=request.workflowRef in ('presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'), art=request.workflowRef in ('presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'))
            if action=='agent' and request.workflowRef in ('presentation@71','presentation@72'):
                from .production_agent import freeze_route
                freeze_route(metadata)
            job,lease=self.store.create(self.root,request_id,fingerprint,action,token,data,metadata,STAGES[action])
            self._launch(job,lease)
            return job

    def task_metadata(self,filename,source_id,origin,catalog):
        model = None
        if self.model:
            with self.model.lock:
                model = self.model.connection[0].model_dump(mode='json')
        image_model=None
        if getattr(self,'image_model',None):
            with self.image_model.lock:image_model=self.image_model.config.model_dump(mode='json')
        return dict(filename=filename,sourceId=source_id,origin=origin,config=self.config,studioContextVersion=2,promptLayoutVersion=1,studioDeliveryVersion=1,
                    layouts=read_json(catalog) if catalog else None,model=model,imageModel=image_model)

    def followup_task(self,parent_id,request,request_id,*,continuation=False):
        from .models import TaskFollowup
        from .goal import GoalRequest
        from .conversation import followup_context
        request = TaskFollowup.model_validate(request)
        if not isinstance(request_id,str) or not 1 <= len(request_id) <= 100:
            raise ValueError('请求 ID 需为 1–100 字')
        values=request.model_dump(mode='json')
        if values['output']=='pptx': values.pop('output')
        for name in ('visualReview',):
            if values[name]==TaskFollowup.model_fields[name].default:values.pop(name)
        fingerprint = hash_bytes(json.dumps(['continue-v1' if continuation else 'followup-v1',parent_id,values],
            ensure_ascii=False,sort_keys=True).encode()).hexdigest()
        with self.lock, project_lock(self.root):
            previous = self.store.find_request(self.root,request_id)
            if previous:
                if previous[1] != fingerprint:
                    raise ProjectConflict('同一请求 ID 的后续要求已改变')
                return previous[0]
            parent = self.store.get(self.root,parent_id)
            saved_draft=request.savedDraft
            if continuation and saved_draft:raise ProjectConflict('已保存稿不能通过原任务继续入口创建')
            allowed=('paused','needs_reconcile') if continuation else (('failed',) if saved_draft else ('completed',))
            if parent['action'] != 'agent' or parent['status'] not in allowed:
                raise ProjectConflict('只有已完成的智能体任务可开始下一轮；待回答问题请在原任务补充')
            if request.revision != parent['revision']:
                raise ProjectConflict('上一轮状态已更新，请刷新后重试')
            if sha256(self.spec_path) != request.projectToken:
                raise ProjectConflict('当前文稿已更新，请刷新确认后再开始下一轮')
            parent_meta,parent_data = self.store.request(self.root,parent_id)
            require_active_driver(parent_data)
            if not self.model:
                raise ValueError('请先设置主模型')
            parent_goal = GoalRequest.model_validate_json(parent_data)
            baseline=None
            if saved_draft:
                from .usage import usage_summary
                from .codex_tools import page_inputs,dependency_hash,stable_hash,effective_page_hash
                if parent_goal.mode!='create' or parent_goal.driver!='codex' or parent_meta.get('skillBundle',{}).get('workflow',{}).get('revision') not in (18,20,21,22,23,24,25):raise ProjectConflict('仅支持从失败且可核验的 Codex 制作稿续作')
                if parent.get('expectedToken')!=request.projectToken:raise ProjectConflict('父任务停止后项目已变化，不能直接续作')
                with FileLease(self.store.folder(self.root,parent_id)/'worker.lock'):
                    if usage_summary(self.store,parent_id)['unknownRequests']:raise ProjectConflict('父任务存在结果未知的请求，不能自动续作')
                    pages=(parent_meta.get('outlineSnapshot') or {}).get('outline',{}).get('pages',[])
                    ids=[p['slideId'] for p in pages]
                    if not pages or len(ids)!=len(set(ids)) or not set(request.repairSlides)<=set(ids):raise ProjectConflict('目标页面不属于冻结大纲')
                    parent_codex=self.root/'ai-runs'/parent_id/'codex'
                    if (parent_codex/'native-patch.json').is_file():raise ProjectConflict('父任务含原生补丁，无法安全重导已保存页稿')
                    author=parent_codex/'authoring'
                    design_file=author/'design.json'
                    if not design_file.is_file():raise ProjectConflict('父任务缺少已保存设计')
                    design=read_json(design_file);design_pages={p['slideId']:p for p in design.get('pages',[])}
                    if set(design_pages)!=set(ids) or len(design_pages)!=len(design.get('pages',[])):raise ProjectConflict('父任务设计页不完整')
                    spec=load_project(self.root).model_dump(mode='json')
                    for index,page in enumerate(pages,1):
                        ident=page['slideId'];direction=design_pages[ident];blueprint=direction.get('blueprint') or {};mode=blueprint.get('pageMode')
                        file=author/'pages'/ident/('template.json' if mode=='template' else 'authored.json')
                        if mode not in ('template','svg-native') or not file.is_file():raise ProjectConflict('父任务页面不完整: '+ident)
                        saved=read_json(file)
                        if saved.get('blueprintRevision')!=stable_hash(direction):raise ProjectConflict('父任务蓝图已过期: '+ident)
                        authored=author/'pages'/ident/'authored.json'
                        if mode=='svg-native' and not (author/'svg_output'/f'{index:03d}.svg').is_file():raise ProjectConflict('父任务缺少已物化SVG: '+ident)
                        if authored.is_file() and (mode=='svg-native' or saved.get('svg')):
                            content=read_json(authored)
                            if content.get('dependencyHash')!=dependency_hash(content,spec,self.root,author):raise ProjectConflict('父任务页面依赖已过期: '+ident)
                    pack=next(iter(parent_meta.get('templatePackages',[])),None)
                    current=page_inputs(author,pages,spec,pack,include_notes=True)
                    baseline=dict(rows={p['slideId']:stable_hash(p) for p in current['pages'] if p['slideId'] not in request.repairSlides},targets={p['slideId']:effective_page_hash(p,include_background=True) for p in current['pages'] if p['slideId'] in request.repairSlides},templateSource=current['templateSource'],design=stable_hash({k:v for k,v in design.items() if k!='pages'}))
            conversation = followup_context(self.store,self.root,parent,parent_meta,parent_goal.goal)
            self.store.get(self.root,conversation.rootRunId)
            child = GoalRequest(goal=request.instruction,mode=request.mode,workflowRef=(parent_goal.workflowRef if parent_goal.workflowRef in ('presentation@22','presentation@23','presentation@24','presentation@25','presentation@26','presentation@27','presentation@28','presentation@29','presentation@30','presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72') else 'presentation@21') if saved_draft else parent_goal.workflowRef,
                output=request.output,visualReview=request.visualReview,driver=parent_goal.driver)
            catalog,_ = self.catalog(load_project(self.root))
            metadata = self.task_metadata('','','',catalog)
            metadata.update(conversationVersion=1,toolsetVersion=6,decisionContextVersion=3,taskGoal=child.goal,parentRunId=parent_id,
                            followupContext=conversation.model_dump(mode='json'))
            if 'firstDraftStyle' in parent_meta:metadata['firstDraftStyle']=deepcopy(parent_meta['firstDraftStyle'])
            prior_memory=self.store.step(self.root,parent_id,'memory')
            if prior_memory:metadata['priorProjectMemory']=prior_memory
            if continuation:
                from .collaboration import changed_fields
                baseline=self.store.folder(self.root,parent_id)/'working-baseline.json'
                if not baseline.is_file():
                    baseline=self.store.folder(self.root,parent_id)/'project.initial.json'
                metadata['manualChanges']=changed_fields(read_json(baseline),load_project(self.root).model_dump(mode='json'))
                metadata['continuedFrom']=parent_id
            if child.workflowRef:
                if not parent_meta.get('skillBundle'):
                    raise ProjectConflict('上一轮缺少冻结的 Skill 工作流，请从任务入口重新提交')
                metadata.update(decisionDriver='json-skills-v1',skillBundle=deepcopy(parent_meta['skillBundle']))
                if saved_draft:
                    from .skills import SkillBundle
                    from .stage_methods import production_bundle
                    inherited={stage['stageId'] for stage in metadata['skillBundle']['workflow']['stages']}
                    bundle=production_bundle(child.workflowRef)
                    bundle['workflow']['stages']=[stage for stage in bundle['workflow']['stages'] if stage['stageId'] in inherited]
                    refs={ref for stage in bundle['workflow']['stages'] for ref in stage['skills']}
                    bundle['skills']=[skill for skill in bundle['skills'] if f"{skill['skillId']}@{skill['revision']}" in refs]
                    metadata['skillBundle']=SkillBundle.model_validate(bundle).model_dump(mode='json')
            if child.driver=='codex':metadata.update(decisionDriver='codex-cli-v1',contextContractVersion=3,svgTemplateContextVersion=SVG_TEMPLATE_CONTEXT_VERSION)
            if parent_meta.get('executionRoute') and not saved_draft:
                from .routes import resolve_route
                metadata['executionRoute']=resolve_route(child)
                metadata['automaticModelRepairs']=child.workflowRef in ('presentation@17','presentation@18','presentation@20','presentation@21','presentation@22','presentation@23','presentation@24','presentation@25','presentation@26','presentation@27','presentation@28','presentation@29','presentation@30','presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72')
                metadata['executionRoute']['automaticModelRepairs']=metadata['automaticModelRepairs']
            if saved_draft:
                for key in ('outlineSnapshot','templatePackages','executionRoute','layoutSelections','componentLibrary','designKnowledge'):
                    if key in parent_meta:metadata[key]=deepcopy(parent_meta[key])
                metadata['savedDraft']=dict(parentRunId=parent_id,repairSlides=request.repairSlides,baseline=baseline)
                metadata['automaticModelRepairs']=False
                if metadata.get('executionRoute'):metadata['executionRoute']['automaticModelRepairs']=False
            if child.workflowRef in ('presentation@71','presentation@72') and not saved_draft:
                from .production_agent import freeze_route
                freeze_route(metadata)
            data = json.dumps(child.model_dump(mode='json'),ensure_ascii=False).encode()
            job,lease = self.store.create(self.root,request_id,fingerprint,'agent',request.projectToken,data,metadata,'理解下一轮要求')
            if saved_draft:
                try:
                    destination=self.root/'ai-runs'/job['id']/'codex'/'authoring';destination.mkdir(parents=True)
                    for name in ('design.json','pages','svg_output','notes','images'):
                        src=author/name
                        if src.is_dir():shutil.copytree(src,destination/name)
                        elif src.is_file():shutil.copy2(src,destination/name)
                except BaseException:
                    lease.close();self.store.update(self.root,job['id'],status='failed',message='已保存稿复制失败，未启动模型')
                    raise
            self._launch(job,lease)
            return job

    def rebase_task(self,run_id,request,request_id):
        from .models import TaskRebase
        from .goal import GoalRequest
        request=TaskRebase.model_validate(request)
        _,data=self.store.request(self.root,run_id)
        require_active_driver(data)
        goal=GoalRequest.model_validate_json(data)
        return self.followup_task(run_id,dict(revision=request.revision,projectToken=request.projectToken,
            instruction=goal.goal,mode=goal.mode,output=goal.output,
            visualReview=goal.visualReview),request_id,continuation=True)

    def _require_active_task_driver(self, run_id):
        job = self.store.get(self.root, run_id)
        if job['action'] == 'agent':
            _, data = self.store.request(self.root, run_id)
            require_active_driver(data)

    def resume_task(self,run_id):
        with self.lock:
            self._require_active_task_driver(run_id)
            job,lease=self.store.resume(self.root,run_id)
            if lease is not None:
                self._launch(job,lease)
            return job

    def control_task(self,run_id,request):
        with self.lock:
            return self.store.control(self.root,run_id,request)

    def reply_task(self,run_id,reply,request_id):
        with self.lock:
            self._require_active_task_driver(run_id)
            job,lease = self.store.reply(self.root,run_id,reply,request_id)
            if lease is not None:
                self._launch(job,lease)
            return job

    def _launch(self,job,lease):
        try:
            Thread(target=self.run,args=(job,lease),daemon=False).start()
        except BaseException:
            lease.close()
            self.store.update(self.root,job['id'],status='interrupted',message='未能启动执行线程，可继续任务')
            raise

    def _step(self,job,name,title,action,files=lambda result:[],mutates=False):
        from .usage import current_run
        if current_run.get():current_run.get().check()
        self.store.check_control(self.root,job['id'])
        cached=self.store.step(self.root,job['id'],name)
        if cached is not None:
            return cached
        with project_lock(self.root) if mutates else nullcontext():
            current=self.store.get(self.root,job['id'])
            if sha256(self.spec_path)!=current['expectedToken']:
                raise ProjectConflict("项目已更新，任务停止写入；请基于当前版本建立新任务")
            self.store.start_step(self.root,job['id'],name,title)
            key=job['id']+':'+name
            saved=committed_result(self.root,key)
            context=operation.set(key)
            try:
                result=saved['result'] if saved else action()
                if not mutates and sha256(self.spec_path)!=current['expectedToken']:
                    raise ProjectConflict('模型生成期间项目已更新，候选已保留且未覆盖当前文稿')
                if saved and result is None:raise ProjectConflict('此前操作已提交但缺少业务收据，不能自动重放；请核对项目现状')
                if saved and result['status']=='composed':
                    result={**result,'status':'planned'}
                self.store.finish_step(self.root,job['id'],name,result,files(result))
                self.store.check_control(self.root,job['id'])
                return result
            finally:
                operation.reset(context)

    def _model_key(self,metadata,directory):
        if (directory/'request.json').exists() and not saved_retryable_failure(directory):
            return None
        if not self.model:
            raise ProviderFailure('credentials','请先设置模型连接','填写模型和密钥后继续已保存任务。')
        try:
            provider,key=self.model.credentials()
        except ValueError as exc:
            raise ProviderFailure('credentials',str(exc),'填写模型和密钥后继续已保存任务。') from exc
        if provider!=metadata['model']:
            raise ProviderFailure('credentials','模型配置与保存任务不同','恢复原模型配置后继续，或从当前文稿建立新任务。')
        return key

    def build_task(self, job, name, config):
        for path in (self.root/'builds').glob('*/task.json'):
            if read_json(path).get('operation') == job['id'] + ':' + name:
                receipt = read_json(path.parent/'build.json')
                if receipt['status'] in ('built','rendered','audited') and sha256(path.parent/'deck.pptx') == receipt['outputSha256']:
                    return dict(status='built', buildId=path.parent.name, file=str(path.parent/'deck.pptx'), projectToken=sha256(self.spec_path))
        return {**build_project(self.root, config), 'projectToken': sha256(self.spec_path)}

    def preview_task(self, build_id, config):
        return preview_project(self.root, config, build_id)

    def run(self,job,lease):
        root=self.root
        model_snapshot=None
        from .usage import RunUsage,current_run
        from .collaboration import protected_changes
        usage_token=protection_token=None
        usage=None
        settlement={}
        def settle(event,status,**fields):
            settlement.update(event=event,status=status,**fields)
        try:
            self.store.check_control(root,job['id'])
            metadata,data=self.store.request(root,job['id'])
            if job['action']=='agent' or job['action'].startswith('outline-') or job['action']=='template-analyze':
                from .goal import GoalRequest
                usage=RunUsage(self.store,root,job,None)
                usage_token=current_run.set(usage)
                protection_token=protected_changes.set(metadata.get('manualChanges',[]))
            folder=self.store.folder(root,job['id'])
            catalog=folder/'layouts.json' if metadata['layouts'] else None
            if catalog:
                write_json(catalog,metadata['layouts'])
            filename=metadata['filename'] if job['action'] in ('upload','office-import') else 'input.json'
            if not filename or Path(filename).name!=filename or any(c in filename for c in '\\/:'):
                raise ValueError('无效输入文件名')
            input_file=folder/'inputs'/filename
            from ..runtime import write_bytes
            write_bytes(input_file,data)
            initial=read_json(folder/'project.initial.json')
            config=metadata['config']
            action=job['action']
            model_dir=root/'ai-runs'/job['id']
            def model_key(directory=None):
                nonlocal model_snapshot
                directory = directory or model_dir
                key=self._model_key(metadata,directory)
                if not (directory/'request.json').exists() or saved_retryable_failure(directory):
                    model_snapshot=(metadata['model'],key)
                return key
            step=lambda name,title,fn,files=lambda result:[],mutates=False:self._step(job,name,title,fn,files,mutates)
            if action=='agent':
                require_active_driver(data)
                from .goal import GoalRequest, run_goal
                result=run_goal(self,job,GoalRequest.model_validate_json(data),metadata,catalog,model_key)
            elif action=='template-analyze':
                from ..template_index import analyze
                from .tools import ToolContext
                from .goal import GoalRequest
                ctx=ToolContext(self,job,'template-index',model_dir,GoalRequest(goal='标注模板预览'),initial['brief'],initial,metadata,catalog,model_key)
                result=analyze(ctx,[entry['id'] for entry in metadata['templateEntries']])
            elif action.startswith('outline-'):
                from ..planning.draft_models import OutlineGenerateRequest,OutlineChatRequest,OutlineSaveRequest
                from .tools import ToolContext,TOOLS
                cls,tool={'outline-create':(OutlineGenerateRequest,'generate_outline'),'outline-chat':(OutlineChatRequest,'revise_outline'),'outline-save':(OutlineSaveRequest,'save_outline')}[action]
                ctx=ToolContext(self,job,'outline',model_dir,cls.model_validate_json(data),initial['brief'],initial,metadata,catalog,model_key)
                self.store.update(root,job['id'],'agent.skill',stage='执行技能：'+metadata['stageMethods']['goal'])
                result=TOOLS[tool].handler(ctx,ctx.request)
            elif action in ('editor-undo','editor-redo','slide-edit'):
                from ..editor import replay_history,edit_slides
                result=step('publish',STAGES[action],lambda:edit_slides(root,json.loads(data)) if action=='slide-edit' else replay_history(root,action=='editor-redo'),mutates=True)
            elif action=='ai-plan':
                request=json.loads(data)
                instruction=request.get('instruction','').strip()
                if len(instruction)>2500 or not catalog:
                    raise ValueError('请使用匹配的布局，并将补充要求控制在 2500 字以内')
                candidate=step('model','AI 正在规划整稿',lambda:generate_plan_candidate(root,initial,
                    request['brief'],instruction,catalog,metadata['model'],model_key(),model_dir),
                    lambda result:[Path(result['plan']),Path(result['theme']),model_dir/'output.json'])
                result=step('publish','保存页面与大纲',lambda:plan_project(root,candidate['plan'],candidate['theme'],catalog,allow_drafts=True),mutates=True)
            elif action=='ai-revise':
                request=json.loads(data)
                instruction=request.get('instruction','').strip()
                if not 1<=len(instruction)<=2500:
                    raise ValueError('请输入 1–2500 字的修改要求')
                request['instruction']=instruction
                suggestion=step('model','AI 正在分析框选区域',lambda:suggest_patch(root,initial,request,
                    sha256(folder/'project.initial.json'),metadata['layouts'],metadata['model'],model_key(),model_dir,
                    **({'methods':metadata['stageMethods']} if metadata.get('stageMethods') else {})),
                    lambda result:[model_dir/'patch.json',model_dir/'selection.json',model_dir/'output.json'])
                if metadata.get('directRevision'):
                    result=step('publish','保存框选区域修改',lambda:revise_project(root,model_dir/'patch.json',catalog),mutates=True)
                    self.proposal=None
                else:
                    self.proposal=suggestion
                    result=dict(status='suggested')
            elif action=='ai-apply':
                request=json.loads(data)
                proposal=metadata.get('proposal')
                if not proposal or request['id']!=proposal['id']:
                    raise ValueError('修改建议已失效，请重新生成')
                patch=root/'ai-runs'/proposal['id']/'patch.json'
                if read_json(patch)['operations']!=proposal['operations']:
                    raise ValueError('建议文件已变更，请重新生成')
                result=step('publish','保存局部修改',lambda:revise_project(root,patch,catalog),mutates=True)
                self.proposal=None
            elif action=='office-import':
                from ..office_bridge import import_pptx
                result=step('publish','保留原稿并识别可修改对象',lambda:import_pptx(root,input_file,metadata['filename'],desktop_baseline=metadata.get('desktopBaselineBuildId')),mutates=True)
            elif action=='upload':
                result=step('publish','解析并保存资料',lambda:ingest_project(root,input_file,metadata['sourceId'],metadata['origin']),mutates=True)
            elif action=='plan':
                if not catalog:
                    raise ValueError('当前项目没有匹配的布局目录')
                theme=folder/'theme.json';write_json(theme,initial['theme'])
                result=step('publish','保存页面与大纲',lambda:plan_project(root,input_file,theme,catalog),mutates=True)
            elif action=='patch':
                result=step('publish','保存局部修改',lambda:revise_project(root,input_file,catalog),mutates=True)
            elif action=='render':
                build_id=json.loads(data)['buildId']
                if read_json(find_build(root,build_id)/'project.json')!=load_project(root).model_dump(mode='json'):
                    raise ProjectConflict('请先生成当前修订，再运行 PowerPoint 导图')
                result=step('render','PowerPoint 导图',lambda:render_project(root,config,build_id),
                    lambda result:[Path(result['render'])/a['file'] for a in read_json(Path(result['render'])/'office-result.json')['artifacts']],True)
            else:
                result=dict(status='build_requested')
            if action=='build' or result['status'] in ('planned','revised'):
                built=step('build','生成可编辑 PPTX',lambda:self.build_task(job,'build',config),lambda result:[Path(result['file'])],True)
                preview=step('preview','刷新网页预览',lambda:preview_project(root,config,built['buildId']),
                    lambda result:[root/'builds'/built['buildId']/'preview/index.html'],True)
                result={**(preview if action=='build' else result),'buildId':built['buildId']}
            messages={'parsed':'资料已导入','outline_ready':'大纲已生成，可与AI继续修改或生成PPT','outline_updated':result.get('summary','大纲已更新'),'planned':'大纲和页面已更新','revised':'局部修改已保存',
                      'generated':'PPTX 和浏览器预览已生成','rendered':'PowerPoint 导图和 PDF 已生成','suggested':'修改建议已生成','templates_indexed':'模板预览标签已保存',
                      'goal_completed':result.get('summary','目标已完成')}
            status = 'waiting_input' if result['status']=='needs_input' else 'completed' if result['status'] in messages else 'attention'
            if result['status']=='incomplete_deck':status='interrupted'
            settle('run.waiting_input' if status=='waiting_input' else 'run.interrupted' if status=='interrupted' else 'run.completed',status=status,
                message=messages.get(result['status'],result.get('summary') or {'needs_ocr':'PDF 需要 OCR 后才能发布资料','needs_materials':'大纲需要补齐材料'}.get(result['status'],result['status'])),result=result)
            if model_snapshot and self.model:
                self.model.succeeded(*model_snapshot)
        except TaskStopped:
            settle('run.interrupted',status='interrupted',message='执行已停止，进度已保存')
        except Exception as exc:
            message=str(exc)
            if isinstance(exc,subprocess.CalledProcessError):
                message=(exc.stderr or exc.stdout or message).strip()
            details=exc.details() if isinstance(exc,ProviderFailure) else None
            if details and model_snapshot and self.model and getattr(exc,'scope',None)!='image':
                self.model.failed(*model_snapshot,exc)
            status='needs_reconcile' if isinstance(exc,ProjectConflict) else 'waiting_credentials' if details and details['code']=='credentials' else 'failed'
            if isinstance(exc,EnvironmentBusy):
                status='waiting_environment'
            settle('run.failed',status=status,message=message[-2200:],error=details)
        finally:
            try:
                if usage:
                    import time
                    self.store.update(root,job['id'],'run.usage_saved',activeSeconds=usage.elapsed+time.monotonic()-usage.started)
                current=self.store.get(root,job['id'])
                if sha256(self.spec_path)==current['expectedToken']:
                    write_json(self.store.folder(root,job['id'])/'working-baseline.json',read_json(self.spec_path))
            finally:
                if usage_token is not None:current_run.reset(usage_token)
                if protection_token is not None:protected_changes.reset(protection_token)
                # Publish a resumable status only after its worker lease has been released.
                try:
                    self.store.settle(root,job['id'],lease=lease,**(settlement or dict(event='run.interrupted',status='interrupted',message='执行结束，进度已保存')))
                finally:lease.close()
            from .delivery import run_summary
            run_summary(self.store,root,job['id'])
