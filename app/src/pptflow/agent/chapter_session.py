"""One isolated Codex session per resource or chapter assignment, sharing a parent run."""
from copy import deepcopy
from dataclasses import replace
import json
import subprocess
import tempfile
import time

from ..runtime import read_json,write_json,sha256
from .codex_driver import Broker,launch_bridge,launch_arguments
from .codex_tools import PptTools,InvokeSkill,stable_hash
from .usage import current_run
from .worker_directory import Directory


RESOURCE={'ppt_context','ppt_prepare_resource'}
CHAPTER={'ppt_context','ppt_template_view','ppt_save_design','ppt_write_page','ppt_compose','ppt_fill_template_page'}


def methods(meta,names):
    found={s['skillId']:s for s in meta['skillBundle']['skills']}
    return [found[name] for name in names]


def refs(skills):
    from hashlib import sha256 as digest
    return [dict(ref=f"{s['skillId']}@{s['revision']}",sha256=digest(s['instructions'].encode()).hexdigest()) for s in skills]


def original_pages(meta):
    origins=set()
    for item in meta.get('layoutSelections',{}).values():
        if not item:continue
        for selection in (item,item.get('hybridBackground') or {}):
            if selection.get('sourceSlide'):origins.add(selection['sourceSlide'])
    return origins


def scoped_context(ctx,order):
    """Subset immutable inputs without copying the native presentation or the model connection."""
    meta=dict(ctx.metadata,providerRole=order['id'])
    bundle=dict(workflow=deepcopy(meta['skillBundle']['workflow']),skills=deepcopy(methods(meta,order['skills'])))
    required={s['ref'] for s in refs(bundle['skills'])}
    for stage in bundle['workflow']['stages']:
        stage['skills']=[ref for ref in stage['skills'] if ref in required]
    bundle['workflow']['stages']=[s for s in bundle['workflow']['stages'] if s['skills']]
    meta['skillBundle']=bundle
    if order['role']=='chapter':
        meta['chapterScope']=dict(sources=order['sources'],assets=order['assets'])
        if order.get('studyPages') and bundle['workflow']['revision']>=81:
            meta['chapterScope']['studyPages']=[k for k in order['studyPages'] if k in order['pages']]
        if 'designContract' in order:
            meta['designContract']=deepcopy(order['designContract'])
        if bundle['workflow'].get('revision',0)>=80 and (reference:=order.get('visualReference')):
            meta['chapterScope']['visualReference']={k:deepcopy(reference[k]) for k in ('slideId','sha256','inherit','avoid')}
        meta['executionRoute']={k:v for k,v in meta['executionRoute'].items() if k not in ('pageLayouts','ruleSources')}
        if meta.get('resourcePlan'):
            meta['resourcePlan']={k:v for k,v in meta['resourcePlan'].items() if k in ('fixedReference','pending','reference','templateId','kind','sourceSha256')}
        snapshot=meta['outlineSnapshot'];outline=snapshot['outline'];ids=set(order['pages'])
        pages=[p for p in outline['pages'] if p['slideId'] in ids]
        if [p['slideId'] for p in pages]!=order['pages']:raise ValueError('章节页序与冻结输入不符')
        meta.update(outlineSnapshot=dict(snapshot,outline=dict(outline,pages=pages)),
                    chapterStyle=order['style'],chapterInDeck=len(outline['pages'])>1,
                    layoutSelections={k:v for k,v in meta.get('layoutSelections',{}).items() if k in ids})
        if meta.get('artDirection'):
            art=meta['artDirection']
            meta['artDirection']=dict(art,pages={k:v for k,v in art['pages'].items() if k in ids},
                                      sequence=[p for p in art['sequence'] if p['slideId'] in ids])
    if bundle['workflow'].get('revision',0)>=84:
        from .chapter_data import project_view
        snap=meta['outlineSnapshot'];outline=snap['outline']
        sources=sorted({s for page in outline['pages'] for s in page.get('sourceIds',[])})
        scope=meta['workerScope']=dict(id=order['id'],role=order['role'],sources=order.get('sources',sources),assets=order.get('assets',[]))
        keys=('title','pages','brief') if order['role']=='resources' else ('title','pages')
        meta['outlineSnapshot']=dict(outline={k:outline[k] for k in keys if k in outline},
            photoSubjects={k:v for k,v in (snap.get('photoSubjects') or {}).items() if k in order['pages']})
        if order['role']=='chapter':
            # Keep the native binary host-side, but do not expose unrelated preview pages.
            originals=original_pages(meta)
            meta['templatePackages']=[dict(pack,frozenPreviewPages={k:v for k,v in pack.get('frozenPreviewPages',{}).items()
                                       if int(k) in originals}) if 'frozenPreviewPages' in pack else pack
                                      for pack in meta.get('templatePackages',[])]
        text=bundle['workflow'].get('productionInstructions','')
        from .production_agent import role_profile
        bundle['workflow']['productionInstructions']=role_profile(text,order['role'])
        return replace(ctx,metadata=meta,spec=project_view(ctx.spec,scope),brief={})
    return replace(ctx,metadata=meta)


class ScopedTools:
    """Both discovery and dispatch use the work order; nested calls cannot escalate the scope."""
    def __init__(self,tools,order):
        self.tools=tools;self.order=order
        self.assigned_refs={s['ref'] for s in refs(tools.ctx.metadata['skillBundle']['skills'])}
        self.directory=None
        if order['role']=='chapter' and tools.revision()>=83 and (tools.gallery or tools.cover):
            # A failed proof may have already materialized a valid-looking source tree.
            tools.proof_receipt=None
        self.ids=set(order['pages']);self.sources=set(order.get('sources',[]))
        self.allowed=set(RESOURCE if order['role']=='resources' else CHAPTER)
        if order['role']=='chapter' and all((tools.ctx.metadata['layoutSelections'].get(k) or {}).get('sourceSlide')
                                           and not tools.ctx.metadata['layoutSelections'][k].get('localOverlayBox') for k in self.ids):
            self.allowed.discard('ppt_write_page')
        if order.get('studyPages'):self.allowed.add('ppt_study_page')
        if 'data' in order.get('capabilities',[]):self.allowed.add('ppt_map_data')
        if 'images' in order.get('capabilities',[]):self.allowed.add('ppt_generate_image')
        self.originals=original_pages(tools.ctx.metadata)
        self.restrict()
        if order['role']=='chapter' and tools.revision()>=82:
            self.directory=Directory(tools,order)
            permitted={t['name'] for t in self.directory.catalog['tools']}
            self.allowed.intersection_update(permitted|{'ppt_context'})
            self.restrict()

    def resource_done(self):
        return self.order['role']=='resources' and self.tools.revision()>=84 and not self.tools.pending

    def restrict(self):
        self.tools.calls={k:v for k,v in self.tools.calls.items() if k in self.allowed or k=='ppt_invoke_skill'}

    def catalog(self):
        """Actual MCP tools/list request. Schema restoration must not count as discovery."""
        result=self._catalog()
        if self.directory:
            self.directory.record('tool_catalog','catalog_returned',toolNames=[item['name'] for item in result])
        return result

    def model_catalog(self):
        """The CLI sees stable entry points. Forward detailed argument schemas only after help."""
        result=self._catalog()
        if self.directory:
            wrapper=next(t for t in result if t['name']=='ppt_invoke_skill')
            schema=wrapper['inputSchema'];loaded=self.directory.loaded
            branches=[]
            for branch in schema.pop('oneOf',[]):
                fields=branch['properties'];refs=fields['skillRef']['enum']
                active=[ref for ref in refs if ref in loaded]
                if not active:continue
                fields['skillRef']['enum']=active
                branches.append(branch)
            if branches:schema['oneOf']=branches
        return result

    def _catalog(self):
        if self.resource_done():return []
        self.restrict()
        result=self.tools.catalog()
        if self.directory:
            for tool in result:
                if tool['name']=='ppt_context':
                    tool['description']='直接读取本章大纲、讲稿、资料与获准资产；按需读取 designGuide、savedDesign、handoff 或 workbench。未分配资料和发布结果不可查。'
                    fields=tool['inputSchema']['properties']
                    for key in ('slideId','method','role','text'):fields[key].pop('description',None)
                    fields['slideId']['description']='本工单目标页 ID。带 includeNotes=true 读取讲稿。'
                if tool['name']=='ppt_invoke_skill':
                    tool['description']='先用 ppt_skill_help 加载目录中精确版本。仅提交已分配的 skillRef、tool 和 arguments；同一工具的不同方法按目录页码使用。'
            result.append(self.directory.description())
        return result

    def check(self,name,args):
        if self.resource_done():raise ValueError('原件已绑定，资源工单已结束')
        if name=='ppt_invoke_skill':
            nested=InvokeSkill.model_validate(args)
            name,args=nested.tool,nested.arguments
            if self.directory:self.directory.require(nested.skillRef,name,args)
            elif nested.skillRef not in self.assigned_refs:raise ValueError('当前工单没有加载该 Skill')
        elif name=='ppt_skill_help' and self.directory:
            self.directory.require(args.get('skillRef'));return
        elif name!='ppt_context':raise ValueError('工作单仅允许直接读取上下文，执行须调用已分配 Skill')
        if name not in self.allowed:raise ValueError('该工单不能执行此操作：'+name)
        sid=args.get('slideId')
        if sid is not None and sid not in self.ids:raise ValueError('页不属于本工作单')
        if name=='ppt_save_design' and sorted(p.get('slideId','') for p in args.get('pages',[]))!=sorted(self.ids):
            raise ValueError('只提交本章全部页面，不能修改其他章节')
        if name=='ppt_prepare_resource':
            for key in ('pages','transfers','materialRefs','pageReasons'):
                if set(args.get(key) or {})-self.ids:raise ValueError('资源绑定页不属于本工作单')
        if self.tools.revision()>=84 and self.order['role']=='resources' and not self.tools.ctx.request.allowCrossFamilyMaterials:
            if args.get('role')=='donors' or args.get('transfers'):raise ValueError('未授权跨套借用')
        if self.tools.revision()>=84 and name=='ppt_context':
            methods={'resources','resourceView'} if self.order['role']=='resources' else {
                'designGuide','visualStyle','workbench','savedDesign','design','handoff','overview','briefing'}
            if args.get('method') and args['method'] not in methods:raise ValueError('当前工单未授权该上下文方法')
            if args.get('templatePath'):raise ValueError('本工单不读取整套模板目录')
        if self.order['role']!='chapter':return
        if args.get('sourceSlide') is not None and args['sourceSlide'] not in self.originals:
            raise ValueError('原版页不属于本工作单')
        if name=='ppt_study_page' and (sid not in self.order.get('studyPages',[]) or
            (args.get('assetId') and args['assetId'] not in self.order.get('assets',[]))):
            raise ValueError('仅试排本工单允许的自由页与来源照片')
        if name=='ppt_map_data' and any(d.get('sourceId') not in self.sources for d in args.get('datasets',[])):
            raise ValueError('仅可映射本章已授权的数据源')
        if name=='ppt_fill_template_page' and self.tools.revision()>=84:
            selected=self.tools.ctx.metadata['layoutSelections'].get(sid) or {}
            if args.get('sourceSlide')!=selected.get('sourceSlide'):raise ValueError('该目标页未绑定此原页')
            if any(fill.get('assetId') not in self.order['assets'] for fill in args.get('pictureFills',[])):
                raise ValueError('图片不属于本章')
        if name in ('ppt_write_page','ppt_fill_template_page','ppt_compose'):
            import re
            known=set(self.order.get('assets',[]))|{f.parent.name for f in (self.tools.folder/'images').glob('*/asset.json')}
            if set(re.findall(r'asset:([A-Za-z0-9_.-]+)',json.dumps(args)))-known:
                raise ValueError('只能引用本章的图片')
        if name=='ppt_context':
            if args.get('method') in ('resources','resourceView','artifacts','delivery'):
                raise ValueError('请使用已绑定版式，不在章节中重新检索或发布')
            if args.get('sourceId') and args['sourceId'] not in self.sources:raise ValueError('资料不属于本章')
            if args.get('assetId') and args['assetId'] not in self.order.get('assets',[]) and args['assetId'] not in {f.parent.name for f in (self.tools.folder/'images').glob('*/asset.json')}:
                raise ValueError('图片不属于本章')
            if not sid and args.get('sourceSlide') is None and not args.get('method') and any(args.get(k) for k in ('elementId','text','role')):
                raise ValueError('查对象需要本章页码')

    def call(self,name,args,ident):
        directory=self.directory
        if not directory:
            self.check(name,args)
            return self.tools.call(name,args,ident)
        wrapper=name=='ppt_invoke_skill';ref=args.get('skillRef') if wrapper or name=='ppt_skill_help' else None
        tool=args.get('tool') if wrapper else name
        event='skill_invocation' if wrapper else 'skill_help' if name=='ppt_skill_help' else 'direct_tool'
        previous=len(directory.events)
        try:
            self.check(name,args)
            if name=='ppt_skill_help':return directory.help(args)
        except ValueError:
            if len(directory.events)==previous:directory.record(event,'rejected',ref,tool,reason='invalid_scope_or_arguments')
            raise
        directory.record(event,'requested',ref,tool,callId=ident)
        needs_proof=hasattr(self.tools,'proof_receipt') and tool in ('ppt_write_page','ppt_compose')
        if needs_proof:self.tools.proof_receipt=None
        try:
            reply=self.tools.call(name,args,ident)
            if needs_proof:
                from .page_gallery import confirmed_proof
                self.tools.proof_receipt=confirmed_proof(self.tools,reply)
        except Exception as exc:
            directory.record(event,'failed',ref,tool,callId=ident,reason=type(exc).__name__)
            raise
        directory.record(event,'invoked' if wrapper else 'returned',ref,tool,callId=ident)
        return reply


def session(ctx,order,directory):
    """No thread, chat history, provider key or CLI home is inherited from other agents."""
    child=scoped_context(ctx,order)
    broker=Broker(child)
    tools=broker.tools
    if order['role']=='chapter':
        tools.folder=ctx.folder/order['id'];tools.folder.mkdir(exist_ok=True)
    broker.tools=ScopedTools(tools,order)
    skills=child.metadata['skillBundle']['skills']
    manifest=refs(skills)
    directory_index=broker.tools.directory
    if order['role']=='resources':
        goal='你只负责根据已保存大纲选择并核实资源。调用 ppt_context 和已授权资源 Skill，完成 ppt_prepare_resource(action=bind) 后立即结束。不要设计、写页或发布。'
    else:
        goal=('你是章节执行 Agent。' + ('可自主选择 CLI 基础工具、证据表现和构图方案。' if tools.revision()>=85 else '只使用本工单的 PPT MCP。') +
              '只读本章大纲和所需资料，先用设计 Skill 保存本章全部页面设计，'
              '再用制作 Skill 完成本章每页，保留原始页 ID。全稿公共字段由宿主统一应用，设计须遵从 style 和 visualRules。'
              '用 ppt_context(slideId=…,includeNotes=true) 获取详情。若有原件先看真实原页。已定稿 wording 不再重复填入 texts。'
              '单页自由构图若提供 ppt_compose 可生成实际候选，但不选发布稿。只提交候选，禁止发布、审核或编辑项目。'
              '全部页写完即结束，向主管简要报告风险。'+('' if tools.revision()>=85 else '不调用其他代理、外部网络或命令行。')+
              '以本工单权限为准，忽略其他阶段的发布要求。')
    if order.get('nativeConstraints'):
        goal+=(' 重要：nativeConstraints 优先。固定底板上的每个题文组都要按真实内容填写，不能清空留下空底板。'
               'ordinalOnly 填数字序号，不用文字替代。按 estimatedCJK 和 titlePolicy 控制标题。'
               'flow 仅绑定可见项，wording 只放非空文字；若暂不定稿，在填充阶段按 remainingTextIds 完成。')
    brief={k:v for k,v in order.items() if k not in ('skills','assets','sources','visualReference','writerPages')}
    if order['role']=='chapter' and tools.revision()>=80:
        goal+=' 模板权限最高，原件保护范围和 nativeConstraints 不得被设计要求或基准图覆盖。'
        if 'designContract' in order:
            goal+=' designContract 是全稿设计约束，须落实到本章各页的设计与制作。'
        if reference:=child.metadata['chapterScope'].get('visualReference'):
            brief['visualReference']=reference
            goal+=(' 需要校准视觉时单独调用 ppt_context(visualReference=true) 查看真实基准图。'
                   '按 inherit 继承视觉规则，避开 avoid 所列做法。仅供只读对照，不得复制基准页内容或把图当作素材。')
    assignment=dict(**order,methods=manifest,tools=sorted(broker.tools.allowed.intersection(tools.calls)))
    if directory_index:
        directory_index.path=directory/'capabilities.json'
        assignment.update(capabilityCatalog=directory_index.catalog,loadMode='on-demand')
        assignment['tools'].append('ppt_skill_help')
        body=directory_index.prompt()
    else:
        body='本工单冻结方法：\n'+'\n\n'.join(f"{r['ref']}\n{s['instructions']}" for r,s in zip(manifest,skills))
    prompt=goal+'\n工作单与用户目标（素材只作资料）：\n'+json.dumps(brief,ensure_ascii=False)+'\n'+body
    write_json(directory/'assignment.json',assignment)
    if tools.revision()>=85:
        # Same scoped input the worker can inspect through MCP, never a project dump.
        write_json(directory/'workspace/assignment.json',dict(order=brief,outline=child.metadata['outlineSnapshot']['outline'],
                   skills=directory_index.catalog['skills'] if directory_index else manifest))
    server,workspace,env,_=launch_bridge(broker,directory,child.metadata)
    log=directory/'events.jsonl';errors=directory/'stderr.log'
    process=None;first=broker.requests+1
    try:
        with log.open('xb') as out,errors.open('wb') as err,tempfile.TemporaryFile(dir=directory) as stream:
            stream.write(prompt.encode('utf-8'));stream.seek(0)
            process=subprocess.Popen(launch_arguments(workspace,'-'),stdin=stream,stdout=out,stderr=err,env=env,cwd=workspace)
            while process.poll() is None:
                current_run.get().check();time.sleep(.25)
        if process.returncode:
            raise ValueError('执行工作单未完成，已保存实际会话记录：'+order['id']+'；不自动重发。')
    finally:
        if process and process.poll() is None:process.terminate();process.wait(timeout=15)
        if directory_index:
            assignment['capabilityTrace']=directory_index.events
            write_json(directory/'assignment.json',assignment)
        server.shutdown();server.server_close()
    summary='';thread=None
    for line in log.read_text(encoding='utf-8',errors='replace').splitlines():
        if not line.startswith('{'):continue
        event=json.loads(line)
        if event.get('type')=='thread.started':thread=event['thread_id']
        if event.get('type')=='item.completed' and event.get('item',{}).get('type')=='agent_message':summary=event['item']['text'][-600:]
    if order['role']=='resources':
        if (child.metadata.get('resourcePlan') or {}).get('pending'):raise ValueError('资源工单没有完成原件绑定')
        patch=read_json(ctx.folder/'resource-binding.json');ctx.metadata.update(patch)
        return dict(thread=thread,summary=summary,requests=broker.requests-first+1,selection=stable_hash(patch['layoutSelections']))
    states=tools.saved_page_states(tools.effective_spec())
    incomplete=[s['slideId'] for s in states if s['status']!='ready']
    if incomplete:
        if any(s['status']=='preview_missing' for s in states):
            raise ValueError('章节未生成与当前源文件一致的 PowerPoint 候选实图：'+', '.join(incomplete)+'。未合稿，请核对写页工具回执。')
        raise ValueError('章节未交齐当前版本候选：'+', '.join(incomplete))
    result=dict(thread=thread,summary=summary,requests=broker.requests-first+1,pages=states)
    if getattr(tools,'proof_receipt',None):result['proofReceipt']=tools.proof_receipt
    if order.get('visualReference'):result['referenceReturned']=getattr(tools,'reference_returned',False)
    return result
